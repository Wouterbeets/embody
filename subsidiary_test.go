package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestSlotOrderDAG(t *testing.T) {
	g := map[string]*edge{
		"motor":  {name: "motor", reflex: true, when: parseGuards(false, "gait.phase=1")},
		"gait":   {name: "gait", reflex: true, owns: "gait", when: parseGuards(false, "tactic.vx>0")},
		"tactic": {name: "tactic", reflex: true, owns: "tactic", when: parseGuards(false, "always")},
	}
	got := slotOrder(g)
	want := []string{"tactic", "gait", "world"}
	if strings.Join(got, ",") != strings.Join(want, ",") {
		t.Fatalf("slotOrder = %v, want %v", got, want)
	}
}

func TestRelativeAtZeroExpectation(t *testing.T) {
	x := newExpectation([]string{"x>@0+0.5", "d<@0-0.2"}, false, "4")
	s0 := map[string]any{"x": 1.0, "d": 5.0}
	snap := x.snapshot(s0)
	if snap["x"] != 1.0 || snap["d"] != 5.0 {
		t.Fatalf("unexpected snapshot: %v", snap)
	}
	if ok, _ := x.settle(s0, snap); ok {
		t.Fatalf("relative progress guard should not hold at t=0")
	}
	if ok, _ := x.settle(map[string]any{"x": 1.4, "d": 4.9}, snap); ok {
		t.Fatalf("should not settle before both thresholds crossed")
	}
	if ok, _ := x.settle(map[string]any{"x": 1.6, "d": 4.7}, snap); !ok {
		t.Fatalf("should settle once x>1.5 and d<4.8")
	}
}

func TestSubsidiaryTreeMultiRateAndHold(t *testing.T) {
	dir := t.TempDir()
	actsFile := filepath.Join(dir, "acts.jsonl")
	world := `#!/bin/sh
for i in 1 2 3 4 5 6; do
  printf '{"step":%d,"dt":0.002,"up":true,"x":%d}\n' "$i" "$i"
  IFS= read -r line || exit 0
  printf '%s\n' "$line" >> ` + actsFile + `
done
`
	writeExec(t, filepath.Join(dir, "world"), world)
	writeExec(t, filepath.Join(dir, "mind"), "#!/bin/sh\nexit 0\n")
	os.WriteFile(filepath.Join(dir, "limits.json"), []byte(`{"stall":100}`), 0o644)

	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	tacticCount := filepath.Join(dir, "tactic.count")
	installCmd(t, a.home, "tactic", `#!/bin/sh
# owns: tactic
# every: 4
# when: always
# expect: x>@0+1
# within: 5
echo 1 >> `+tacticCount+`
echo '{"acts":[{"vx":1.5}]}'
`)
	installCmd(t, a.home, "gait", `#!/bin/sh
# owns: gait
# when: tactic.vx>1
# hold: up
# for: 2
echo '{"acts":[{"swing":1}]}'
`)
	installCmd(t, a.home, "motor", `#!/bin/sh
# when: gait.swing=1
# hold: up
# for: 2
echo '{"acts":[{"u":0.75}]}'
`)
	a.graph, err = loadGraph(a.home)
	if err != nil {
		t.Fatal(err)
	}
	a.slots = slotOrder(a.graph)
	if err := a.run(); err != nil {
		t.Fatal(err)
	}

	rawActs, err := os.ReadFile(actsFile)
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(string(rawActs)), "\n")
	if len(lines) != 6 {
		t.Fatalf("got %d act lines, want 6", len(lines))
	}
	for i, l := range lines {
		if !strings.Contains(l, `"u":0.75`) {
			t.Fatalf("tick %d missing motor act: %s", i+1, l)
		}
	}
	tc, _ := os.ReadFile(tacticCount)
	runs := len(strings.Fields(string(tc)))
	if runs != 2 {
		t.Fatalf("tactic with # every: 4 ran %d times over 6 ticks, want 2 (ticks 1 and 5)", runs)
	}
	if a.score("motor").Kept == 0 || a.score("gait").Kept == 0 || a.score("tactic").Kept == 0 {
		t.Fatalf("expected Kept>0 across all 3 layers, got tactic=%+v gait=%+v motor=%+v", a.score("tactic"), a.score("gait"), a.score("motor"))
	}
}

