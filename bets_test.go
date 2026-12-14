package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"path/filepath"
	"strings"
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

func TestHeldFailureShowsLatestStderrUntilRecovery(t *testing.T) {
	a := betAgent(t)
	installCmd(t, a.home, "bad", "#!/bin/sh\n# when: always\nprintf 'trace\\nmissing module\\n' >&2\nexit 1\n")
	var err error
	a.graph, err = loadGraph(a.home)
	if err != nil {
		t.Fatal(err)
	}
	line := []byte(`{}`)
	_, err = a.once("bad", line)
	if err == nil {
		t.Fatal("expected failure")
	}
	a.withdraw("bad", causeFailed, "older", line, 0, "")
	a.withdraw("bad", causeFailed, err.Error(), line, 0, "")
	for _, asJSON := range []bool{false, true} {
		got := a.inspectStatus(asJSON).Message
		if !strings.Contains(got, "held:failed") || !strings.Contains(got, "missing module") || strings.Contains(got, "trace") {
			t.Fatal(got)
		}
	}
	a.recovered("bad")
	if got := a.inspectStatus(true).Message; strings.Contains(got, "missing module") {
		t.Fatal(got)
	}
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
			a.owe(reflex, x, st, []byte(raw), nil)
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
		if a.misses.of("stand") <= 0 {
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
	if run := a.misses.at(missKey{"walk", "", true, false}); run < 4 {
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

func TestSurpriseSinceTheLastKeptBetOutweighsALongRecord(t *testing.T) {
	a := betAgent(t)
	a.limits.RequireBets, a.limits.Surprise = true, 6
	a.graph = map[string]*edge{"old": {name: "old"}, "new": {name: "new"}}
	xs := expects(t, `{"guards":["n>@0"],"within":1}`)
	var states []string
	for n := range 101 {
		states = append(states, fmt.Sprintf(`{"n":%d}`, n))
	}
	play(t, a, "old", xs, states...)
	old := &proposal{e: a.graph["old"], want: 1, expects: xs}
	fresh := &proposal{e: a.graph["new"], want: 0.9, expects: xs}
	if old.trust, fresh.trust = a.trustOf(old), a.trustOf(fresh); old.worth() <= fresh.worth() {
		t.Fatalf("a long record should win before the world changes: %v vs %v", old.worth(), fresh.worth())
	}
	play(t, a, "old", xs, `{"n":100}`, `{"n":100}`, `{"n":100}`)
	if old.trust, fresh.trust = a.trustOf(old), a.trustOf(fresh); old.worth() >= fresh.worth() {
		t.Fatalf("after the world stopped keeping its bets, %v of old should lose to %v of new", old.worth(), fresh.worth())
	}
}

func state(t *testing.T, raw string) map[string]any {
	t.Helper()
	var st map[string]any
	if err := json.Unmarshal([]byte(raw), &st); err != nil {
		t.Fatal(err)
	}
	return st
}

func TestAForecastOnOneSubjectDoesNotSettleOnAnother(t *testing.T) {
	a := betAgent(t)
	x := expects(t, `{"near":{"x":1},"tol":0.5,"at":1}`)[0]
	a.step++
	a.owe("aim", x, state(t, `{"subject":"A","x":0}`), nil, nil)
	for _, raw := range []string{`{"subject":"B","x":1}`, `{"subject":"B","x":1}`} {
		a.step++
		a.check(state(t, raw), []byte(raw))
	}
	if s := a.score("aim"); s.Kept != 0 || s.Missed != 0 {
		t.Fatalf("a forecast about A settled on B, got %+v", s)
	}
	a.step++
	a.check(state(t, `{"subject":"A","x":0}`), nil)
	if s := a.score("aim"); s.Kept != 0 || s.Missed != 1 || a.reflex("aim").forecasts != 0 {
		t.Fatalf("a forecast about A should settle on the next state about A, got %+v", s)
	}
}

func TestAForecastNamingAMissingFieldIsJudgedAlikeWhenMadeAndWhenSettled(t *testing.T) {
	for _, c := range []struct {
		states      []string
		kept, unbet int
	}{
		{[]string{`{"x":1}`, `{"x":1}`}, 0, 1},
		{[]string{`{"x":0}`, `{"x":1}`}, 1, 0},
	} {
		a := betAgent(t)
		x := expects(t, `{"near":{"x":1,"missing":1},"tol":0.5,"at":1}`)[0]
		a.step++
		a.owe("aim", x, state(t, c.states[0]), nil, nil)
		a.step++
		a.check(state(t, c.states[1]), nil)
		if s := a.score("aim"); s.Kept != c.kept || s.Unbet != c.unbet || s.Missed != 0 {
			t.Fatalf("%v: want kept %d unbet %d, got %+v", c.states, c.kept, c.unbet, s)
		}
	}
}

func TestALearnedScoreHistoryCannotRewriteTheLocalLedger(t *testing.T) {
	scored := func(kept, missed int) string {
		dir := t.TempDir()
		home := filepath.Join(dir, "home")
		if _, err := open(dir); err != nil {
			t.Fatal(err)
		}
		if _, err := self(home, []byte("#!/bin/sh\n# expect: x>@0\ncat >/dev/null\n"), "make", "command", "walk", "walk"); err != nil {
			t.Fatal(err)
		}
		b, err := open(dir)
		if err != nil {
			t.Fatal(err)
		}
		line := fmt.Sprintf(`{"name":"embody.scored","payload":{"reflex":"walk","rev":%q,"kept":%d,"missed":%d}}`, b.graph["walk"].rev, kept, missed)
		if _, err := self(home, []byte(line+"\n"), "hear"); err != nil {
			t.Fatal(err)
		}
		return home
	}
	donor, mine := scored(100, 0), scored(0, 20)
	account := filepath.Join(t.TempDir(), "account")
	if _, err := self(donor, nil, "give", "embody.scored", account); err != nil {
		t.Fatal(err)
	}
	if _, err := self(mine, nil, "learn", account); err != nil {
		t.Fatal(err)
	}
	a, err := open(filepath.Dir(mine))
	if err != nil {
		t.Fatal(err)
	}
	if s := a.score("walk"); s.Kept != 0 || s.Missed != 20 {
		t.Fatalf("a learned score history replaced the local one: %+v", s)
	}
}

func TestAForecastOfAReplacedRevisionDoesNotScoreItsSuccessor(t *testing.T) {
	a := betAgent(t)
	a.graph = map[string]*edge{"aim": {name: "aim", rev: "A"}}
	a.step++
	a.owe("aim", expects(t, `{"near":{"x":1},"tol":0.5,"at":1}`)[0], state(t, `{"x":0}`), nil, nil)
	a.swap([]string{"aim"}, map[string]*edge{"aim": {name: "aim", rev: "B"}})
	a.step++
	a.check(state(t, `{"x":0}`), nil)
	if s, r := a.score("aim"), a.reflex("aim"); s.Kept != 0 || s.Missed != 0 || r.forecasts != 0 {
		t.Fatalf("revision B was scored on revision A's forecast: %+v, %d forecasts open", s, r.forecasts)
	}
}

func TestAKeptInvariantDoesNotEraseTheSurpriseOfAFailedOutcome(t *testing.T) {
	a := betAgent(t)
	a.limits.Surprise = 100
	xs := []*expectation{expects(t, `{"guards":["published=1"],"within":1}`)[0], newExpectation([]string{"app_running=1"}, true, "1")}
	var states []string
	for range 7 {
		states = append(states, `{"published":0,"app_running":1}`)
	}
	play(t, a, "post", xs, states...)
	if s := a.score("post"); s.Missed == 0 || s.Kept == 0 || a.misses.of("post") == 0 {
		t.Fatalf("kept invariants erased the surprise of %d failed outcomes: %+v, %v", s.Missed, s, a.misses)
	}
}

func BenchmarkTrustOf500x5000(b *testing.B) {
	a, err := open(b.TempDir())
	if err != nil {
		b.Fatal(err)
	}
	a.limits.RequireBets = true
	x := &expectation{Guards: []string{"x>@0"}}
	var props []*proposal
	for i := range 500 {
		e := &edge{name: fmt.Sprintf("r%d", i)}
		a.graph[e.name] = e
		props = append(props, &proposal{e: e, expects: []*expectation{x}})
		for j := range 10 {
			a.miss(&bet{reflex: e.name, subject: fmt.Sprintf("s%d", j), x: x}, missKey{e.name, fmt.Sprintf("s%d", j), false, false}, "", nil)
		}
	}
	b.ResetTimer()
	for range b.N {
		for _, p := range props {
			p.trust = a.trustOf(p)
		}
	}
}

func TestTrustIsTheSameAfterARestart(t *testing.T) {
	dir := t.TempDir()
	if _, err := open(dir); err != nil {
		t.Fatal(err)
	}
	if _, err := self(filepath.Join(dir, "home"), []byte("#!/bin/sh\n# expect: x>@0\ncat >/dev/null\n"), "make", "command", "walk", "walk"); err != nil {
		t.Fatal(err)
	}
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	a.limits.RequireBets, a.limits.Surprise = true, 20
	xs := expects(t, `{"guards":["x>@0"],"within":1}`)
	var states []string
	for n := range 300 {
		states = append(states, fmt.Sprintf(`{"x":%d}`, n))
	}
	for s := range 10 {
		raw, _ := json.Marshal(map[string]any{"subject": fmt.Sprintf(`s"\%d`, s), "x": 0})
		states = append(states, string(raw), string(raw))
	}
	play(t, a, "walk", xs, states...)
	p := &proposal{e: a.graph["walk"], want: 1, expects: xs}
	before := a.trustOf(p)
	a.keepScores()
	a.flush()
	b, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	b.limits = a.limits
	if after := b.trustOf(&proposal{e: b.graph["walk"], want: 1, expects: xs}); after != before || before > 0.5 {
		t.Fatalf("trust was %v before the restart and %v after", before, after)
	}
}

func TestObserveOnlySettlesBetsInShadowWithoutActingOnThem(t *testing.T) {
	run := func(policy string) *agent {
		a := betAgent(t)
		a.limits.BetPolicy, a.limits.Surprise = policy, 2
		a.graph = map[string]*edge{"fast": {name: "fast", fallback: "safe"}, "safe": {name: "safe"}}
		play(t, a, "fast", expects(t, `{"guards":["ok=1"],"within":1}`),
			`{"subject":"A","ok":0}`, `{"subject":"A","ok":0}`, `{"subject":"A","ok":0}`, `{"subject":"A","ok":0}`, `{"subject":"A","ok":0}`, `{"subject":"A","ok":0}`)
		return a
	}
	enforced, shadow := run(betsEnforce), run(betsObserveOnly)
	if !enforced.reflex("fast").withdrawn {
		t.Fatalf("under enforce the missed bets should withdraw fast")
	}
	r, s := shadow.reflex("fast"), shadow.reflex("fast").score
	if s.Missed != 5 || shadow.misses.of("fast") <= shadow.limits.Surprise {
		t.Fatalf("observe-only should still settle the bets in shadow, got %+v surprise %g", s, shadow.misses.of("fast"))
	}
	if trust := shadow.trustOf(&proposal{e: shadow.graph["fast"], want: 1}); trust != 1 {
		t.Fatalf("observe-only trust is %g, want 1", trust)
	}
	if r.withdrawn || r.strikes != 0 || r.rearmStep != 0 || r.held != "" {
		t.Fatalf("observe-only withdrew fast: %+v", r)
	}
	if shadow.mindSignal != 0 || shadow.slot("world").signal != 0 {
		t.Fatalf("observe-only raised the signal to the mind: %g %g", shadow.mindSignal, shadow.slot("world").signal)
	}
	var surprised []map[string]any
	for _, line := range bytes.Split(shadow.pending, []byte("\n")) {
		var ev struct {
			Name    string         `json:"name"`
			Payload map[string]any `json:"payload"`
		}
		if json.Unmarshal(line, &ev) != nil {
			continue
		}
		switch ev.Name {
		case "embody.surprised":
			surprised = append(surprised, ev.Payload)
		case "embody.withdrawn", "embody.held", "embody.woke", "embody.alert":
			t.Fatalf("observe-only logged %s: %v", ev.Name, ev.Payload)
		}
	}
	if len(surprised) != 1 || surprised[0]["shadow"] != true {
		t.Fatalf("observe-only should log the surprise as shadow once, got %v", surprised)
	}
}

func TestBetPolicyIsCheckedInLimitsAndOnTheCommandLine(t *testing.T) {
	dir := folder(t, map[string]string{"limits.json": `{"bet_policy":"observe-only"}`})
	if l, err := readLimits(dir); err != nil || l.BetPolicy != betsObserveOnly {
		t.Fatalf("readLimits: %+v %v", l.BetPolicy, err)
	}
	if l, err := readLimits(t.TempDir()); err != nil || l.BetPolicy != betsEnforce {
		t.Fatalf("the default policy is %q %v, want enforce", l.BetPolicy, err)
	}
	if _, err := readLimits(folder(t, map[string]string{"limits.json": `{"bet_policy":"ignore"}`})); err == nil {
		t.Fatal("an unknown bet_policy in limits.json should be refused")
	}
	for _, args := range [][]string{{dir, "--bet-policy=ignore"}, {"--bet-policy", "", dir}, {dir, "--bet-policy"}} {
		if err := runVerb(args); err == nil || !strings.Contains(err.Error(), "bet-policy") {
			t.Fatalf("embody run %v should refuse the bet policy", args)
		}
	}
}

func TestABetBySettlesOnTheStateItsFieldsArriveOn(t *testing.T) {
	for _, c := range []struct {
		arrives                 string
		kept, missed, settledAt int
	}{
		{`{"rc":{"j":1}}`, 1, 0, 3},
		{`{"rc":{"j":0}}`, 0, 1, 3},
	} {
		a := betAgent(t)
		x := expects(t, `{"guards":["rc.j!=0"],"by":7}`)[0]
		a.step++
		a.owe("fast", x, state(t, `{}`), nil, nil)
		a.step++
		a.check(state(t, `{"rc":{}}`), nil)
		if s := a.score("fast"); s.Kept+s.Missed != 0 {
			t.Fatalf("settled before its field arrived: %+v", s)
		}
		a.step++
		a.check(state(t, c.arrives), nil)
		s := a.score("fast")
		if s.Kept != c.kept || s.Missed != c.missed || a.step != c.settledAt || len(a.owed) != 0 {
			t.Fatalf("%s: want kept %d missed %d on step %d, got %+v on %d, %d owed", c.arrives, c.kept, c.missed, c.settledAt, s, a.step, len(a.owed))
		}
	}
}

func TestABetByWithNoEvidenceIsJudgedAtItsDeadline(t *testing.T) {
	a := betAgent(t)
	play(t, a, "fast", expects(t, `{"guards":["rc.j!=0"],"by":2}`), `{}`)
	play(t, a, "other", nil, `{}`, `{}`)
	if s := a.score("fast"); s.Missed != 1 || len(a.owed) != 0 {
		t.Fatalf("a by bet whose field never came should miss at its deadline, got %+v", s)
	}
}

func TestABetByThatAlreadyHoldsEarnsNothing(t *testing.T) {
	a := betAgent(t)
	play(t, a, "fast", expects(t, `{"guards":["rc.j!=0"],"by":3}`), `{"rc":{"j":1}}`, `{"rc":{"j":1}}`)
	if s := a.score("fast"); s.Kept != 0 || s.Unbet != 1 {
		t.Fatalf("a by bet true when made proves nothing, got %+v", s)
	}
}

func TestExpectTakesOneOfWithinAtAndBy(t *testing.T) {
	for _, raw := range []string{`{"guards":["x"],"by":2,"at":2}`, `{"guards":["x"],"by":2,"within":2}`, `{"hold":["x"],"by":2}`} {
		if _, err := parseExpect([]byte(raw)); err == nil {
			t.Fatalf("%s should be refused", raw)
		}
	}
}

func TestAReflexOwesDifferentClaimsOnOneSubjectAtOnce(t *testing.T) {
	a := betAgent(t)
	a.step++
	for _, raw := range []string{`{"guards":["rc.a!=0"],"by":5}`, `{"guards":["rc.b!=0"],"by":5}`, `{"guards":["rc.a!=0"],"by":5}`} {
		a.owe("fast", expects(t, raw)[0], state(t, `{}`), nil, nil)
	}
	if len(a.owed) != 2 {
		t.Fatalf("want one owed bet per claim, got %d", len(a.owed))
	}
	a.step++
	a.check(state(t, `{"rc":{"a":0,"b":1}}`), nil)
	if s := a.score("fast"); s.Kept != 1 || s.Missed != 1 {
		t.Fatalf("each claim should settle on its own, got %+v", s)
	}
}

func TestARearmedReflexProbesOnceBeforeComingBack(t *testing.T) {
	for _, c := range []struct {
		receipt   string
		withdrawn bool
		strikes   int
	}{
		{`{"rc":{"j":1}}`, false, 0},
		{`{"rc":{"j":0}}`, true, 2},
	} {
		a := betAgent(t)
		a.limits.Surprise, a.limits.RearmAfter = 100, span{steps: 1}
		a.graph = map[string]*edge{"fast": {name: "fast", fallback: "safe"}, "safe": {name: "safe"}}
		a.withdraw("fast", causeSurprised, "test", nil, 0, "")
		a.step++
		a.rearmCheck()
		r := a.reflex("fast")
		if r.withdrawn || !r.probing || a.off("fast") {
			t.Fatalf("re-armed fast should be back on trial: %+v", r)
		}
		a.owe("fast", expects(t, `{"guards":["rc.j!=0"],"by":5}`)[0], state(t, `{}`), nil, nil)
		if !a.off("fast") || a.standIn("fast") == nil {
			t.Fatalf("with its probe open fast should be off the menu, its fallback standing in")
		}
		a.step++
		a.check(state(t, c.receipt), nil)
		if r.withdrawn != c.withdrawn || r.probing || r.strikes != c.strikes || a.off("fast") != c.withdrawn {
			t.Fatalf("%s: want withdrawn %v strikes %d, got %+v", c.receipt, c.withdrawn, c.strikes, r)
		}
	}
}

func TestABetFromAnEarlierTrialDoesNotEndThisOne(t *testing.T) {
	a := betAgent(t)
	a.limits.Surprise, a.limits.RearmAfter = 100, span{steps: 1}
	a.graph = map[string]*edge{"fast": {name: "fast", fallback: "safe"}, "safe": {name: "safe"}}
	a.step++
	a.owe("fast", expects(t, `{"guards":["rc.old!=0"],"by":5}`)[0], state(t, `{}`), nil, nil)
	a.withdraw("fast", causeSurprised, "test", nil, 0, "")
	a.step++
	a.rearmCheck()
	a.check(state(t, `{"rc":{"old":1}}`), nil)
	if r := a.reflex("fast"); !r.probing {
		t.Fatalf("a bet staked before the trial should not end it: %+v", r)
	}
}

func TestALostBetCarriesItsCaseToTheMind(t *testing.T) {
	a := betAgent(t)
	a.step = 10
	staked := `{"loot_open":1,"odo_x":-1745,"seq":100,"hud_ok":1}`
	x := expects(t, `{"guards":["loot_open=0"],"within":14}`)[0]
	a.owe("close_info", x, state(t, staked), []byte(staked), []json.RawMessage{json.RawMessage(`{"mx":648,"my":8,"lmb":1}`)})
	b := a.owed[owedKey{"close_info", "", false, x.String()}]
	r := a.reflex("close_info")
	for range 3 {
		r.remember(true)
	}
	r.remember(false)
	a.step = 24
	got := a.caseOf(b, "loot_open=0", []byte(`{"loot_open":1,"odo_x":648,"seq":440,"hud_ok":1}`))
	for _, want := range []string{
		"close_info bet: loot_open=0 within 14",
		"Staked on step 10 at ", "14 states later",
		`What it sent with this bet: [{"mx":648,"my":8,"lmb":1}]`,
		"loot_open: 1 → 1",
		"odo_x: -1745 → 648",
		"seq: 100 → 440",
		"KKKM",
	} {
		if !strings.Contains(got, want) {
			t.Fatalf("case file lacks %q:\n%s", want, got)
		}
	}
	if strings.Contains(got, "hud_ok") {
		t.Fatalf("a field that did not change is not news:\n%s", got)
	}
}

func TestTheCaseReachesTheWakePromptButNotTheLoggedWhy(t *testing.T) {
	a := betAgent(t)
	n := notice{"close_info", causeSurprised, "the reflex close_info was taken off the menu", []byte(`{"x":1}`), "## The bet that lost\n\nclose_info bet: loot_open=0"}
	got := a.buildPrompt(&session{notice: n, try: t.TempDir()})
	if !strings.Contains(got, "taken off the menu\n\n## The bet that lost") || !strings.Contains(got, "The state at that moment") {
		t.Fatalf("prompt lacks the case:\n%s", got)
	}
	a.alert(n)
	if bytes.Contains(a.pending, []byte("The bet that lost")) {
		t.Fatalf("the case went into the log: %s", a.pending)
	}
}
