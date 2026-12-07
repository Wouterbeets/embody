package main

import (
	"cmp"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"slices"
	"strconv"
	"strings"
	"time"
)

// span is a stretch of a run: so many states, or so much time.
type span struct {
	steps int
	dur   time.Duration
}

// parseSpan reads "4" (states) or "2m" (time); either must be positive.
func parseSpan(s string) (span, bool) {
	if n, err := strconv.Atoi(s); err == nil && n > 0 {
		return span{steps: n}, true
	}
	if d, err := time.ParseDuration(s); err == nil && d > 0 {
		return span{dur: d}, true
	}
	return span{}, false
}

// UnmarshalJSON reads a limit: a number of states, or a duration such as "5m".
func (s *span) UnmarshalJSON(b []byte) error {
	var n int
	var text string
	switch {
	case json.Unmarshal(b, &n) == nil:
		*s = span{steps: n}
	case json.Unmarshal(b, &text) != nil:
		return errors.New(`wake_every must be an integer (steps) or duration string (e.g. "5m")`)
	case text == "":
		*s = span{}
	default:
		d, err := time.ParseDuration(text)
		if err != nil {
			return fmt.Errorf("wake_every: %w", err)
		}
		*s = span{dur: d}
	}
	return nil
}

// A guard is one condition on a state, kept with the words it was written in.
type guard struct {
	text string
	test test
}

// A test is what a guard checks.
//
//sumtype:decl
type test interface{ isTest() }

type (
	// always
	always struct{}
	// key, !key: the key is there and truthy, or there and not
	set struct {
		key string
		not bool
	}
	// key=a|b, key!=a: the key reads as one of the values, or as none of them
	among struct {
		key    string
		values []string
		not    bool
	}
	// key<3, key>=0.5: the key is a number on that side of another
	compare struct {
		key  string
		op   op
		than float64
	}
	// key<@0-0.2: the key has moved that far from where it was when the bet was made
	moved struct {
		key string
		op  op
		by  float64
	}
)

func (always) isTest()  {}
func (set) isTest()     {}
func (among) isTest()   {}
func (compare) isTest() {}
func (moved) isTest()   {}

type op string

const (
	less    op = "<"
	atMost  op = "<="
	more    op = ">"
	atLeast op = ">="
	equal   op = "="
)

func (o op) holds(have, want float64) bool {
	switch o {
	case less:
		return have < want
	case atMost:
		return have <= want
	case more:
		return have > want
	case atLeast:
		return have >= want
	case equal:
		return have == want
	}
	return false
}

// parseGuards reads guards. In a bet (relative), key<@0+d measures from the
// value the key had when the bet was made.
func parseGuards(relative bool, texts ...string) []guard {
	gs := make([]guard, len(texts))
	for i, text := range texts {
		gs[i] = guard{text, parseTest(text, relative)}
	}
	return gs
}

func parseTest(text string, relative bool) test {
	i := strings.IndexAny(text, "<>=")
	switch {
	case text == "always":
		return always{}
	case i <= 0 && relative && strings.Contains(text, "@0"):
		return compare{than: math.NaN()} // @0 with nothing to compare never holds
	case i <= 0:
		key, not := strings.CutPrefix(text, "!")
		return set{key, not}
	}
	key, o, rest := text[:i], op(text[i:i+1]), text[i+1:]
	if o != equal && strings.HasPrefix(rest, "=") {
		o, rest = o+"=", rest[1:]
	}
	if by, ok := strings.CutPrefix(rest, "@0"); ok && relative {
		return moved{key, o, float(cmp.Or(by, "0"))}
	}
	if o == equal {
		key, not := strings.CutSuffix(key, "!")
		return among{key, strings.Split(rest, "|"), not}
	}
	return compare{key, o, float(rest)}
}

// float reads a number; what is not one is NaN, which no comparison holds against.
func float(s string) float64 {
	f, err := strconv.ParseFloat(s, 64)
	if err != nil {
		return math.NaN()
	}
	return f
}

// holds reports whether g is true of state. snap is what the state's numbers
// were when a bet was made; guards outside bets have none.
func (g guard) holds(state map[string]any, snap map[string]float64) bool {
	switch t := g.test.(type) {
	case always:
		return true
	case set:
		v, ok := lookup(state, t.key)
		return ok && truthy(v) != t.not
	case among:
		v, ok := lookup(state, t.key)
		if f, isFloat := v.(float64); isFloat {
			v = strconv.FormatFloat(f, 'f', -1, 64)
		}
		return ok && slices.Contains(t.values, fmt.Sprint(v)) != t.not
	case compare:
		have, ok := numberAt(state, t.key)
		return ok && t.op.holds(have, t.than)
	case moved:
		from, bet := snap[t.key]
		have, ok := numberAt(state, t.key)
		return bet && ok && t.op.holds(have, from+t.by)
	}
	return false
}

func holdsAll(gs []guard, state map[string]any, snap map[string]float64) bool {
	return !slices.ContainsFunc(gs, func(g guard) bool { return !g.holds(state, snap) })
}

// root is the top-level key a guard reads: the slot it waits on, if that is a slot.
func (g guard) root() string {
	key := strings.TrimPrefix(g.text, "!")
	if i := strings.IndexAny(key, "<>="); i > 0 {
		key = strings.TrimSuffix(key[:i], "!")
	}
	if dot := strings.IndexByte(key, '.'); dot > 0 {
		return key[:dot]
	}
	return key
}

// lookup follows a dotted key through objects and lists.
func lookup(state map[string]any, key string) (any, bool) {
	var v any = state
	for _, part := range strings.Split(key, ".") {
		switch m := v.(type) {
		case map[string]any:
			var ok bool
			if v, ok = m[part]; !ok {
				return nil, false
			}
		case []any:
			i, err := strconv.Atoi(part)
			if err != nil || i < 0 || i >= len(m) {
				return nil, false
			}
			v = m[i]
		default:
			return nil, false
		}
	}
	return v, true
}

func truthy(v any) bool {
	switch v := v.(type) {
	case nil:
		return false
	case bool:
		return v
	case float64:
		return v != 0
	case string:
		return v != ""
	case []any:
		return len(v) > 0
	case map[string]any:
		return len(v) > 0
	}
	return true
}

func number(v any) (float64, bool) {
	switch v := v.(type) {
	case float64:
		return v, true
	case bool:
		if v {
			return 1, true
		}
		return 0, true
	}
	return 0, false
}

func numberAt(state map[string]any, key string) (float64, bool) {
	v, _ := lookup(state, key)
	return number(v)
}