func TestTimescaleWeightedEscalation(t *testing.T) {
	dir := t.TempDir()
	actsFile := filepath.Join(dir, "acts.jsonl")
	wokeFile := filepath.Join(dir, "mind.woke")
	world := `#!/bin/sh
for i in 1 2 3 4 5 6; do
  ok=true
  if [ "$i" -ge 2 ]; then ok=false; fi
  printf '{"step":%d,"dt":0.002,"ok":%s}\n' "$i" "$ok"
  IFS= read -r line || exit 0
  printf '%s\n' "$line" >> ` + actsFile + `
done
`
	writeExec(t, filepath.Join(dir, "world"), world)
	writeExec(t, filepath.Join(dir, "mind"), "#!/bin/sh\necho woke >> "+wokeFile+"\n")
	os.WriteFile(filepath.Join(dir, "limits.json"), []byte(`{"surprise":3.0,"mind_signal":5.0,"stall":100}`), 0o644)

	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	installCmd(t, a.home, "safe", `#!/bin/sh
# when: never
# want: 0.2
echo '{"acts":[{"u":"safe"}]}'
`)
	installCmd(t, a.home, "fast_motor", `#!/bin/sh
# when: always
# hold: ok
# for: 1
# fallback: safe
echo '{"acts":[{"u":"fast"}]}'
`)
	a.graph, err = loadGraph(a.home)
	if err != nil {
		t.Fatal(err)
	}
	a.slots = slotOrder(a.graph)
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	if !a.reflex("fast_motor").withdrawn {
		t.Fatalf("expected fast_motor to withdraw locally to safe fallback")
	}
	rawActs, _ := os.ReadFile(actsFile)
	if !strings.Contains(string(rawActs), `"u":"safe"`) {
		t.Fatalf("expected local fallback 'safe' to take over immediately, got:\n%s", rawActs)
	}
	if _, err := os.Stat(wokeFile); err == nil {
		t.Fatalf("fast 2ms motor miss should be absorbed locally without waking Mind (mindSignal=%.3f)", a.mindSignal)
	}
	if a.mindSignal <= 0 || a.mindSignal >= 5.0 {
		t.Fatalf("expected tiny positive mindSignal < 5.0, got %.3f", a.mindSignal)
	}

	w := a.signalWeight(1.0)
	if w < 1.5 {
		t.Fatalf("expected 1s horizon weight >= 1.5, got %.3f", w)
	}
	if a.signalWeight(0.002) > 0.05 {
		t.Fatalf("expected 2ms horizon weight <= 0.05, got %.3f", a.signalWeight(0.002))
	}
}

func requireBetsAgent(t *testing.T, reflex string) (*agent, string) {
	t.Helper()
	dir := t.TempDir()
	wokeFile := filepath.Join(dir, "mind.woke")
	writeExec(t, filepath.Join(dir, "world"), `#!/bin/sh
for i in 1 2 3 4 5 6; do
  printf '{"step":%d}\n' "$i"
  IFS= read -r line || exit 0
done
`)
	writeExec(t, filepath.Join(dir, "mind"), "#!/bin/sh\ncat >> "+wokeFile+"\n")
	os.WriteFile(filepath.Join(dir, "limits.json"), []byte(`{"require_bets":true,"stall":3}`), 0o644)
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	tryDir := filepath.Join(dir, "try")
	off, before, err := a.syncTry(tryDir)
	if err != nil {
		t.Fatal(err)
	}
	installCmd(t, tryDir, "act", reflex)
	raw, _ := os.ReadFile(filepath.Join(tryDir, "events.jsonl"))
	if bad := a.vet(parseCandidate(raw[off:]), tryDir, os.Environ(), before); bad != "" {
		t.Fatalf("vet reads no script for bets, but refused: %q", bad)
	}
	installCmd(t, a.home, "act", reflex)
	if a.graph, err = loadGraph(a.home); err != nil {
		t.Fatal(err)
	}
	a.slots = slotOrder(a.graph)
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	return a, wokeFile
}

