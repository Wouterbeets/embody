package main

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"github.com/wouterbeets/embody/resident"
)

func TestForecastEvidenceAcrossTransports(t *testing.T) {
	item := resident.NearItem{Key: "pose.x", Want: 2, Steps: resident.CompilePath("pose.x")}
	for _, x := range []*expectation{
		expects(t, `{"near":{"pose.x":2},"at":3}`)[0],
		predictExpectation(&resident.Predict{Expect: map[string]float64{"pose.x": 2}, Horizon: 3})[0],
		shmExpectation(&resident.SHMBatchResp{NearCount: 1, Near1: item, Horizon: 3, HasPredict: true}),
	} {
		empty := &frame{m: map[string]any{}}
		if x.At != 3 || x.String() != "pose.x=2±0.25" || x.evidentFrame(empty) || !x.vacuousFrame(empty) {
			t.Fatal(x)
		}
		for _, v := range []float64{2.25, 2.26} {
			f := &frame{m: map[string]any{"pose": map[string]any{"x": v}}}
			if ok, _ := x.settleFrame(f, nil); ok != (v == 2.25) || !x.evidentFrame(f) || x.vacuousFrame(f) {
				t.Fatal(x, v)
			}
		}
	}
}

func TestReplayExplainsHeldWinner(t *testing.T) {
	a := betAgent(t)
	a.limits.HoldMargin = 0.1
	a.control = map[slotSubject]string{{"world", ""}: "steady"}
	props := []*proposal{{e: &edge{name: "new"}, want: 0.9}, {e: &edge{name: "steady"}, want: 0.85}}
	pick, _ := a.choose("world", props, nil, nil)
	got := explainChoice(pick, props, "steady", 0.1)
	for _, s := range []string{"winner steady", "runner-up new", "want × trust", "hold_margin=0.1", "retained"} {
		if !strings.Contains(got, s) {
			t.Fatal(got)
		}
	}
}

func TestReplayExplainsRequiredBetTrust(t *testing.T) {
	a := betAgent(t)
	a.limits.RequireBets = true
	bet := expects(t, `{"guards":["up"],"within":600}`)
	props := []*proposal{
		{e: &edge{name: "rise"}, want: 1, expects: bet},
		{e: &edge{name: "hold"}, want: 0.6, expects: bet},
	}
	a.reflex("hold").score.Kept = 23
	pick, _ := a.choose("world", props, nil, nil)
	got := explainChoice(pick, props, "", 0.1)
	if !strings.Contains(got, "want × trust: winner hold 0.6 × 0.96 = 0.576; runner-up rise 1 × 0.5 = 0.5") {
		t.Fatal(got)
	}
}

func once(script string) string {
	return "[ -e \"$EMBODY_DIR/woken\" ] && exit 0\ntouch \"$EMBODY_DIR/woken\"\n" + script
}

func install(name, script string, flags ...string) string {
	return "self make command " + name + " \"" + name + "\" " + strings.Join(flags, " ") + " <<'REFLEX'\n" + script + "REFLEX\n"
}

func acted(t *testing.T, dir string) [][]map[string]any {
	t.Helper()
	var got [][]map[string]any
	if err := json.Unmarshal([]byte(read(t, filepath.Join(dir, "got"))), &got); err != nil {
		t.Fatalf("the world did not record its acts: %v", err)
	}
	return got
}

func names(acts []map[string]any) string {
	var out []string
	for _, a := range acts {
		out = append(out, a["a"].(string))
	}
	return strings.Join(out, ",")
}

const robotWorld = `#!/usr/bin/env python3
import json, sys
x, fallen, got = 0, False, []
for t in range(40):
    speed = 3 if 6 <= t < 9 else (0 if fallen else 1)
    print(json.dumps({"t": t, "x": x, "speed": speed, "fallen": fallen}), flush=True)
    acts = json.loads(sys.stdin.readline())["acts"]
    got.append(acts)
    if t == 18:
        fallen = True
    for a in acts:
        if a["a"] == "step" and not fallen:
            x += 1
open("got", "w").write(json.dumps(got))
`

