package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestAsyncSlotDoesNotBlockLoop(t *testing.T) {
	world := `#!/usr/bin/env python3
import json, os, sys, time

out_path = os.path.join(os.environ["EMBODY_DIR"], "ticks.jsonl")
with open(out_path, "w") as out:
    for step in range(1, 15):
        t0 = time.monotonic()
        print(json.dumps({"step": step, "ok": True}), flush=True)
        reply = sys.stdin.readline()
        dt_ms = (time.monotonic() - t0) * 1000.0
        out.write(json.dumps({"step": step, "dt_ms": round(dt_ms, 2), "reply": json.loads(reply)}) + "\n")
        out.flush()
        time.sleep(0.035)
`
	dir := folder(t, map[string]string{
		"world":       world,
		"limits.json": `{"stall":50,"retries":0,"wait_on_empty":false}`,
	})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	install := func(name, script string, args ...string) {
		t.Helper()
		argv := append([]string{"make", "command", name, name}, args...)
		if _, err := self(a.home, []byte(script), argv...); err != nil {
			t.Fatal(err)
		}
	}
	// Slow async cognition reflex: sleeps 180ms before publishing mode=build_base.
	install("cognition", "#!/bin/sh\n# owns: cognition\n# every: 5s\n# async:\n# when: ok\nsleep 0.18\necho '{\"acts\":[{\"mode\":\"build_base\"}]}'\n")
	// Fast resident world reflex: echoes cognition.mode immediately.
	install("worker", `#!/usr/bin/env python3
# resident: jsonl
# when: ok
import json, sys
for line in sys.stdin:
    st = json.loads(line)
    mode = (st.get("cognition") or {}).get("mode", "none")
    print(json.dumps({"acts": [{"seen": mode}]}), flush=True)
`, "--resident", "jsonl")

	a, err = open(dir)
	if err != nil {
		t.Fatal(err)
	}
	t0 := time.Now()
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	_ = t0
	raw, err := os.ReadFile(filepath.Join(dir, "ticks.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(lines) != 14 {
		t.Fatalf("expected 14 ticks, got %d", len(lines))
	}
	var sawNone, sawBuild bool
	for _, ln := range lines {
		var row struct {
			Step  int     `json:"step"`
			DtMs  float64 `json:"dt_ms"`
			Reply struct {
				Acts []map[string]string `json:"acts"`
			} `json:"reply"`
		}
		if err := json.Unmarshal([]byte(ln), &row); err != nil {
			t.Fatal(err)
		}
		if row.DtMs > 120 {
			t.Fatalf("tick %d blocked for %.1fms (async slot should never block the loop)", row.Step, row.DtMs)
		}
		seen := row.Reply.Acts[0]["seen"]
		if seen == "none" {
			sawNone = true
		}
		if seen == "build_base" {
			sawBuild = true
		}
	}
	if !sawNone || !sawBuild {
		t.Fatalf("expected early ticks to run immediately ('none') and later ticks to latch ('build_base'): none=%v build=%v\n%s", sawNone, sawBuild, string(raw))
	}
}

func TestProtectedCommandAndAsyncWorldValidation(t *testing.T) {
	dir := folder(t, map[string]string{
		"world":       "#!/bin/sh\necho '{\"step\":1}'\nread -r _\n",
		"limits.json": `{"protected":["cognition"],"stall":10,"retries":0}`,
	})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	c := &candidate{
		commands:    []string{"cognition"},
		declaredCmd: map[string]bool{"cognition": true},
		retired:     map[string]bool{},
		resProto:    map[string]string{},
		names:       []string{"command/cognition"},
	}
	if bad := a.touchesProtected(c); !strings.Contains(bad, "protected") {
		t.Fatalf("expected protected command edit to be refused, got %q", bad)
	}
	g := map[string]*edge{
		"bad_world_async": {name: "bad_world_async", reflex: true, async: true},
	}
	if bad := validateAsync(g); !strings.Contains(bad, "non-world") {
		t.Fatalf("expected async on world slot to be refused, got %q", bad)
	}
}

func TestAsyncSlotWakesOnMacroBet(t *testing.T) {
	// Cognition sets # every: 10m (no fast timer!) and stakes a macro bet
	// `expect: {"guards":["armed=1"],"within":100}`. It must stay quiet while
	// armed=0 (ticks 2..6), then wake immediately when armed=1 arrives at tick 7,
	// receiving embody.last_bet.kept == true and advancing mode to fortify.
	world := `#!/usr/bin/env python3
import json, os, sys, time

out_path = os.path.join(os.environ["EMBODY_DIR"], "modes.jsonl")
with open(out_path, "w") as out:
    for step in range(1, 14):
        armed = 1 if step >= 7 else 0
        print(json.dumps({"step": step, "ok": True, "armed": armed}), flush=True)
        reply = sys.stdin.readline()
        out.write(json.dumps({"step": step, "armed": armed, "reply": json.loads(reply)}) + "\n")
        out.flush()
        time.sleep(0.03)
`
	dir := folder(t, map[string]string{
		"world":       world,
		"limits.json": `{"stall":50,"retries":0,"wait_on_empty":false}`,
	})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	install := func(name, script string, args ...string) {
		t.Helper()
		argv := append([]string{"make", "command", name, name}, args...)
		if _, err := self(a.home, []byte(script), argv...); err != nil {
			t.Fatal(err)
		}
	}
	install("cognition", `#!/usr/bin/env python3
# owns: cognition
# every: 10m
# async:
# when: ok
import json, os, sys
st = json.loads(sys.stdin.read())
logp = os.path.join(os.path.dirname(os.environ["SELF_HOME"]), "cog_calls.jsonl")
with open(logp, "a") as f:
    f.write(json.dumps({"step": st.get("step"), "armed": st.get("armed"), "last_bet": (st.get("embody") or {}).get("last_bet")}) + "\n")
if st.get("armed") == 1:
    print(json.dumps({"want": 1.0, "acts": [{"mode": "fortify"}], "expect": {"guards": ["armed=1"], "hold": True, "within": 100}}))
else:
    print(json.dumps({"want": 1.0, "acts": [{"mode": "find_weapon"}], "expect": {"guards": ["armed=1"], "within": 100}}))
`)
	install("worker", `#!/usr/bin/env python3
# resident: jsonl
# when: ok
import json, sys
for line in sys.stdin:
    st = json.loads(line)
    mode = (st.get("cognition") or {}).get("mode", "none")
    print(json.dumps({"acts": [{"mode": mode}]}), flush=True)
`, "--resident", "jsonl")

	a, err = open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(filepath.Join(dir, "cog_calls.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	calls := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(calls) != 2 {
		t.Fatalf("expected exactly 2 cognition calls (boot + macro bet kept), got %d:\n%s", len(calls), string(raw))
	}
	var second struct {
		Step    int         `json:"step"`
		Armed   int         `json:"armed"`
		LastBet *betOutcome `json:"last_bet"`
	}
	if err := json.Unmarshal([]byte(calls[1]), &second); err != nil {
		t.Fatal(err)
	}
	if second.Armed != 1 || second.LastBet == nil || !second.LastBet.Kept {
		t.Fatalf("expected second cognition wake immediately after armed=1 kept bet, got %+v", second)
	}
}

func TestProtectedAsyncWakeBetDoesNotWakeMind(t *testing.T) {
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(1, 22):
    calm = 1 if step not in (6, 13) else 0
    print(json.dumps({"step": step, "ok": 1, "calm": calm}), flush=True)
    _ = sys.stdin.readline()
    time.sleep(0.025)
`
	mind := `#!/bin/sh
echo "woken" >> "$EMBODY_DIR/mind_wakes.log"
`
	dir := folder(t, map[string]string{
		"world":       world,
		"mind":        mind,
		"limits.json": `{"stall":50,"surprise":1,"retries":0,"wait_on_empty":false,"protected":["cognition"]}`,
	})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	install := func(name, script string, args ...string) {
		t.Helper()
		argv := append([]string{"make", "command", name, name}, args...)
		if _, err := self(a.home, []byte(script), argv...); err != nil {
			t.Fatal(err)
		}
	}
	install("cognition", `#!/usr/bin/env python3
# owns: cognition
# every: 10m
# async:
# when: ok
import json, os, sys
st = json.loads(sys.stdin.read())
logp = os.path.join(os.path.dirname(os.environ["SELF_HOME"]), "cog_calls.jsonl")
with open(logp, "a") as f:
    f.write(json.dumps({"step": st.get("step"), "last_bet": (st.get("embody") or {}).get("last_bet")}) + "\n")
print(json.dumps({"want": 1.0, "acts": [{"mode": "watch"}], "expect": {"guards": ["calm=1"], "hold": True, "within": 100}}))
`)
	install("worker", `#!/usr/bin/env python3
# resident: jsonl
# when: ok
import json, sys
for line in sys.stdin:
    _ = json.loads(line)
    print(json.dumps({"acts": [{"a": "step"}]}), flush=True)
`, "--resident", "jsonl")

	a, err = open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	if data, err := os.ReadFile(filepath.Join(dir, "mind_wakes.log")); err == nil && len(strings.TrimSpace(string(data))) > 0 {
		t.Fatalf("protected async slot's missed hold wake_bet should not wake the engineer mind, got: %s", string(data))
	}
	raw, err := os.ReadFile(filepath.Join(dir, "cog_calls.jsonl"))
	if err != nil {
		t.Fatal(err)
	}
	calls := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(calls) < 2 {
		t.Fatalf("expected protected async slot to re-wake on its broken hold bet, got %d calls:\n%s", len(calls), string(raw))
	}
}