func TestRequireBetsWakesForAReflexThatActsWithoutABet(t *testing.T) {
	a, wokeFile := requireBetsAgent(t, `#!/bin/sh
# when: always
echo '{"acts":[{"u":0}]}'
`)
	woke, _ := os.ReadFile(wokeFile)
	if !strings.Contains(string(woke), "act acted 3 times in a row without a bet") {
		t.Fatalf("expected the mind to be woken for the betless reflex, got: %q", woke)
	}
	if n := strings.Count(string(woke), "without a bet"); n != 1 {
		t.Fatalf("expected one wake for the run of betless acts, got %d", n)
	}
	if a.score("act").Unbet != 6 {
		t.Fatalf("expected 6 unbet acts, got %+v", a.score("act"))
	}
}

func TestRequireBetsIgnoresIdleReflexWithoutActs(t *testing.T) {
	_, wokeFile := requireBetsAgent(t, `#!/bin/sh
# when: always
echo '{"acts":[]}'
`)
	if woke, err := os.ReadFile(wokeFile); err == nil {
		t.Fatalf("an idle reflex emitting no acts should not wake the mind for missing bets, got: %q", woke)
	}
}

func TestRequireBetsAcceptsABetTheScriptDoesNotQuote(t *testing.T) {
	a, wokeFile := requireBetsAgent(t, `#!/bin/sh
# when: always
jq -c '{acts:[{u:1}],expect:{guards:["step>@0"],within:2}}'
`)
	if woke, err := os.ReadFile(wokeFile); err == nil {
		t.Fatalf("a reflex that bets in its proposal should not wake the mind, got: %q", woke)
	}
	if s := a.score("act"); s.Kept == 0 || s.Unbet != 0 {
		t.Fatalf("expected kept bets and none unbet, got %+v", s)
	}
}

func TestRefusedInstallKeepsWhatTheMindSaid(t *testing.T) {
	dir := t.TempDir()
	writeExec(t, filepath.Join(dir, "world"), "#!/bin/sh\necho '{\"step\":1}'\nIFS= read -r line\n")
	writeExec(t, filepath.Join(dir, "mind"), `#!/bin/sh
cat >/dev/null
echo '{"name":"mind.said","payload":{"turn":1}}' | self hear >/dev/null
self make command bad "wants too much" >/dev/null <<'SH'
#!/bin/sh
# when: always
# want: 7
echo '{"acts":[]}'
SH
`)
	os.WriteFile(filepath.Join(dir, "limits.json"), []byte(`{"stall":1,"retries":0}`), 0o644)
	runAgent(t, dir)
	if got := events(t, dir, "embody.refused"); len(got) != 1 {
		t.Fatalf("expected one refusal, got %d", len(got))
	}
	if got := events(t, dir, "mind.said"); len(got) != 1 {
		t.Fatalf("expected the refused wake's mind.said to be kept in the body, got %d", len(got))
	}
	if got := events(t, dir, "embody.installed"); len(got) != 0 {
		t.Fatalf("expected nothing installed, got %d", len(got))
	}
}

