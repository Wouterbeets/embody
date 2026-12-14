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
	"time"

	"github.com/wouterbeets/embody/resident"
)

// An expectation is what a reflex bets the world will do: guards that will
// hold, fields that will be near values, within a span or at a state.
type expectation struct {
	ID        string             `json:"id,omitempty"`
	Skill     string             `json:"skill,omitempty"`
	Guards    []string           `json:"guards,omitempty"`
	Near      map[string]float64 `json:"near,omitempty"`
	Tol       map[string]float64 `json:"tol,omitempty"`
	Within    any                `json:"within,omitempty"`
	At        int                `json:"at,omitempty"`
	By        int                `json:"by,omitempty"`
	Hold      bool               `json:"hold,omitempty"`
	Subject   *string            `json:"subject,omitempty"`
	rules     []guard
	within    span
	str       string
	nearKeys  []string
	nearParts [][]string
	nearSteps [][]resident.PathStep
	hasNear1  bool
	near1     resident.NearItem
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
	case "id", "skill":
		var s string
		if err := json.Unmarshal(v, &s); err != nil || !validLabel(s) {
			return errors.New("use a nonempty label of at most 96 letters, digits or ._:-")
		}
		if k == "id" {
			x.ID = s
		} else {
			x.Skill = s
		}
		return nil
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
	case "at", "by":
		if err := json.Unmarshal(v, &n); err != nil {
			return fmt.Errorf("read horizon: %w", err)
		}
		if x.ID == "" {
			// Preserve the legacy streaming queue limit and rounding.
			n = min(max(math.Round(n), 1), 500)
		} else if n < 1 || n > 1_000_000 || math.Trunc(n) != n {
			return errors.New("use a positive integer horizon up to 1000000")
		}
		if k == "at" {
			x.At = int(n)
		} else {
			x.By = int(n)
		}
		return nil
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
	return errors.New("unknown field: expect takes id, skill, guards, near, tol, within, for, at, by, hold and subject")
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

// Read the ID first: named attempts and streaming forecasts have different bounds.
func (x *expectation) fill(raw json.RawMessage) error {
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(raw, &fields); err != nil {
		return fmt.Errorf("read expect: %w", err)
	}
	if id, ok := fields["id"]; ok {
		if err := x.setField("id", id); err != nil {
			return fmt.Errorf("expect.id: %w", err)
		}
		delete(fields, "id")
	}
	for _, k := range slices.Sorted(maps.Keys(fields)) {
		if err := x.setField(k, fields[k]); err != nil {
			return fmt.Errorf("expect.%s: %w", k, err)
		}
	}
	if n := btoi(x.At > 0) + btoi(x.By > 0) + btoi(x.Within != nil); n > 1 {
		return errors.New("expect takes one of within (true by then), at (on that state) and by (when its fields arrive), not two")
	}
	if x.ID != "" {
		if x.Subject != nil || len(x.Guards)+len(x.Near) == 0 || x.At == 0 && x.By == 0 && x.Within == nil {
			return errors.New("an attempt needs guards or near and a deadline (within, at or by); it owns the current subject")
		}
		if x.within.steps > 1_000_000 || x.within.dur > time.Hour || x.At > 0 && x.Hold {
			return errors.New("attempts allow up to 1000000 steps or 1h; use hold with for, not at")
		}
		for _, text := range x.Guards {
			if err := validateGuard(text, true); err != nil {
				return fmt.Errorf("attempt %s: %w", x.ID, err)
			}
		}
	} else if x.Skill != "" {
		return errors.New("expect.skill needs a unique expect.id per attempt")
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

func (x *expectation) ensureNear() {
	if len(x.Near) == 0 || len(x.nearKeys) == len(x.Near) {
		return
	}
	if len(x.Near) == 1 {
		for k := range x.Near {
			x.nearKeys = []string{k}
			x.nearParts = [][]string{strings.Split(k, ".")}
			x.nearSteps = [][]resident.PathStep{resident.CompilePath(k)}
		}
		return
	}
	x.nearKeys = slices.Sorted(maps.Keys(x.Near))
	x.nearParts = make([][]string, len(x.nearKeys))
	x.nearSteps = make([][]resident.PathStep, len(x.nearKeys))
	for i, k := range x.nearKeys {
		x.nearParts[i] = strings.Split(k, ".")
		x.nearSteps[i] = resident.CompilePath(k)
	}
}

// snapshot notes the numbers that the bet's @0 guards measure from.
func (x *expectation) snapshot(state map[string]any) map[string]float64 {
	return x.snapshotFrame(&frame{m: state})
}

func (x *expectation) snapshotFrame(f *frame) map[string]float64 {
	var snap map[string]float64
	for i := range x.rules {
		g := &x.rules[i]
		m, relative := g.test.(moved)
		if !relative {
			continue
		}
		if n, ok := f.numberAt(g.steps, g.parts, m.key); ok {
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
	return x.settleFrame(&frame{m: state}, snap)
}

func (x *expectation) settleFrame(f *frame, snap map[string]float64) (bool, string) {
	if len(x.rules) > 0 && !holdsAllFrame(x.rules, f, snap) {
		return false, x.String()
	}
	if x.hasNear1 {
		t := x.near1.Tol
		if t <= 0 {
			t = 0.25
		}
		got, ok := f.numberAt(x.near1.Steps, nil, x.near1.Key)
		switch {
		case !ok && x.At == 0 && x.By == 0:
			return false, x.String()
		case ok && math.Abs(got-x.near1.Want) > t:
			return false, fmt.Sprintf("%s=%g±%g (got %g)", x.near1.Key, x.near1.Want, t, got)
		}
		return true, ""
	}
	if len(x.Near) == 0 {
		return true, ""
	}
	if len(x.Near) == 1 && len(x.nearKeys) == 0 {
		for k, want := range x.Near {
			t := x.tolerance(k)
			got, ok := f.numberAt(nil, nil, k)
			switch {
			case !ok && x.At == 0 && x.By == 0:
				return false, x.String()
			case ok && math.Abs(got-want) > t:
				return false, fmt.Sprintf("%s=%g±%g (got %g)", k, want, t, got)
			}
		}
		return true, ""
	}
	x.ensureNear()
	for i, k := range x.nearKeys {
		want, t := x.Near[k], x.tolerance(k)
		got, ok := f.numberAt(x.nearSteps[i], x.nearParts[i], k)
		switch {
		case !ok && x.At == 0 && x.By == 0:
			return false, x.String()
		case ok && math.Abs(got-want) > t:
			return false, fmt.Sprintf("%s=%g±%g (got %g)", k, want, t, got)
		}
	}
	return true, ""
}

func (x *expectation) vacuousFrame(f *frame) bool {
	if len(x.rules) > 0 {
		return false
	}
	if x.hasNear1 {
		_, ok := f.numberAt(x.near1.Steps, nil, x.near1.Key)
		return !ok
	}
	if len(x.Near) == 1 && len(x.nearKeys) == 0 {
		for k := range x.Near {
			if _, ok := f.numberAt(nil, nil, k); ok {
				return false
			}
		}
		return true
	}
	x.ensureNear()
	for i, k := range x.nearKeys {
		if _, ok := f.numberAt(x.nearSteps[i], x.nearParts[i], k); ok {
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
	return x.evidentFrame(&frame{m: state})
}

func (x *expectation) evidentFrame(f *frame) bool {
	for i := range x.rules {
		g := &x.rules[i]
		if k, ok := g.field(); ok {
			if !f.existsAt(g.steps, g.parts, k) {
				return false
			}
		}
	}
	if x.hasNear1 {
		_, ok := f.numberAt(x.near1.Steps, nil, x.near1.Key)
		return ok
	}
	if len(x.Near) > 0 {
		x.ensureNear()
		for i, k := range x.nearKeys {
			if _, ok := f.numberAt(x.nearSteps[i], x.nearParts[i], k); !ok {
				return false
			}
		}
	}
	return true
}

func (x *expectation) String() string {
	if x.str != "" {
		return x.str
	}
	if x.hasNear1 && len(x.Guards) == 0 {
		t := x.near1.Tol
		if t <= 0 {
			t = 0.25
		}
		s := fmt.Sprintf("%s=%g±%g", x.near1.Key, x.near1.Want, t)
		if x.Hold {
			s = "hold " + s
		}
		x.str = s
		return s
	}
	if len(x.Near) == 0 && len(x.Guards) == 1 && !x.Hold {
		x.str = x.Guards[0]
		return x.str
	}
	parts := slices.Clone(x.Guards)
	if len(x.Near) > 0 {
		x.ensureNear()
		for _, k := range x.nearKeys {
			parts = append(parts, fmt.Sprintf("%s=%g±%g", k, x.Near[k], x.tolerance(k)))
		}
	}
	s := strings.Join(parts, " ")
	if x.Hold {
		s = "hold " + s
	}
	x.str = s
	return s
}

func (x *expectation) subjectFrame(f *frame) string {
	if x.Subject != nil {
		return *x.Subject
	}
	return f.subject()
}
