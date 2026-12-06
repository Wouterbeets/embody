package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"maps"
	"math"
	"slices"
	"strconv"
	"strings"
	"time"

	"embody/resident"
)

type expectation struct {
	Guards  []string           `json:"guards,omitempty"`
	Near    map[string]float64 `json:"near,omitempty"`
	Tol     map[string]float64 `json:"tol,omitempty"`
	Within  any                `json:"within,omitempty"`
	At      int                `json:"at,omitempty"`
	Hold    bool               `json:"hold,omitempty"`
	Subject *string            `json:"subject,omitempty"`
	steps   int
	until   time.Duration
}

func (x *expectation) setWithin(w string) error {
	w = strings.TrimSpace(w)
	if w == "" {
		return nil
	}
	if n, err := strconv.Atoi(w); err == nil && n > 0 {
		x.steps, x.Within = n, n
		return nil
	}
	d, err := time.ParseDuration(w)
	if err != nil || d <= 0 {
		return fmt.Errorf("within %q is neither a number of states nor a duration such as 2m", w)
	}
	x.until, x.Within = d, w
	return nil
}

func headerExpectations(e *edge) []*expectation {
	var out []*expectation
	if len(e.expect) > 0 {
		x := &expectation{Guards: e.expect}
		x.setWithin(e.within)
		out = append(out, x)
	}
	if len(e.hold) > 0 {
		x := &expectation{Guards: e.hold, Hold: true}
		if e.holdFor != "" {
			x.setWithin(e.holdFor)
		} else if e.within != "" {
			x.setWithin(e.within)
		} else {
			x.steps, x.Within = 1, 1
		}
		out = append(out, x)
	}
	return out
}

func predictExpectation(p *resident.Predict) *expectation {
	if p == nil || len(p.Expect) == 0 {
		return nil
	}
	return &expectation{Near: p.Expect, Tol: p.Tol, At: p.Horizon}
}

func parseExpect(raw json.RawMessage) (*expectation, error) {
	raw = bytes.TrimSpace(raw)
	if len(raw) == 0 || string(raw) == "null" {
		return nil, nil
	}
	var guards []string
	switch raw[0] {
	case '"':
		var s string
		if err := json.Unmarshal(raw, &s); err != nil {
			return nil, fmt.Errorf("read expect: %w", err)
		}
		guards = strings.Fields(s)
	case '[':
		if err := json.Unmarshal(raw, &guards); err != nil {
			return nil, fmt.Errorf("expect as a list holds guard strings: %w", err)
		}
	case '{':
		return parseExpectObject(raw)
	default:
		return nil, fmt.Errorf("expect is %s: give guards as a string or list, or an object with guards, near, tol, within, at, hold, subject", resident.Tail(raw, 80))
	}
	if len(guards) == 0 {
		return nil, nil
	}
	return &expectation{Guards: guards}, nil
}

func parseExpectObject(raw json.RawMessage) (*expectation, error) {
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(raw, &fields); err != nil {
		return nil, fmt.Errorf("read expect: %w", err)
	}
	x := &expectation{}
	for k, v := range fields {
		var err error
		switch k {
		case "guards":
			var g *expectation
			if g, err = parseExpect(v); err == nil && g != nil {
				x.Guards = g.Guards
			}
		case "near":
			err = json.Unmarshal(v, &x.Near)
		case "tol":
			var all float64
			if json.Unmarshal(v, &all) == nil {
				x.Tol = map[string]float64{"*": all}
			} else {
				err = json.Unmarshal(v, &x.Tol)
			}
		case "within", "for":
			var n float64
			var s string
			if json.Unmarshal(v, &n) == nil {
				err = x.setWithin(strconv.Itoa(int(math.Round(n))))
			} else if err = json.Unmarshal(v, &s); err == nil {
				err = x.setWithin(s)
			}
		case "at":
			var n float64
			if err = json.Unmarshal(v, &n); err == nil {
				x.At = min(max(int(math.Round(n)), 1), 500)
			}
		case "hold":
			if err = json.Unmarshal(v, &x.Hold); err != nil {
				var g *expectation
				if g, err = parseExpect(v); err == nil && g != nil {
					x.Guards = append(x.Guards, g.Guards...)
					x.Hold = true
				}
			}
		case "subject":
			var s string
			if err = json.Unmarshal(v, &s); err == nil {
				x.Subject = &s
			}
		default:
			err = fmt.Errorf("unknown field: expect takes guards, near, tol, within, for, at, hold and subject")
		}
		if err != nil {
			return nil, fmt.Errorf("expect.%s: %w", k, err)
		}
	}
	if x.At > 0 && x.Within != nil {
		return nil, fmt.Errorf("expect takes within (by then) or at (on that state), not both")
	}
	if len(x.Guards) == 0 && len(x.Near) == 0 {
		return nil, nil
	}
	return x, nil
}

