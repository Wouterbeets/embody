package main

import (
	"cmp"
	"encoding/json"
	"fmt"
	"maps"
	"math"
	"slices"
	"strings"
	"time"
)

const (
	recentBets   = 20 // outcomes a reflex remembers for the case file
	caseChanged  = 10 // other fields a case file lists
	caseActBytes = 400
)

// remember adds a settled bet to a reflex's recent record: K kept, M missed.
func (r *reflexState) remember(kept bool) {
	c := "M"
	if kept {
		c = "K"
	}
	r.recent += c
	if n := len(r.recent); n > recentBets {
		r.recent = r.recent[n-recentBets:]
	}
}

// caseOf is what a mind needs to judge a lost bet without digging through
// the logs: the claim, when it was staked and settled, what the reflex did,
// the fields it named then and now, what else changed, and its record.
func (a *agent) caseOf(b *bet, expected string, line []byte) string {
	var c strings.Builder
	r := a.reflex(b.reflex)
	fmt.Fprintf(&c, "## The bet that lost\n\n%s bet: %s%s\n", b.reflex, b.x.String(), b.x.span())
	fmt.Fprintf(&c, "Staked on step %d at %s, lost on step %d at %s (local time), %d states later.\n",
		b.made, clock(b.at), a.step, clock(time.Now()), a.step-b.made)
	switch {
	case b.x.ID != "":
		fmt.Fprintf(&c, "Attempt id=%s skill=%s. Compare revisions: embody skills --reflex %s\n", b.x.ID, cmp.Or(b.x.Skill, b.reflex), b.reflex)
	case b.probe != 0 && a.step-b.made > 1:
		c.WriteString("This unnamed retry got ONE act; the fallback could act while it waited. For sustained control use a bounded expect.id (embody help skills).\n")
	case b.x.At > 1 && r.forecasts > 1:
		fmt.Fprintf(&c, "%d forecasts pending. Each at is independent. For one outcome per activity use expect.id; for continuous truth use hold + for.\n", r.forecasts)
	}
	if expected != "" && expected != b.x.String() {
		fmt.Fprintf(&c, "What failed: %s\n", expected)
	}
	switch acts, _ := json.Marshal(b.acts); {
	case len(b.acts) == 0:
		c.WriteString("It sent no acts with this bet.\n")
	case len(acts) > caseActBytes:
		fmt.Fprintf(&c, "What it sent with this bet: %s… (%d bytes)\n", acts[:caseActBytes], len(acts))
	default:
		fmt.Fprintf(&c, "What it sent with this bet: %s\n", acts)
	}
	before, after := flatten(b.seen), flatten(line)
	named := b.x.fields()
	if len(named) > 0 {
		c.WriteString("\nThe fields it named, when it bet → when it lost:\n")
		for _, k := range named {
			fmt.Fprintf(&c, "  %s: %s → %s\n", k, show(before, k), show(after, k))
		}
	}
	if changed, more := changedFields(before, after, named); len(changed) > 0 {
		c.WriteString("\nWhat else changed meanwhile, largest first:\n")
		for _, k := range changed {
			fmt.Fprintf(&c, "  %s: %s → %s\n", k, show(before, k), show(after, k))
		}
		if more > 0 {
			fmt.Fprintf(&c, "  (and %d more)\n", more)
		}
	}
	s := r.score
	fmt.Fprintf(&c, "\nIts record: kept %d, missed %d, void %d", s.Kept, s.Missed, s.Void)
	if r.recent != "" {
		fmt.Fprintf(&c, "; its last %d bets, oldest first (K kept, M missed): %s", len(r.recent), r.recent)
	}
	c.WriteString(".\n")
	return c.String()
}

// span says how long a bet had to come true.
func (x *expectation) span() string {
	switch {
	case x.By > 0:
		return fmt.Sprintf(" by %d states", x.By)
	case x.At > 0:
		return fmt.Sprintf(" at %d states", x.At)
	case x.Within != nil:
		return fmt.Sprintf(" within %v", x.Within)
	}
	return ""
}

// fields are the keys an expectation reads, in order.
func (x *expectation) fields() []string {
	var out []string
	for _, g := range x.rules {
		if k, ok := g.field(); ok && !slices.Contains(out, k) {
			out = append(out, k)
		}
	}
	if x.hasNear1 && !slices.Contains(out, x.near1.Key) {
		out = append(out, x.near1.Key)
	}
	for _, k := range slices.Sorted(maps.Keys(x.Near)) {
		if !slices.Contains(out, k) {
			out = append(out, k)
		}
	}
	return out
}

func clock(t time.Time) string {
	if t.IsZero() {
		return "an unknown time"
	}
	return t.Local().Format("15:04:05")
}

// flatten reads a state as dotted keys to scalar values, two levels deep.
func flatten(line []byte) map[string]any {
	var state map[string]any
	out := map[string]any{}
	if json.Unmarshal(line, &state) != nil {
		return out
	}
	var walk func(prefix string, m map[string]any, depth int)
	walk = func(prefix string, m map[string]any, depth int) {
		for k, v := range m {
			if prefix == "" && k == "embody" {
				continue
			}
			key := prefix + k
			switch v := v.(type) {
			case map[string]any:
				if depth < 2 {
					walk(key+".", v, depth+1)
				}
			case []any:
				out[key] = fmt.Sprintf("[%d items]", len(v))
			default:
				out[key] = v
			}
		}
	}
	walk("", state, 0)
	return out
}

func show(m map[string]any, k string) string {
	v, ok := m[k]
	if !ok {
		return "(absent)"
	}
	s := fmt.Sprint(v)
	if f, isNum := v.(float64); isNum {
		s = fmt.Sprintf("%g", f)
	}
	if len(s) > 60 {
		s = s[:60] + "…"
	}
	return s
}

// changedFields are the fields that differ between two states, other than
// the named ones, the largest relative change first, and how many more there were.
func changedFields(before, after map[string]any, named []string) ([]string, int) {
	type change struct {
		key  string
		size float64
	}
	var all []change
	for _, k := range slices.Sorted(maps.Keys(after)) {
		if slices.Contains(named, k) {
			continue
		}
		was, had := before[k]
		now := after[k]
		if had && fmt.Sprint(was) == fmt.Sprint(now) {
			continue
		}
		size := 1.0
		if x, ok := was.(float64); ok {
			if y, ok := now.(float64); ok {
				size = math.Abs(x-y) / (math.Abs(x) + math.Abs(y) + 1e-9)
			}
		}
		all = append(all, change{k, size})
	}
	slices.SortStableFunc(all, func(x, y change) int { return cmp.Compare(y.size, x.size) })
	var out []string
	for _, ch := range all[:min(len(all), caseChanged)] {
		out = append(out, ch.key)
	}
	return out, len(all) - len(out)
}
