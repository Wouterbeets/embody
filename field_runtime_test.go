package main

import (
	"encoding/json"
	"fmt"
	"math"
	"reflect"
	"slices"
	"strings"
	"testing"
)

func fieldAgent(t *testing.T, lim string, scripts map[string]string) *agent {
	t.Helper()
	dir := folder(t, map[string]string{"limits.json": lim, "off-mind": "1"})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	for name, script := range scripts {
		if _, err = self(a.home, []byte("#!/bin/sh\n"+script+"\n"), "make", "command", name, name); err != nil {
			t.Fatal(err)
		}
	}
	a, err = open(dir)
	if err != nil {
		t.Fatal(err)
	}
	return a
}

func worldTick(t *testing.T, a *agent, raw string) slotRun {
	t.Helper()
	return a.advance(state(t, raw), []byte(raw))
}

func TestShardAccountingMatchesWire(t *testing.T) {
	a := fieldAgent(t, `{"per_day":1}`, map[string]string{
		"left": `# owns: world.left
echo '{"acts":[{"u":1}]}'`,
		"right": `# owns: world.right
# expect: ok
echo '{"acts":[{"u":2,"extra":3}]}'`,
		"tail": `# owns: world.tail
echo '{"acts":[{"z":9007199254740993}]}'`})
	r := worldTick(t, a, `{"ok":false}`)
	if r.pick != "left,tail" || len(r.acts) != 1 || string(r.acts[0]) != `{"u":1,"z":9007199254740993}` {
		t.Fatalf("bad frame %+v", r)
	}
	if len(a.sent) != 1 || strings.Count(string(a.pending), "embody.sent") != 1 || len(a.owed) != 0 {
		t.Fatal(string(a.pending))
	}
	r = worldTick(t, a, `{"ok":true}`)
	if r.pick != "" || len(r.acts) != 0 || a.score("right").Chosen != 0 || a.score("right").Kept != 0 || a.score("tail").Chosen != 1 {
		t.Fatal("blocked contributions received credit")
	}
}

func TestShardPreservesWorldSequence(t *testing.T) {
	a := fieldAgent(t, `{}`, map[string]string{
		"ordinary": `# when: always
echo '{"acts":[{"a":"first"},{"a":"next"}]}'`,
		"tail": `# owns: world.tail
echo '{"acts":[{"z":1}]}'`})
	r := worldTick(t, a, `{}`)
	if got := strings.TrimSpace(string(answer(nil, r.acts))); got != `{"acts":[{"a":"first"},{"a":"next"},{"z":1}]}` {
		t.Fatal(got)
	}
}

func TestFieldShadowDoesNotLearnFromBetOutcomes(t *testing.T) {
	run := func(key string) []string {
		a := fieldAgent(t, `{"bet_policy":"observe-only","field":{"enabled":true,"max_in":0,"max_out":0,"outputs":{"u":2}},"hold_margin":0}`, map[string]string{
			"a": "# when: always\n# want: 0.5\n# expect: " + key + "\necho '{\"acts\":[{\"id\":12,\"u\":1}]}'",
			"b": `# when: always
echo '{"acts":[{"id":13,"u":1}],"want":0.49}'`})
		var trace []string
		for _, s := range []string{`{"x":false,"y":false}`, `{"x":true,"y":false}`, `{"x":true,"y":false}`} {
			r := worldTick(t, a, s)
			trace = append(trace, r.pick+string(answer(nil, r.acts)))
		}
		c := a.tissue.cells["a"]
		if c.bWant != 0 || c.acute != 0 || len(c.outMem) != 0 {
			t.Fatal("shadow feedback or zero output limit violated")
		}
		return trace
	}
	if !slices.Equal(run("x"), run("y")) {
		t.Fatal("bet affected shadow choice")
	}
}

func TestPipeWithdrawsBeforeSelector(t *testing.T) {
	a := fieldAgent(t, `{"surprise":1,"rearm_after":100}`, map[string]string{
		"feel": `# sense: always
echo '{"ok":false}'`,
		"go":    `echo '{"acts":[{"a":"go"}],"expect":"ok"}'`,
		"stop":  `echo '{"acts":[{"a":"stop"}]}'`,
		"brain": "# tree:\npipe {\nfeel\nfallback {\ngo\nstop\n}\n}"})
	for _, want := range []string{"go", "stop", "stop"} {
		if r := worldTick(t, a, `{}`); r.pick != want {
			t.Fatalf("got %q, want %q", r.pick, want)
		}
	}
	if a.score("go").Missed != 1 {
		t.Fatal(*a.score("go"))
	}
}