func TestSubsidiaryLocalRearmSelfHeals(t *testing.T) {
	dir := t.TempDir()
	actsFile := filepath.Join(dir, "acts.jsonl")
	wokeFile := filepath.Join(dir, "mind.woke")
	world := `#!/bin/sh
for i in 1 2 3 4 5 6 7 8 9 10; do
  ok=true
  if [ "$i" -eq 2 ]; then ok=false; fi
  printf '{"step":%d,"dt":0.002,"ok":%s}\n' "$i" "$ok"
  IFS= read -r line || exit 0
  printf '%s\n' "$line" >> ` + actsFile + `
done
`
	writeExec(t, filepath.Join(dir, "world"), world)
	writeExec(t, filepath.Join(dir, "mind"), "#!/bin/sh\necho woke >> "+wokeFile+"\n")
	os.WriteFile(filepath.Join(dir, "limits.json"), []byte(`{"surprise":3.0,"mind_signal":5.0,"rearm_after":2,"stall":100}`), 0o644)

	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	installCmd(t, a.home, "safe", `#!/bin/sh
# when: never
# want: 0.2
echo '{"acts":[{"u":"safe"}]}'
`)
	installCmd(t, a.home, "fast_motor", `#!/bin/sh
# when: always
# hold: ok
# for: 1
# fallback: safe
echo '{"acts":[{"u":"fast"}]}'
`)
	a.graph, err = loadGraph(a.home)
	if err != nil {
		t.Fatal(err)
	}
	a.slots = slotOrder(a.graph)
	if err := a.run(); err != nil {
		t.Fatal(err)
	}

	rawActs, _ := os.ReadFile(actsFile)
	lines := strings.Split(strings.TrimSpace(string(rawActs)), "\n")
	if len(lines) != 10 {
		t.Fatalf("got %d ticks, want 10", len(lines))
	}
	if !strings.Contains(lines[1], `"u":"safe"`) {
		t.Fatalf("expected tick 2 fallback safe, got %s", lines[1])
	}
	if !strings.Contains(lines[len(lines)-1], `"u":"fast"`) {
		t.Fatalf("expected fast_motor to self-heal and resume by tick 10, got:\n%s", rawActs)
	}
	if _, err := os.Stat(wokeFile); err == nil {
		t.Fatalf("transient 1-tick upset should self-heal without waking Mind")
	}
	if a.score("fast_motor").Kept == 0 {
		t.Fatalf("expected fast_motor to score Kept bets after re-arming, got %+v", a.score("fast_motor"))
	}
	if a.reflex("fast_motor").strikes != 0 {
		t.Fatalf("expected strikes to heal back to 0 after kept bets, got %d", a.reflex("fast_motor").strikes)
	}
}

func TestSubsidiaryChronicFailureEscalates(t *testing.T) {
	dir := t.TempDir()
	wokeFile := filepath.Join(dir, "mind.woke")
	world := `#!/bin/sh
for i in $(seq 1 60); do
  ok=false
  if [ "$i" -eq 1 ]; then ok=true; fi
  printf '{"step":%d,"dt":0.002,"ok":%s}\n' "$i" "$ok"
  IFS= read -r line || exit 0
done
`
	writeExec(t, filepath.Join(dir, "world"), world)
	writeExec(t, filepath.Join(dir, "mind"), "#!/bin/sh\necho woke >> "+wokeFile+"\n")
	os.WriteFile(filepath.Join(dir, "limits.json"), []byte(`{"surprise":3.0,"mind_signal":50.0,"rearm_after":1,"stall":100}`), 0o644)

	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	installCmd(t, a.home, "safe", `#!/bin/sh
# when: never
# want: 0.2
echo '{"acts":[{"u":"safe"}]}'
`)
	installCmd(t, a.home, "fast_motor", `#!/bin/sh
# when: always
# hold: ok
# for: 1
# fallback: safe
echo '{"acts":[{"u":"fast"}]}'
`)
	a.graph, err = loadGraph(a.home)
	if err != nil {
		t.Fatal(err)
	}
	a.slots = slotOrder(a.graph)
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	if !a.reflex("fast_motor").withdrawn {
		t.Fatalf("expected chronically failing fast_motor to remain withdrawn")
	}
	if _, err := os.Stat(wokeFile); err != nil {
		t.Fatalf("expected chronic failure (5 strikes) to wake the Mind (strikes=%d)", a.reflex("fast_motor").strikes)
	}
}

