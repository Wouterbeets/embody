package main

import (
	"bytes"
	"cmp"
	"encoding/json"
	"errors"
	"fmt"
	"maps"
	"math"
	"slices"
	"strconv"
	"strings"

	"github.com/wouterbeets/embody/resident"
)

// An expectation is what a reflex bets the world will do: guards that will
// hold, fields that will be near values, within a span or at a state.
type expectation struct {
	Guards  []string           `json:"guards,omitempty"`
	Near    map[string]float64 `json:"near,omitempty"`
	Tol     map[string]float64 `json:"tol,omitempty"`
	Within  any                `json:"within,omitempty"`
	At      int                `json:"at,omitempty"`
	By      int                `json:"by,omitempty"`
	Hold    bool               `json:"hold,omitempty"`
	Subject *string            `json:"subject,omitempty"`
	rules   []guard
	within  span
}

func (x *expectation) setWithin(w string) error {
	w = strings.TrimSpace(w)
	sp, ok := parseSpan(w)
	switch {
	case w == "":
	case !ok:
		return fmt.Errorf("within %q is neither a number of states nor a duration such as 2m", w)
	case sp.steps > 0:
		x.within.steps, x.Within = sp.steps, sp.steps
	default:
		x.within.dur, x.Within = sp.dur, w
	}
	return nil
}

// headerExpectations are the bets a script's header makes: # expect: within
// # within:, and # hold: for # for:, else # within:, else one state.
func headerExpectations(e *edge) []*expectation {
	var out []*expectation
	if len(e.expect) > 0 {
		out = append(out, newExpectation(e.expect, false, e.within))
	}
	if len(e.hold) > 0 {
		out = append(out, newExpectation(e.hold, true, cmp.Or(e.holdFor, e.within, "1")))
	}
	return out
}

func newExpectation(guards []string, hold bool, within string) *expectation {
	x := &expectation{Guards: guards, Hold: hold, rules: parseGuards(true, guards...)}
	_ = x.setWithin(within) // a span that does not parse leaves the bet due on the next state
	return x
}

func predictExpectation(p *resident.Predict) []*expectation {
	if p == nil {
		return nil
	}
	return []*expectation{{Near: p.Expect, Tol: p.Tol, At: p.Horizon}}
}

// parseExpect reads a reply's expect: guards as a string or a list, or an
// object. An expect that says nothing is no bet.
func parseExpect(raw json.RawMessage) ([]*expectation, error) {
	raw = bytes.TrimSpace(raw)
	x := &expectation{}
	var err error
	switch {
	case len(raw) == 0 || string(raw) == "null":
		return nil, nil
	case raw[0] == '{':
		err = x.fill(raw)
	case raw[0] == '"':
		var s string
		if err = json.Unmarshal(raw, &s); err != nil {
			err = fmt.Errorf("read expect: %w", err)
		}
		x.Guards = strings.Fields(s)
	case raw[0] == '[':
		if err = json.Unmarshal(raw, &x.Guards); err != nil {
			err = fmt.Errorf("expect as a list holds guard strings: %w", err)
		}
	default:
		err = fmt.Errorf("expect is %s: give guards as a string or list, or an object with guards, near, tol, within, at, hold, subject", resident.Tail(raw, 80))
	}
	if err != nil || len(x.Guards) == 0 && len(x.Near) == 0 {
		return nil, err
	}
	x.rules = parseGuards(true, x.Guards...)
	return []*expectation{x}, nil
}

// guardsIn reads the guards of an expect nested in another, and whether it said anything.
func guardsIn(raw json.RawMessage) ([]string, bool, error) {
	xs, err := parseExpect(raw)
	if len(xs) == 0 {
		return nil, false, err
	}
	return xs[0].Guards, true, nil
}