func (x *expectation) tolerance(k string) float64 {
	if t := x.Tol[k]; t > 0 {
		return t
	}
	if t := x.Tol["*"]; t > 0 {
		return t
	}
	return 0.25
}

func (x *expectation) snapshot(state map[string]any) map[string]float64 {
	var snap map[string]float64
	for _, g := range x.Guards {
		if !strings.Contains(g, "@0") {
			continue
		}
		if i := strings.IndexAny(g, "<>="); i > 0 {
			key := strings.TrimSuffix(g[:i], "!")
			if v, ok := lookup(state, key); ok {
				if n, isNum := number(v); isNum {
					if snap == nil {
						snap = map[string]float64{}
					}
					snap[key] = n
				}
			}
		}
	}
	return snap
}

func holdsWithSnap(guards []string, state map[string]any, snap map[string]float64) bool {
	for _, g := range guards {
		if !holdsOneSnap(g, state, snap) {
			return false
		}
	}
	return true
}

func holdsOneSnap(g string, state map[string]any, snap map[string]float64) bool {
	if !strings.Contains(g, "@0") {
		return holdsOne(g, state)
	}
	i := strings.IndexAny(g, "<>=")
	if i <= 0 {
		return false
	}
	key, op, rest := g[:i], g[i:i+1], g[i+1:]
	if op != "=" && strings.HasPrefix(rest, "=") {
		op, rest = op+"=", rest[1:]
	}
	if !strings.HasPrefix(rest, "@0") {
		return holdsOne(g, state)
	}
	base, ok := snap[key]
	if !ok {
		return false
	}
	delta := 0.0
	if tail := rest[2:]; tail != "" {
		d, err := strconv.ParseFloat(tail, 64)
		if err != nil {
			return false
		}
		delta = d
	}
	v, found := lookup(state, key)
	if !found {
		return false
	}
	got, isNum := number(v)
	if !isNum {
		return false
	}
	target := base + delta
	switch op {
	case "<":
		return got < target
	case "<=":
		return got <= target
	case ">":
		return got > target
	case ">=":
		return got >= target
	case "=":
		return got == target
	}
	return false
}

func (x *expectation) settle(state map[string]any) (bool, string) {
	return x.settleSnap(state, nil)
}

func (x *expectation) settleSnap(state map[string]any, snap map[string]float64) (bool, string) {
	if !holdsWithSnap(x.Guards, state, snap) {
		return false, x.String()
	}
	for _, k := range slices.Sorted(maps.Keys(x.Near)) {
		want, t := x.Near[k], x.tolerance(k)
		v, found := lookup(state, k)
		got, isNum := number(v)
		if !found || !isNum {
			if x.At > 0 {
				continue
			}
			return false, x.String()
		}
		if math.Abs(got-want) > t {
			return false, fmt.Sprintf("%s=%g±%g (got %g)", k, want, t, got)
		}
	}
	return true, ""
}

func (x *expectation) holdsOn(state map[string]any) bool {
	return x.holdsOnSnap(state, nil)
}

func (x *expectation) holdsOnSnap(state map[string]any, snap map[string]float64) bool {
	if !holdsWithSnap(x.Guards, state, snap) {
		return false
	}
	for k, want := range x.Near {
		v, found := lookup(state, k)
		got, isNum := number(v)
		if !found || !isNum || math.Abs(got-want) > x.tolerance(k) {
			return false
		}
	}
	return true
}

func (x *expectation) timeframeSec(dt float64) float64 {
	if x.until > 0 {
		return x.until.Seconds()
	}
	if x.At > 0 {
		return float64(x.At) * dt
	}
	if x.steps > 0 {
		return float64(x.steps) * dt
	}
	return dt
}

func (x *expectation) String() string {
	parts := slices.Clone(x.Guards)
	for _, k := range slices.Sorted(maps.Keys(x.Near)) {
		parts = append(parts, fmt.Sprintf("%s=%g±%g", k, x.Near[k], x.tolerance(k)))
	}
	if x.Hold {
		return "hold " + strings.Join(parts, " ")
	}
	return strings.Join(parts, " ")
}

func (x *expectation) subject(state map[string]any) string {
	if x.Subject != nil {
		return *x.Subject
	}
	return subjectOf(state)
}