func TestTickAndRearmBackoff(t *testing.T) {
	a := &agent{reflexes: map[string]*reflexState{}, step: 5}
	if a.tick() != 0 || a.signalWeight(0.002) != 1 || a.signalWeight(4500) != 1 {
		t.Fatalf("a world that gives no dt has no timescale: tick %v, weights %v %v", a.tick(), a.signalWeight(0.002), a.signalWeight(4500))
	}
	a.limits.DT = 0.002
	if a.tick() != 0.002 || a.signalWeight(0.002) > 0.05 || a.signalWeight(1) < 1.5 {
		t.Fatalf("limits dt 0.002: tick %v, weights %v %v", a.tick(), a.signalWeight(0.002), a.signalWeight(1))
	}
	a.dt = 0.01
	if a.tick() != 0.01 {
		t.Fatalf("the state's dt should win over limits, got %v", a.tick())
	}
	before := time.Now()
	a.scheduleRearm("walk", 1)
	if a.reflex("walk").rearmStep != 15 {
		t.Fatalf("strike 1 waits 10 steps, got step %d", a.reflex("walk").rearmStep)
	}
	if d := a.reflex("walk").rearmAt.Sub(before); d < 1900*time.Millisecond || d > 2500*time.Millisecond {
		t.Fatalf("strike 1 waits 2s too, got %v", d)
	}
	a.scheduleRearm("walk", 3)
	if a.reflex("walk").rearmStep != 45 {
		t.Fatalf("strike 3 waits 40 steps, got step %d", a.reflex("walk").rearmStep)
	}
	if d := a.reflex("walk").rearmAt.Sub(before); d < 7900*time.Millisecond || d > 8500*time.Millisecond {
		t.Fatalf("strike 3 waits 8s too, got %v", d)
	}
	a.reflex("walk").withdrawn = true
	a.reflex("walk").rearmAt = time.Now().Add(-time.Second)
	a.rearmCheck()
	if !a.reflex("walk").withdrawn {
		t.Fatal("re-armed on time alone, before its steps came round")
	}
	a.limits.RearmAfter = span{steps: 2}
	a.reflex("walk").rearmAt = time.Time{}
	a.scheduleRearm("walk", 2)
	if a.reflex("walk").rearmStep != 9 || !a.reflex("walk").rearmAt.IsZero() {
		t.Fatalf("rearm_after 2 at strike 2 waits 4 steps and no time, got step %d until %v", a.reflex("walk").rearmStep, a.reflex("walk").rearmAt)
	}
}

func TestEveryBodyRearmsAfterAMiss(t *testing.T) {
	dir := t.TempDir()
	actsFile := filepath.Join(dir, "acts.jsonl")
	wokeFile := filepath.Join(dir, "mind.woke")
	writeExec(t, filepath.Join(dir, "world"), `#!/bin/sh
for i in 1 2 3 4 5 6 7 8; do
  ok=true
  if [ "$i" -eq 2 ]; then ok=false; fi
  printf '{"step":%d,"ok":%s}\n' "$i" "$ok"
  IFS= read -r line || exit 0
  printf '%s\n' "$line" >> `+actsFile+`
done
`)
	writeExec(t, filepath.Join(dir, "mind"), "#!/bin/sh\necho woke >> "+wokeFile+"\n")
	os.WriteFile(filepath.Join(dir, "limits.json"), []byte(`{"surprise":1,"rearm_after":2,"stall":100,"wait_on_empty":false}`), 0o644)
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	installCmd(t, a.home, "safe", "#!/bin/sh\n# when: never\necho '{\"acts\":[{\"u\":\"safe\"}]}'\n")
	installCmd(t, a.home, "walk", "#!/bin/sh\n# when: always\n# hold: ok\n# for: 1\n# fallback: safe\necho '{\"acts\":[{\"u\":\"walk\"}]}'\n")
	if a.graph, err = loadGraph(a.home); err != nil {
		t.Fatal(err)
	}
	a.slots = slotOrder(a.graph)
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	raw, _ := os.ReadFile(actsFile)
	lines := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(lines) != 8 || !strings.Contains(lines[2], `"u":"safe"`) || !strings.Contains(lines[7], `"u":"walk"`) {
		t.Fatalf("walk should give way to safe after its miss and come back, got:\n%s", raw)
	}
	if a.reflex("walk").withdrawn {
		t.Fatal("walk is still off the menu")
	}
	if _, err := os.Stat(wokeFile); err != nil {
		t.Fatal("a world without dt weighs a miss at full strength, so the mind should have been woken")
	}
}

func TestSlotCycleIsRefused(t *testing.T) {
	g := map[string]*edge{
		"plan": {name: "plan", reflex: true, owns: "plan", when: parseGuards(false, "gait.ok")},
		"gait": {name: "gait", reflex: true, owns: "gait", after: []string{"plan"}},
		"look": {name: "look", reflex: true, owns: "look", when: parseGuards(false, "always")},
	}
	order, cycle := orderSlots(g)
	if strings.Join(cycle, ",") != "gait,plan" {
		t.Fatalf("cycle = %v, want gait,plan", cycle)
	}
	if len(order) != 4 || order[0] != "look" || order[3] != "world" {
		t.Fatalf("order = %v", order)
	}
}

