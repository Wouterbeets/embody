package main

import (
	"encoding/json"
	"testing"
)

func betAgent(t *testing.T) *agent {
	t.Helper()
	a, err := open(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	return a
}

func play(t *testing.T, a *agent, reflex string, xs []*expectation, states ...string) {
	t.Helper()
	for _, raw := range states {
		var st map[string]any
		if err := json.Unmarshal([]byte(raw), &st); err != nil {
			t.Fatal(err)
		}
		a.step++
		a.check(st, []byte(raw))
		for _, x := range xs {
			a.owe(reflex, x, st, []byte(raw))
		}
	}
}

func expects(t *testing.T, raws ...string) []*expectation {
	t.Helper()
	var out []*expectation
	for _, raw := range raws {
		xs, err := parseExpect([]byte(raw))
		if err != nil || len(xs) != 1 {
			t.Fatalf("parseExpect(%s): %v %v", raw, xs, err)
		}
		out = append(out, xs...)
	}
	return out
}

func TestAnAtForecastThatAlreadyHoldsEarnsNothing(t *testing.T) {
	a := betAgent(t)
	play(t, a, "stand", expects(t, `{"guards":["paused=0"],"at":2}`),
		`{"paused":0}`, `{"paused":0}`, `{"paused":0}`, `{"paused":0}`, `{"paused":0}`, `{"paused":0}`)
	if s := a.score("stand"); s.Kept != 0 || s.Missed != 0 || s.Unbet != 4 {
		t.Fatalf("an at forecast that already held should count as unbet, got %+v", s)
	}
}

func TestAHoldAtForecastThatAlreadyHoldsEarnsNothing(t *testing.T) {
	a := betAgent(t)
	play(t, a, "stand", expects(t, `{"hold":["paused=0"],"at":2}`),
		`{"paused":0}`, `{"paused":0}`, `{"paused":0}`, `{"paused":0}`)
	if s := a.score("stand"); s.Kept != 0 || s.Unbet != 2 {
		t.Fatalf("hold with at settles on one state like any forecast, got %+v", s)
	}
}

func TestAnAtForecastOnAChangeEarnsKept(t *testing.T) {
	a := betAgent(t)
	play(t, a, "walk", expects(t, `{"guards":["x>@0+1"],"at":2}`),
		`{"x":1}`, `{"x":2}`, `{"x":3}`, `{"x":4}`, `{"x":5}`, `{"x":6}`)
	if s := a.score("walk"); s.Kept != 4 || s.Missed != 0 || s.Unbet != 0 {
		t.Fatalf("an at forecast on a change should earn kept, got %+v", s)
	}
}

func TestAnAtNearForecastEarnsKeptAndMissed(t *testing.T) {
	a := betAgent(t)
	play(t, a, "aim", expects(t, `{"near":{"x":5},"tol":0.5,"at":2}`),
		`{"x":1}`, `{"x":2}`, `{"x":3}`, `{"x":4}`, `{"x":5}`)
	if s := a.score("aim"); s.Kept != 1 || s.Missed != 2 || s.Unbet != 0 {
		t.Fatalf("a near forecast not yet true should earn kept and missed, got %+v", s)
	}
}

func TestAnAtForecastOnFieldsTheStateLacksEarnsNothing(t *testing.T) {
	a := betAgent(t)
	play(t, a, "ghost", expects(t, `{"near":{"ghost":1},"at":2}`),
		`{"x":1}`, `{"x":1}`, `{"x":1}`, `{"x":1}`)
	if s := a.score("ghost"); s.Kept != 0 || s.Unbet != 2 {
		t.Fatalf("a forecast that tested nothing should count as unbet, got %+v", s)
	}
}

func TestAnAlreadyTrueBetThatMissesSurprisesButLeavesPrecision(t *testing.T) {
	for raw, states := range map[string][]string{
		`{"guards":["paused=0"],"at":2}`:     {`{"paused":0}`, `{"paused":0}`, `{"paused":1}`},
		`{"guards":["paused=0"],"within":2}`: {`{"paused":0}`, `{"paused":0}`, `{"paused":1}`, `{"paused":1}`},
	} {
		a := betAgent(t)
		play(t, a, "stand", expects(t, raw), states...)
		s := a.score("stand")
		if s.Kept != 0 || s.Missed != 0 || s.precision() != 0.9 {
			t.Fatalf("%s: an already-true bet that missed should leave precision alone, got %+v", raw, s)
		}
		var bits float64
		for key, b := range a.misses {
			if key.reflex == "stand" {
				bits += b
			}
		}
		if bits <= 0 {
			t.Fatalf("%s: an already-true bet that missed should still surprise, misses %v", raw, a.misses)
		}
	}
}

func TestAKeptAlreadyTrueBetDoesNotResetTheMissRun(t *testing.T) {
	a := betAgent(t)
	play(t, a, "walk", expects(t, `{"guards":["paused=0"],"at":1}`, `{"guards":["x>@0"],"at":1}`),
		`{"paused":0,"x":1}`, `{"paused":0,"x":1}`, `{"paused":0,"x":1}`)
	s := a.score("walk")
	if s.Kept != 0 || s.Missed != 2 || s.Unbet != 2 {
		t.Fatalf("got %+v", s)
	}
	if run := a.misses[missKey{"walk", "", true}]; run < 4 {
		t.Fatalf("a trivially kept bet reset the miss run to %.2f bits", run)
	}
}

func TestAHoldThatAlreadyHoldsStillEarnsKept(t *testing.T) {
	a := betAgent(t)
	play(t, a, "stand", []*expectation{newExpectation([]string{"paused=0"}, true, "3")},
		`{"paused":0}`, `{"paused":0}`, `{"paused":0}`, `{"paused":0}`, `{"paused":0}`)
	if s := a.score("stand"); s.Kept != 1 || s.Unbet != 0 || s.Missed != 0 {
		t.Fatalf("a hold that stays true for its span should earn kept, got %+v", s)
	}
}