func TestTheRobotWalksFallsAndStandsIn(t *testing.T) {
	mind := "#!/bin/sh\ncat >/dev/null\n" + once(
		install("walk", `#!/bin/sh
# want: 0.8
# fallback: stand
jq -c 'if .speed < 2 then {acts: [{a: "step"}], expect: {guards: ["x>\(.x)"], within: 2}} else {want: 0} end'
`)+install("stand", `#!/bin/sh
# when: always
# want: 0.1
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"stand"}}'
`))
	dir := folder(t, map[string]string{"world": robotWorld, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	got := acted(t, dir)
	for step, want := range map[int]string{1: "step", 5: "step", 6: "stand", 8: "stand", 9: "step", 18: "step", 39: "stand"} {
		if names(got[step]) != want {
			t.Fatalf("at t=%d the world got %q, want %q: only the chosen proposal's acts cross (%v)", step, names(got[step]), want, got)
		}
	}
	withdrawn := events(t, dir, "embody.withdrawn")
	if len(withdrawn) != 1 || withdrawn[0]["reflex"] != "walk" || withdrawn[0]["impasse"] != "surprised" {
		t.Fatalf("walk should come off the menu when it falls: %v", withdrawn)
	}
	off := int(withdrawn[0]["step"].(float64))
	for step := off; step < len(got); step++ {
		if names(got[step]) != "stand" {
			t.Fatalf("stand should stand in from t=%d: %v", off, got[off:])
		}
	}
	var surprised bool
	for _, w := range events(t, dir, "embody.woke") {
		surprised = surprised || w["impasse"] == "surprised"
	}
	if !surprised {
		t.Fatalf("the fall should wake the mind: %v", events(t, dir, "embody.woke"))
	}
	rows := ledger(t, dir)
	walk, stand := rows["walk"], rows["stand"]
	if num(t, walk[1]) < 10 || num(t, walk[2]) < 2 || walk[8] != "0" {
		t.Fatalf("walk should have kept its bets until the fall and missed after: %v", rows)
	}
	if num(t, stand[6]) < 38 || num(t, stand[7]) < 3 {
		t.Fatalf("stand should be wanted on every state and chosen when walk is not: %v", rows)
	}
}

func TestAPerSourceReflexRemembersTheOtherSources(t *testing.T) {
	mind := "#!/bin/sh\ncat >/dev/null\n" + once(
		install("watch", `#!/usr/bin/env python3
# want: 0.9
# resident: jsonl
import json, sys
last_b, told = None, open("told.jsonl", "a")
for line in sys.stdin:
    s = json.loads(line)
    told.write(json.dumps({"t": s["t"], "embody": s.get("embody")}) + "\n")
    told.flush()
    if s["src"] == "b":
        last_b = s["v"]
        print(json.dumps({"want": 0}), flush=True)
    else:
        print(json.dumps({"acts": [{"a": "look", "saw": last_b}]}), flush=True)
`, "--resident", "jsonl")+install("calm", `#!/bin/sh
# when: always
# want: 0.1
cat >/dev/null
`))
	world := `#!/usr/bin/env python3
import json, sys
got = []
for t in range(14):
    print(json.dumps({"t": t, "src": "ab"[t % 2], "v": t * 10}), flush=True)
    got.append(json.loads(sys.stdin.readline())["acts"])
open("got", "w").write(json.dumps(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	got := acted(t, dir)
	for step := 2; step < len(got); step++ {
		if step%2 == 1 {
			if len(got[step]) != 0 {
				t.Fatalf("on a b state calm should run and act on nothing: %v", got)
			}
			continue
		}
		if len(got[step]) != 1 || got[step][0]["saw"] != float64((step-1)*10) {
			t.Fatalf("at t=%d watch should act on the b state before it, v=%d: %v", step, (step-1)*10, got)
		}
	}
	var told []struct {
		T      int `json:"t"`
		Embody *struct {
			Step   int    `json:"step"`
			Chosen string `json:"chosen"`
			Mine   bool   `json:"mine"`
		} `json:"embody"`
	}
	for _, line := range strings.Split(read(t, filepath.Join(dir, "playground", "told.jsonl")), "\n") {
		var row = struct {
			T      int `json:"t"`
			Embody *struct {
				Step   int    `json:"step"`
				Chosen string `json:"chosen"`
				Mine   bool   `json:"mine"`
			} `json:"embody"`
		}{}
		if json.Unmarshal([]byte(line), &row) == nil {
			told = append(told, row)
		}
	}
	if len(told) < 10 || told[0].Embody != nil {
		t.Fatalf("watch should read every state, and be told nothing before its first: %v", told)
	}
	for _, row := range told[1:] {
		after := map[bool]string{true: "watch", false: "calm"}[(row.T-1)%2 == 0]
		if row.Embody == nil || row.Embody.Chosen != after || row.Embody.Mine != (after == "watch") {
			t.Fatalf("at t=%d watch should be told %s was chosen on the state before: %+v", row.T, after, row.Embody)
		}
	}
}

const shmProbe = `static const char *const embody_in[] = {"embody.mine"};
static const char *const embody_out[] = {"want", "u"};
static void embody_step(const double *in, double *out) {
	out[0] = 0.5;
	out[1] = in[0];
}
#include "embody_resident.h"
`

func TestEveryKindOfReflexIsToldWhetherItWasChosen(t *testing.T) {
	probes := map[string]string{
		"one-shot": install("probe", `#!/bin/sh
# when: always
jq -c '{want: 0.5, acts: [{u: (if .embody == null then null elif .embody.mine then 1 else 0 end)}]}'
`),
		"jsonl": install("probe", `#!/usr/bin/env python3
# when: always
# resident: jsonl
import json, sys
for line in sys.stdin:
    e = json.loads(line).get("embody")
    print(json.dumps({"want": 0.5, "acts": [{"u": None if e is None else int(e["mine"])}]}), flush=True)
`, "--resident", "jsonl"),
	}
	files := map[string]string{}
	if _, err := exec.LookPath("cc"); err == nil {
		src := t.TempDir()
		os.WriteFile(filepath.Join(src, resident.HeaderName), []byte(resident.Header), 0o644)
		os.WriteFile(filepath.Join(src, "probe.c"), []byte(shmProbe), 0o644)
		gathered, err := resident.Gather(filepath.Join(src, "probe.c"))
		if err != nil {
			t.Fatal(err)
		}
		script, err := resident.SourceScript("probe", gathered, resident.DefaultBuild("probe.c"))
		if err != nil {
			t.Fatal(err)
		}
		first, rest, _ := strings.Cut(script, "\n")
		files["probe.run"] = first + "\n# when: always\n# resident: shm\n" + rest
		probes["shm"] = "self make command probe probe --resident shm < \"$EMBODY_DIR/probe.run\"\n"
	} else {
		t.Log("no C compiler: the shm reflex is not tried")
	}
	world := `#!/usr/bin/env python3
import json, sys
got = []
for t in range(14):
    print(json.dumps({"t": t, "busy": t % 3 == 0}), flush=True)
    got.append(json.loads(sys.stdin.readline())["acts"])
open("got", "w").write(json.dumps(got))
`
	for kind, probe := range probes {
		t.Run(kind, func(t *testing.T) {
			mind := "#!/bin/sh\ncat >/dev/null\n" + once(probe+install("other", `#!/bin/sh
# when: busy
# want: 0.9
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"other"}}'
`))
			fs := map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`}
			for k, v := range files {
				fs[k] = v
			}
			dir := folder(t, fs)
			runAgent(t, dir)
			got := acted(t, dir)
			for step := 4; step < len(got); step++ {
				want := map[int]any{0: "other", 1: 0.0, 2: 1.0}[step%3]
				var have any
				if len(got[step]) == 1 {
					if have = got[step][0]["u"]; have == nil {
						have = got[step][0]["a"]
					}
				}
				if have != want {
					t.Fatalf("at t=%d the world got %v, want %v: probe should be told whether it was chosen on the state before (%v)", step, got[step], want, got)
				}
			}
		})
	}
}