func TestPipeShardHasOneOwnerAndConsistentInput(t *testing.T) {
	a := fieldAgent(t, `{}`, map[string]string{
		"feel": `# sense: always
echo '{"ok":true}'`,
		"go": `# when: always
echo '{"acts":[{"go":1}]}'`,
		"other": `# owns: world.b
# when: ok
jq -c '{acts:[{ok:.ok}]}'`,
		"brain": "# owns: world.a\n# tree:\npipe {\nfeel\ngo\n}"})
	r := worldTick(t, a, `{}`)
	if a.slotOf("go") != "world.a" || r.pick != "go,other" || string(r.acts[0]) != `{"go":1,"ok":true}` || a.score("go").Chosen != 1 {
		t.Fatalf("got %q %s", r.pick, r.acts)
	}
}

func TestParkedForecastExpiresOrResumes(t *testing.T) {
	a := betAgent(t)
	a.limits.ForecastWait = 3
	x := expects(t, `{"guards":"ok","at":1}`)[0]
	for step := 1; step <= 20; step++ {
		a.step = step
		st := map[string]any{"subject": string(rune('A' + step))}
		a.check(st, nil, beforePipes)
		a.owe("predict", x, st, nil, nil)
	}
	if len(a.parked) != 3 || len(a.due[21]) != 1 || a.score("predict").Void != 16 {
		t.Fatal(*a.score("predict"))
	}
	a.step++
	a.check(map[string]any{"subject": "R", "ok": true}, nil, beforePipes)
	if a.score("predict").Kept != 1 || a.reflex("predict").forecasts != 3 {
		t.Fatal(*a.score("predict"))
	}
	a.swap([]string{"predict"}, nil)
	if len(a.parked) != 0 {
		t.Fatal("old forecasts survived revision")
	}
}

func TestSimultaneousBetsUseSamePrior(t *testing.T) {
	a := betAgent(t)
	a.graph = map[string]*edge{"foo": {name: "foo", fallback: "backup"}, "backup": {name: "backup"}}
	a.limits.Surprise = 3.4
	xs := []*expectation{newExpectation([]string{"won"}, false, "1"), newExpectation([]string{"ok"}, true, "1")}
	for range 64 {
		a.reflexes = map[string]*reflexState{}
		a.misses = newSurprise()
		for _, x := range xs {
			a.owe("foo", x, map[string]any{"ok": true}, nil, nil)
		}
		a.step++
		a.check(map[string]any{"won": false, "ok": true}, []byte(`{"won":false,"ok":true}`), beforePipes)
		if a.reflex("foo").withdrawn || math.Abs(a.misses.of("foo")-math.Log2(10)) > 1e-10 {
			t.Fatal("settlement changed prior")
		}
	}
}

func TestFieldTrustAndPersistence(t *testing.T) {
	a := fieldAgent(t, `{"field":{"enabled":true,"persist":true},"require_bets":true}`, map[string]string{
		"go": `# when: always
# expect: x
echo '{"acts":[{"u":1}]}'`})
	a.score("go").Kept = 98
	worldTick(t, a, `{"x":false}`)
	c := a.tissue.cells["go"]
	if c.prevTrust != 0.99 {
		t.Fatalf("field trust %f", c.prevTrust)
	}
	c.bWant = 0.25
	if err := a.saveField(); err != nil {
		t.Fatal(err)
	}
	a.tissue = newTissue(a.limits.Field, a.graph)
	if err := a.loadField(); err != nil || a.tissue.cells["go"].bWant != 0.25 {
		t.Fatal("restore", err)
	}
	a.graph["go"].rev = "new"
	a.swap([]string{"go"}, a.graph)
	if err := a.loadField(); err != nil || a.tissue.cells["go"].bWant != 0 {
		t.Fatal("new revision inherited learning", err)
	}
}

func TestFieldCreditsOnlyOriginalFeatures(t *testing.T) {
	cfg := defaultFieldConfig()
	cfg.Enabled = true
	cfg.Outputs = map[string]float64{"u.0": 1, "u.1": 1}
	a := betAgent(t)
	a.graph = map[string]*edge{"go": {name: "go"}}
	a.tissue = newTissue(cfg, a.graph)
	c := a.tissue.cells["go"]
	a.tissue.beginTick(a.historyTrust, func(string) bool { return false })
	c.features[0] = 1
	a.tissue.modulateWant("go", 0.5)
	acts := a.tissue.modulateActs("go", []json.RawMessage{json.RawMessage(`{"id":9007199254740993,"u":[0,3],"other":2}`)})
	if string(acts[0]) != `{"id":9007199254740993,"other":2,"u":[0,1]}` {
		t.Fatal(string(acts[0]))
	}
	a.owe("go", expects(t, `{"guards":"ok","at":2}`)[0], nil, nil, nil)
	c.features[0] = -1
	c.changes = nil
	a.step = 2
	a.check(map[string]any{"ok": true}, nil, beforePipes)
	if c.wWant[0] <= 0 || c.outMem["u.1"].weights[0] == 0 {
		t.Fatal("lost original choice context")
	}
}