func TestForwardAtForecastEarnsKeptAndMissed(t *testing.T) {
	dir := t.TempDir()
	world := `#!/bin/sh
for i in 1 2 3 4 5 6; do
  printf '{"step":%d,"dt":0.002,"z":0.%d}\n' "$i" "$i"
  read -r _
done
printf '{"step":7,"dt":0.002,"z":0.0}\n'
read -r _
`
	writeExec(t, filepath.Join(dir, "world"), world)
	writeExec(t, filepath.Join(dir, "mind"), "#!/bin/sh\ncat >/dev/null\n")
	os.WriteFile(filepath.Join(dir, "limits.json"), []byte(`{"require_bets":true,"surprise":10.0,"stall":100}`), 0o644)

	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	installCmd(t, a.home, "ctrl", `#!/bin/sh
# when: always
# want: 0.9
# hold: z>=0
# for: 5s
jq -c '{acts:[{u:"ok"}],expect:{near:{z:(.z+0.2)},tol:0.05,at:2}}'
`)
	a.graph, err = loadGraph(a.home)
	if err != nil {
		t.Fatal(err)
	}
	a.slots = slotOrder(a.graph)
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	s := a.score("ctrl")
	if s == nil || s.Kept < 3 {
		t.Fatalf("expected forward at-forecasts to earn Kept (>=3), got %+v", s)
	}
	if s.Missed < 1 {
		t.Fatalf("expected broken forward at-forecast on tick 7 to record Missed (>=1), got %+v", s)
	}
	if s.Unbet != 0 {
		t.Fatalf("expected forward at-forecasts not to be counted as Unbet, got %+v", s)
	}
}

func TestFastSlotBetsDoNotDrownSlowSlotSurprise(t *testing.T) {
	dir := t.TempDir()
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	a.dt = 0.002
	a.graph = map[string]*edge{
		"tactic": {name: "tactic", owns: "tactic", fallback: "tactic_fb"},
		"motor":  {name: "motor", owns: "world"},
	}
	// Tactic accumulates surprise (3.0) on the tactic slot.
	a.slot("tactic").signal = 3.0
	a.syncMindSignal()

	// Motor keeps 200 rapid bets on the world slot; tactic's surprise must remain untouched.
	motorBet := &bet{reflex: "motor", x: &expectation{}, horizonSec: 0.02}
	for range 200 {
		a.settle(motorBet, true, "", false, []byte(`{}`))
	}
	if got := a.slot("tactic").signal; got != 3.0 {
		t.Fatalf("fast motor bets on world slot decayed tactic slot signal to %.4f, want 3.0", got)
	}
	if a.mindSignal != 3.0 {
		t.Fatalf("expected peak mindSignal 3.0, got %.4f", a.mindSignal)
	}

	// On the same slot, rapid kept bets do not accelerate decay beyond wall time,
	// whereas a full signalHalfLife halves the signal cleanly.
	now := time.Now()
	ws := a.slot("world")
	ws.signal, ws.signalAt = 4.0, now
	fastBet := &bet{reflex: "motor", x: &expectation{}, horizonSec: 0.002}
	for range 200 {
		a.settle(fastBet, true, "", false, []byte(`{}`))
	}
	if ws.signal < 3.95 {
		t.Fatalf("200 rapid bets over-decayed time-based world signal to %.4f (want >= 3.95)", ws.signal)
	}
	ws.signal, ws.signalAt = 4.0, now.Add(-signalHalfLife)
	decaySlotSignal(ws, now)
	if ws.signal < 1.99 || ws.signal > 2.01 {
		t.Fatalf("expected one half-life to halve 4.0 to ~2.0, got %.4f", ws.signal)
	}
}

func writeExec(t *testing.T, path, body string) {
	t.Helper()
	if err := os.WriteFile(path, []byte(body), 0o755); err != nil {
		t.Fatal(err)
	}
}

func installCmd(t *testing.T, home, name, script string) {
	t.Helper()
	if _, err := self(home, []byte(script), "make", "command", name, "test "+name); err != nil {
		t.Fatalf("install %s: %v", name, err)
	}
}