func catchAllMind(specWant string) string {
	return "#!/bin/sh\ncat >/dev/null\n" + once(install("spec", `#!/bin/sh
# when: src=a
# want: `+specWant+`
# expect: hit
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"spec"}}'
`)+install("calm", `#!/bin/sh
# when: always
# want: 0.1
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"calm"}}'
`))
}

func TestASpecialistBeatsACatchAllUntilItLosesItsBets(t *testing.T) {
	world := `#!/usr/bin/env python3
import json, sys
got = []
for t in range(70):
    print(json.dumps({"t": t, "src": "ab"[t % 2], "hit": t < 12}), flush=True)
    got.append(json.loads(sys.stdin.readline())["acts"])
open("got", "w").write(json.dumps(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": catchAllMind("0.5"), "limits.json": `{"stall":1,"surprise":1000}`})
	runAgent(t, dir)
	got := acted(t, dir)
	for step := 2; step < 12; step += 2 {
		if names(got[step]) != "spec" {
			t.Fatalf("at t=%d the specialist with an intact record should beat the catch-all: %v", step, got)
		}
	}
	for step := 60; step < len(got); step += 2 {
		if names(got[step]) != "calm" {
			t.Fatalf("at t=%d the specialist that lost most of its bets should lose to the catch-all: %v", step, got)
		}
	}
	rows := ledger(t, dir)
	if spec := rows["spec"]; num(t, spec[2]) <= num(t, spec[1]) || num(t, spec[7]) >= num(t, spec[6]) {
		t.Fatalf("the ledger should show spec losing its bets and its states: %v", rows)
	}
}

func TestAnOutscoredReflexsBetIsVoid(t *testing.T) {
	mind := "#!/bin/sh\ncat >/dev/null\n" + once(install("patient", `#!/bin/sh
# when: always
# want: 0.5
# expect: done
# within: 5
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"wait"}}'
`)+install("eager", `#!/bin/sh
# when: go
# want: 0.9
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"go"}}'
`))
	world := `#!/usr/bin/env python3