func TestFieldCutMatchesLocalExploration(t *testing.T) {
	cfg := defaultFieldConfig()
	cfg.Enabled = true
	cfg.Inputs = map[string]float64{"joints.pos.0": 1}
	cfg.Outputs = map[string]float64{"u": 1}
	g := map[string]*edge{"single": {name: "single"}}
	run := func(cut bool) []any {
		cfg.Cut = cut
		ti := newTissue(cfg, g)
		var trace []any
		for range 20 {
			ti.beginTick(func(string) float64 { return 1 }, func(string) bool { return false })
			s, _ := ti.modulateInput("single", state(t, `{"joints":{"pos":[0.5]},"id":42}`), nil, true)
			w := ti.modulateWant("single", 0.4)
			out := ti.modulateActs("single", []json.RawMessage{json.RawMessage(`{"u":0.4}`)})
			trace = append(trace, s, w, string(out[0]))
			ti.recordBet("single", false, 2)
			ti.endTick()
		}
		return trace
	}
	if !reflect.DeepEqual(run(true), run(false)) {
		t.Fatal("cut changed isolated policy")
	}
}

// Stress the synchronous path with mutation scheduled every tick.
func BenchmarkFieldTick(b *testing.B) {
	for _, n := range []int{8, 32, 64} {
		g := map[string]*edge{}
		for i := range n {
			s := fmt.Sprint(i)
			g[s] = &edge{name: s, owns: "world." + s, reflex: true}
		}
		for _, e := range []int{0, 6} {
			b.Run(fmt.Sprintf("cells=%d/trials=%d", n, e), func(b *testing.B) {
				t := newTissue(fieldConfig{Enabled: true, Sigma: 2, Inputs: map[string]float64{"q.0": 1, "q.1": 1, "q.2": 1, "q.3": 1, "q.4": 1, "q.5": 1, "q.6": 1, "q.7": 1}, Outputs: map[string]float64{"u": 2}, Fuzz: 0.03, MaxIn: 0.15, MaxOut: 0.25, MaxWant: 0.35, LearnRate: 0.08, EvoEvery: 1, EvoSteps: e}, g)
				s := map[string]any{"q": []any{1., 2., 3., 4., 5., 6., 7., 8.}}
				for range 64 {
					t.endTick()
				}
				b.ResetTimer()
				for range b.N {
					t.beginTick(func(string) float64 { return 0.9 }, func(string) bool { return false })
					for _, k := range t.order {
						t.modulateInput(k, s, nil, true)
						t.modulateWant(k, 0.5)
						t.modulateActs(k, []json.RawMessage{json.RawMessage(`{"u":1}`)})
						t.recordBet(k, true, 0)
					}
					t.endTick()
				}
			})
		}
	}
}

func TestFieldReplayMatchesLiveAfterRollover(t *testing.T) {
	cfg := defaultFieldConfig()
	cfg.Enabled, cfg.EvoSteps, cfg.EvoEvery = true, 1, 200
	cfg.Inputs = map[string]float64{"angle": 1}
	ti := newTissue(cfg, map[string]*edge{"a": {name: "a"}, "b": {name: "b"}})
	for step := range 100 {
		ti.beginTick(func(string) float64 { return 1 }, func(string) bool { return false })
		for _, name := range ti.order {
			ti.modulateInput(name, map[string]any{"angle": math.Sin(float64(step))}, nil, true)
			ti.recordBet(name, step%7 != 0, 2)
		}
		ti.endTick()
	}
	if len(ti.ring) != 64 || ti.stats.EvoTrials != 0 {
		t.Fatal("need a full window and unchanged senders")
	}
	for _, name := range ti.order {
		var loss float64
		for i := 1; i < len(ti.ring); i++ {
			next := ti.ring[i].cells[name]
			delta := next.prev[0] - next.target
			loss += delta * delta
		}
		want := -loss / float64(len(ti.ring)-1)
		if got := ti.harmonyScore(name, ti.cells[name].send); got != want {
			t.Fatalf("%s replay score %g, live %g", name, got, want)
		}
	}
}

func TestFieldRoboSchemas(t *testing.T) {
	cfg := defaultFieldConfig()
	cfg.Enabled, cfg.MaxIn = true, 0
	cfg.Inputs = map[string]float64{"roll": 1, "pitch": 1, "base.rpy.0": 1, "base.rpy.1": 1, "imu.roll_deg": 57.29578, "imu.pitch_deg": 57.29578}
	ti := newTissue(cfg, map[string]*edge{"stand": {name: "stand"}})
	want := (math.Tanh(0.5) + math.Tanh(-0.2)) / 2
	for _, raw := range []string{
		`{"t":11,"roll":0.5,"pitch":-0.2}`,
		`{"seq":18,"base":{"rpy":[0.5,-0.2,0.3]}}`,
		`{"seq":19,"imu":{"roll_deg":28.648,"pitch_deg":-11.459}}`,
	} {
		ti.modulateInput("stand", state(t, raw), nil, true)
		if got := ti.cells["stand"].lastSens; math.Abs(got-want) > 1e-5 {
			t.Fatalf("sensory value %g, want %g for %s", got, want, raw)
		}
	}
}