// setField reads one field of an expect object.
func (x *expectation) setField(k string, v json.RawMessage) error {
	var n float64
	switch k {
	case "guards":
		guards, _, err := guardsIn(v)
		x.Guards = guards
		return err
	case "near":
		return json.Unmarshal(v, &x.Near)
	case "tol":
		if json.Unmarshal(v, &n) != nil {
			return json.Unmarshal(v, &x.Tol)
		}
		x.Tol = map[string]float64{"*": n}
		return nil
	case "within", "for":
		return x.fillWithin(v)
	case "at":
		err := json.Unmarshal(v, &n)
		x.At = min(max(int(math.Round(n)), 1), 500)
		return err
	case "by":
		err := json.Unmarshal(v, &n)
		x.By = min(max(int(math.Round(n)), 1), 500)
		return err
	case "hold":
		if json.Unmarshal(v, &x.Hold) == nil {
			return nil
		}
		guards, said, err := guardsIn(v)
		x.Guards, x.Hold = append(x.Guards, guards...), said
		return err
	case "subject":
		var s string
		x.Subject = &s
		return json.Unmarshal(v, &s)
	}
	return errors.New("unknown field: expect takes guards, near, tol, within, for, at, by, hold and subject")
}

func (x *expectation) fillWithin(v json.RawMessage) error {
	var n float64
	var s string
	if json.Unmarshal(v, &n) == nil {
		return x.setWithin(strconv.Itoa(int(math.Round(n))))
	}
	if err := json.Unmarshal(v, &s); err != nil {
		return err
	}
	return x.setWithin(s)
}

// fill reads an expect object, field by field in the order of their names.
func (x *expectation) fill(raw json.RawMessage) error {
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(raw, &fields); err != nil {
		return fmt.Errorf("read expect: %w", err)
	}
	for _, k := range slices.Sorted(maps.Keys(fields)) {
		if err := x.setField(k, fields[k]); err != nil {
			return fmt.Errorf("expect.%s: %w", k, err)
		}
	}
	if n := btoi(x.At > 0) + btoi(x.By > 0) + btoi(x.Within != nil); n > 1 {
		return errors.New("expect takes one of within (true by then), at (on that state) and by (when its fields arrive), not two")
	}
	if x.By > 0 && x.Hold {
		return errors.New("expect.by settles once, when its fields arrive: it takes no hold")
	}
	return nil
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

// snapshot notes the numbers that the bet's @0 guards measure from.
func (x *expectation) snapshot(state map[string]any) map[string]float64 {
	var snap map[string]float64
	for _, g := range x.rules {
		m, relative := g.test.(moved)
		if !relative {
			continue
		}
		if n, ok := numberAt(state, m.key); ok {
			if snap == nil {
				snap = map[string]float64{}
			}
			snap[m.key] = n
		}
	}
	return snap
}

// settle reports whether the expectation holds of state and, when it does
// not, what was expected. A forecast passes over a field the state lacks.
func (x *expectation) settle(state map[string]any, snap map[string]float64) (bool, string) {
	if !holdsAll(x.rules, state, snap) {
		return false, x.String()
	}
	for _, k := range slices.Sorted(maps.Keys(x.Near)) {
		want, t := x.Near[k], x.tolerance(k)
		got, ok := numberAt(state, k)
		switch {
		case !ok && x.At == 0 && x.By == 0:
			return false, x.String()
		case ok && math.Abs(got-want) > t:
			return false, fmt.Sprintf("%s=%g±%g (got %g)", k, want, t, got)
		}
	}
	return true, ""
}

func (x *expectation) vacuous(state map[string]any) bool {
	if len(x.rules) > 0 {
		return false
	}
	for k := range x.Near {
		if _, ok := numberAt(state, k); ok {
			return false
		}
	}
	return true
}

func (x *expectation) timeframeSec(dt float64) float64 {
	if x.within.dur > 0 {
		return x.within.dur.Seconds()
	}
	return float64(max(x.At, x.By, x.within.steps, 1)) * dt
}

func btoi(b bool) int {
	if b {
		return 1
	}
	return 0
}

// evident reports whether the state carries every field the expectation
// names, so that it can be judged now.
func (x *expectation) evident(state map[string]any) bool {
	for _, g := range x.rules {
		if k, ok := g.field(); ok {
			if _, has := lookup(state, k); !has {
				return false
			}
		}
	}
	for k := range x.Near {
		if _, ok := numberAt(state, k); !ok {
			return false
		}
	}
	return true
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