import json, sys
got = []
for t in range(16):
    print(json.dumps({"t": t, "go": 4 <= t < 8, "done": False}), flush=True)
    got.append(json.loads(sys.stdin.readline())["acts"])
open("got", "w").write(json.dumps(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	got := acted(t, dir)
	if names(got[2]) != "wait" || names(got[5]) != "go" || names(got[9]) != "wait" {
		t.Fatalf("patient should run, be outscored by eager while go holds, then run again: %v", got)
	}
	rows := ledger(t, dir)
	patient := rows["patient"]
	if patient == nil || patient[8] != "1" || patient[2] != "1" {
		t.Fatalf("the bet patient made before eager outscored it should be void, and the one after should be missed: %v", rows)
	}
	var surprised int
	for _, s := range events(t, dir, "embody.surprised") {
		if s["reflex"] == "patient" {
			surprised++
		}
	}
	if surprised != 1 {
		t.Fatalf("a void bet should not surprise: %v", events(t, dir, "embody.surprised"))
	}
	var scored bool
	for _, s := range events(t, dir, "embody.scored") {
		scored = scored || (s["reflex"] == "patient" && s["void"] == 1.0)
	}
	if !scored {
		t.Fatalf("embody.scored should carry void: %v", events(t, dir, "embody.scored"))
	}
}

func TestAReplyExpectationSettlesLikeAHeader(t *testing.T) {
	for _, c := range []struct {
		raw  string
		kept map[string]any
		miss map[string]any
	}{
		{`"x>3 !fallen"`, map[string]any{"x": 4.0, "fallen": false}, map[string]any{"x": 4.0, "fallen": true}},
		{`["pose.arm.1>=0.5"]`, map[string]any{"pose": map[string]any{"arm": []any{0.0, 0.7}}}, map[string]any{"pose": map[string]any{"arm": []any{0.0}}}},
		{`{"guards": "mode=walk|run", "near": {"x": 2}, "tol": 0.5}`, map[string]any{"mode": "run", "x": 2.4}, map[string]any{"mode": "run", "x": 2.6}},
		{`{"near": {"x": 2}, "tol": {"x": 0.1}, "at": 3}`, map[string]any{"x": 2.05}, map[string]any{"x": 2.2}},
	} {
		x, err := parseExpect(json.RawMessage(c.raw))
		if err != nil || x == nil {
			t.Fatalf("%s: %v", c.raw, err)
		}
		if ok, _ := x[0].settle(c.kept, nil); !ok {
			t.Fatalf("%s should hold on %v", c.raw, c.kept)
		}
		if ok, _ := x[0].settle(c.miss, nil); ok {
			t.Fatalf("%s should not hold on %v", c.raw, c.miss)
		}
	}
	x, _ := parseExpect(json.RawMessage(`{"guards": ["state=done"], "within": "3m", "subject": "pr-7"}`))
	if x[0].within.dur.Minutes() != 3 || *x[0].Subject != "pr-7" {
		t.Fatalf("a duration and a subject should be read: %+v", x)
	}
	for _, bad := range []string{`{"guard": "x"}`, `{"guards": "x", "within": 2, "at": 2}`, `{"guards": "x", "within": "soon"}`, `7`} {
		if _, err := parseExpect(json.RawMessage(bad)); err == nil {
			t.Fatalf("%s should be refused", bad)
		}
	}
	if x, err := parseExpect(json.RawMessage(`null`)); x != nil || err != nil {
		t.Fatal("expect null should mean no bet")
	}
}

func TestAPredictionSettlesAgainstTheState(t *testing.T) {
	r, err := resident.ParseLine("ctrl", []byte(`{"u_wheel": 6.0, "predict": {"expect": {"dx": 1.0}, "tol": {"dx": 0.2}}}`))
	if err != nil {
		t.Fatal(err)
	}
	pred := predictExpectation(r.Predict)[0]
	if ok, _ := pred.settle(map[string]any{"dx": 1.1}, nil); !ok {
		t.Fatal("dx=1.1 is within 0.2 of 1.0")
	}
	if ok, why := pred.settle(map[string]any{"dx": 1.6}, nil); ok || !strings.HasPrefix(why, "dx=") {
		t.Fatal("dx=1.6 should surprise")
	}
	nested := predictExpectation(&resident.Predict{Expect: map[string]float64{"pole.dx": 1}, Tol: map[string]float64{"pole.dx": 0.2}})[0]
	if ok, _ := nested.settle(map[string]any{"pole": map[string]any{"dx": 1.6}}, nil); ok {
		t.Fatal("a prediction about a nested field should be checked")
	}
}
