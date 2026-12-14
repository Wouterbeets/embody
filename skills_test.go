package main

import (
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestAttemptRearmControlsUntilDeadline(t *testing.T) {
	for _, keep := range []bool{false, true} {
		t.Run(fmt.Sprint(keep), func(t *testing.T) {
			a := betAgent(t)
			defer a.pool.Close()
			installCmd(t, a.home, "rise", `#!/usr/bin/env python3
# resident: jsonl
# when: always
# fallback: rest
import sys, json
for i,line in enumerate(sys.stdin):
    p={"acts":[{"drive":i+1}]}
    if i==0: p["expect"]={"id":"a1","skill":"rise","guards":"z>@0+0.02","within":2000}
    print(json.dumps(p),flush=True)
`)
			installCmd(t, a.home, "rest", `#!/bin/sh
# when: never
read state
echo '{"acts":[{"drive":0}]}'
`)
			var err error
			a.graph, err = loadGraph(a.home)
			if err != nil {
				t.Fatal(err)
			}
			a.slots = slotOrder(a.graph)
			a.limits.Surprise, a.limits.RearmAfter, a.limits.RequireBets = 100, span{steps: 1}, true
			a.withdraw("rise", causeSurprised, "test", nil, 0, "")
			const ticks, hz = 2000, 500
			var attempt *bet
			start := time.Now()
			for i := range ticks {
				r, ok := a.stepLine([]byte(`{"z":0,"dt":0.002}`))
				var act struct {
					Drive int `json:"drive"`
				}
				if !ok || r.pick != "rise" || len(r.acts) != 1 || json.Unmarshal(r.acts[0], &act) != nil || act.Drive != i+1 {
					t.Fatalf("tick %d: %v", i, r)
				}
				if i == 0 {
					attempt = a.reflex("rise").trialAttempt
				}
				if attempt == nil || a.reflex("rise").trialAttempt != attempt || len(a.owed) != 1 {
					t.Fatalf("tick %d: expected one uninterrupted trial", i)
				}
			}
			if elapsed := time.Since(start); elapsed > ticks*time.Second/hz {
				t.Fatalf("%d ticks took %s, below %d Hz", ticks, elapsed, hz)
			}
			if r := a.reflex("rise"); r.score.Chosen != ticks || r.score.Unbet != 0 || r.unbet != 0 || r.trialAttempt == nil {
				t.Fatalf("uncovered retry: %+v", r)
			}
			raw := `{"z":0}`
			if keep {
				raw = `{"z":0.1}`
			}
			result, _ := a.stepLine([]byte(raw))
			r := a.reflex("rise")
			if r.probing || r.trialAttempt != nil || r.lastBet == nil || r.lastBet.ID != "a1" || r.lastBet.Kept != keep {
				t.Fatalf("bad settlement: %+v", r)
			}
			if keep && (result.pick != "rise" || r.strikes != 0 || r.score.Kept != 1) || !keep && (result.pick != "rest" || r.strikes != 2 || r.score.Missed != 1) {
				t.Fatalf("wrong fallback: %s %+v", result.pick, r)
			}
		})
	}
}

func TestNamedForecastOwnsOneDeadlineAndSettlesOnce(t *testing.T) {
	a := betAgent(t)
	a.limits.RequireBets = true
	e := &edge{name: "move", rev: "v1"}
	a.graph = map[string]*edge{"move": e}
	x := expects(t, `{"id":"move:1","skill":"reach","guards":"x>0","at":1500}`)[0]
	for step := 1; step <= 1505; step++ {
		a.step = step
		st := map[string]any{"x": float64(0)}
		if step == 1501 {
			st["x"] = float64(1)
		}
		a.check(st, nil)
		p := &proposal{e: e, want: 1, expects: []*expectation{x}}
		if step == 3 {
			p.expects = nil
		}
		plan := slotPlan{slot: "world", props: []*proposal{p}}
		a.rank(&plan, st, nil)
		a.accept(&plan, st, nil)
		if step <= 1500 && (len(a.owed) != 1 || len(a.due) > 0 || a.reflex("move").lastBet != nil || p.trust != 0.5) {
			t.Fatalf("step %d: due=%d open=%d trust=%f", step, len(a.due), len(a.owed), p.trust)
		}
		if step == 4 && !strings.Contains(a.inspectBets("move", true).Message, `"id": "move:1"`) {
			t.Fatal("no ID in live report")
		}
	}
	r := a.reflex("move")
	if r.score.Kept != 1 || r.score.Missed != 0 || len(a.owed) != 0 || r.lastBet.Made != 1 || r.lastBet.Step != 1501 {
		t.Fatalf("duplicate or stale bet: %+v", r)
	}
	if got := string(a.inputJSONL(e, []byte(`{}`))); !strings.Contains(got, `"id":"move:1"`) {
		t.Fatal(got)
	}
}

func TestNamedAttemptVoidAndRevisionHistory(t *testing.T) {
	a := betAgent(t)
	a.graph = map[string]*edge{"move": {name: "move", rev: "a"}}
	x := expects(t, `{"id":"1","skill":"reach","guards":"x>0","within":2}`)[0]
	a.step = 1
	for _, sub := range []string{"A", "B"} {
		a.owe("move", x, map[string]any{"subject": sub, "x": 0.0}, nil, nil)
	}
	a.step = 2
	a.checkOwnership(&frame{m: map[string]any{"subject": "A"}})
	if r := a.reflex("move"); r.score.Void != 1 || !r.lastBet.Void || r.lastBet.Subject != "A" {
		t.Fatal(r)
	}
	a.check(map[string]any{"subject": "B", "x": 1.0}, nil)
	if got := a.reflex("move").feedback(nil, []byte(`{"subject":"A"}`)); got == nil || !got.Void || got.Subject != "A" || a.openAttempts != 0 {
		t.Fatalf("feedback leaked between subjects: %+v", got)
	}
	a.keepScores()
	a.flush()
	a.swap([]string{"move"}, map[string]*edge{"move": {name: "move", rev: "b"}})
	a.owe("move", x, map[string]any{"x": 0.0}, nil, nil)
	a.step += 2
	a.check(map[string]any{"x": 0.0}, nil)
	a.keepScores()
	a.flush()
	if got := events(t, a.dir, "embody.skill"); len(got) != 0 {
		t.Fatalf("separate checkpoints: %v", got)
	}
	if _, err := self(a.home, []byte(`{"name":"embody.skill","payload":{"skill_score":{"reflex":"move","skill":"reach","rev":"b","kept":100}}}`), "hear"); err != nil {
		t.Fatal(err)
	}
	b, err := open(a.dir)
	if err != nil {
		t.Fatal(err)
	}
	if got := b.inspectSkills("move", false); !strings.Contains(got.Message, "-100.0 pp") {
		t.Fatal(got.Message)
	}
	if err := b.readSkills(); err != nil {
		t.Fatal(err)
	}
	got := b.inspectSkills("move", true)
	var history []skillScore
	if json.Unmarshal([]byte(got.Message), &history) != nil || len(history) != 2 || history[0].Void != 1 || history[0].Kept != 1 || history[1].Missed != 1 || history[1].Rev != "b" {
		t.Fatal(got.Message)
	}
}

func TestAttemptValidation(t *testing.T) {
	for _, raw := range []string{`{"id":"","guards":"x","within":3}`, `{"skill":"one","guards":"x"}`, `{"id":"a","guards":"x"}`, `{"id":"a","at":3}`, `{"id":"a","guards":"x","at":0}`, `{"id":"a","guards":"x","within":"2h"}`, `{"id":"a","guards":"x","subject":"B","within":1}`, `{"id":"a","hold":"ok","at":3}`} {
		if _, err := parseExpect([]byte(raw)); err == nil {
			t.Errorf("accepted %s", raw)
		}
	}
}

func TestSkillsScaffoldDestination(t *testing.T) {
	t.Chdir(t.TempDir())
	t.Setenv("EMBODY_BODY", "")
	check := func(dir string, args ...string) {
		t.Helper()
		if err := scaffold(append([]string{"demo", "--skills"}, args...)); err != nil {
			t.Fatal(err)
		}
		for _, suffix := range []string{"plan", "motor", "rest"} {
			if _, err := os.Stat(filepath.Join(dir, "demo_"+suffix+".py")); err != nil {
				t.Fatal(err)
			}
		}
	}
	check(".")
	if err := os.MkdirAll("body/commands", 0755); err != nil {
		t.Fatal(err)
	}
	check("body/commands")
	t.Setenv("EMBODY_BODY", "live")
	check("live/commands")
	check("custom", "--dir", "custom")
	check("other", "--output", "other")
}

func TestSkillsScaffoldAndExperiment(t *testing.T) {
	binDir := t.TempDir()
	bin := filepath.Join(binDir, "embody")
	if out, err := exec.Command(goBin, "build", "-o", bin, ".").CombinedOutput(); err != nil {
		t.Fatalf("build: %v %s", err, out)
	}
	t.Setenv("PATH", binDir+":"+os.Getenv("PATH"))
	dir := folder(t, map[string]string{"limits.json": `{"require_bets":true,"stall":1,"wait_on_empty":false}`, "mind": `#!/bin/sh
set -eu
cat >/dev/null
cd "$EMBODY_BODY/commands"
if test -e demo_plan.py; then
  embody skills --json > ../../history.json
  exit 0
fi
embody scaffold demo --skills
python3 -m py_compile demo_plan.py
embody apply
embody experiment demo_plan.py --skill advance --attempts 2 --for 100
`, "world": `#!/usr/bin/env python3
import json, sys, time, os
x=0
for i in range(500):
    print(json.dumps({"x":x}),flush=True)
    for act in json.loads(sys.stdin.readline())["acts"]: x+=act["dx"]
    if os.path.exists("history.json"): break
    time.sleep(0.01)
`})
	runAgent(t, dir)
	wakes := events(t, dir, "embody.woke")
	exps := events(t, dir, "embody.experiment")
	if len(wakes) != 2 || !strings.Contains(fmt.Sprint(wakes[1]["why"]), "experiment complete") || len(exps) != 1 || exps[0]["result"].(map[string]any)["kept"] != 2.0 {
		t.Fatalf("wakes=%v experiments=%v refusals=%v", wakes, exps, events(t, dir, "embody.refused"))
	}
	raw, err := os.ReadFile(filepath.Join(dir, "history.json"))
	if err != nil || !strings.Contains(string(raw), `"skill": "settle"`) {
		t.Fatalf("history: %s %v", raw, err)
	}
}

func TestBoundedSleep(t *testing.T) {
	for _, tc := range []struct {
		until     string
		interrupt bool
		steps     int
	}{{"", false, 3}, {"x>@0+1 ready", false, 2}, {"ready", true, 1}} {
		a := betAgent(t)
		a.mind = &session{}
		a.lastPostState = []byte(`{"x":5}`)
		a.step = 10
		if got := a.startExperiment(ctlRequest{Op: opSleep, For: 3, Until: tc.until}); !got.OK {
			t.Fatal(got)
		}
		for i := 1; i <= tc.steps; i++ {
			if a.experiment == nil {
				t.Fatalf("early wake: %+v", tc)
			}
			a.step++
			if tc.interrupt {
				a.callFrom(notice{cause: causeNudge}, false)
			} else {
				a.checkExperiment(&frame{m: map[string]any{"x": float64(5 + i), "ready": true}}, nil)
			}
		}
		if a.experiment != nil || a.probe != nil || !a.mind.slept {
			t.Fatalf("wait failed: %+v", tc)
		}
	}
}

func TestExperimentDeadlineAndInterrupts(t *testing.T) {
	a := betAgent(t)
	a.experiment = &experiment{name: "drive", until: 10, target: 3}
	a.callFrom(notice{source: "drive", cause: causeAsked}, false)
	a.callFrom(notice{source: "_timer", cause: causeClock}, false)
	if a.experiment == nil {
		t.Fatal("progress chatter interrupted experiment")
	}
	a.step = 10
	a.checkExperiment(nil, nil)
	a.flush()
	if a.experiment != nil || len(events(t, a.dir, "embody.experiment")) != 1 {
		t.Fatal("timeout lost")
	}
	for _, c := range []cause{causeFailed, causeNudge, causeSurprised, causeEmpty} {
		a.experiment = &experiment{name: "drive", until: 20}
		a.callFrom(notice{source: "drive", cause: c}, true)
		if a.experiment != nil {
			t.Fatalf("swallowed %s", c)
		}
	}
}
