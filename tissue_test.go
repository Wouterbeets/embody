package main

import (
	"encoding/json"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"

	"github.com/wouterbeets/embody/resident"
)

func TestWorldShardsMergeAndIsolate(t *testing.T) {
	world := `#!/bin/sh
out="$EMBODY_DIR/acts.log"
: > "$out"
echo '{"step":1,"okL":true,"okR":true}'
IFS= read -r act1
echo "$act1" >> "$out"
echo '{"step":2,"okL":false,"okR":true}'
IFS= read -r act2
echo "$act2" >> "$out"
echo '{"step":3,"okL":false,"okR":true}'
IFS= read -r act3
echo "$act3" >> "$out"
`
	dir := folder(t, map[string]string{
		"world":       world,
		"limits.json": `{"stall":10,"surprise":1,"rearm_after":100,"retries":0}`,
	})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	install := func(name, script string) {
		t.Helper()
		if _, err := self(a.home, []byte(script), "make", "command", name, name); err != nil {
			t.Fatal(err)
		}
	}
	install("legL", "#!/bin/sh\n# owns: world.legL\n# pos: -0.3 0\n# when: always\n# expect: okL\n# within: 1\n# fallback: legL_brace\necho '{\"acts\":[{\"uL\":1}]}'\n")
	install("legL_brace", "#!/bin/sh\n# owns: world.legL\n# pos: -0.3 0\n# when: never\necho '{\"acts\":[{\"uL\":0}]}'\n")
	install("legR", "#!/bin/sh\n# owns: world.legR\n# pos: 0.3 0\n# when: always\n# expect: okR\n# within: 1\necho '{\"acts\":[{\"uR\":-1}]}'\n")

	a, err = open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(a.slots, []string{"world.legL", "world.legR"}) {
		t.Fatalf("unexpected slots: %v", a.slots)
	}
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(filepath.Join(dir, "acts.log"))
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(lines) != 3 {
		t.Fatalf("expected 3 act lines, got %d: %q", len(lines), string(raw))
	}
	parseAct := func(line string) map[string]float64 {
		var msg struct {
			Acts []map[string]float64 `json:"acts"`
		}
		if err := json.Unmarshal([]byte(line), &msg); err != nil || len(msg.Acts) != 1 {
			t.Fatalf("bad world reply %q: %v", line, err)
		}
		return msg.Acts[0]
	}
	a1 := parseAct(lines[0])
	if a1["uL"] != 1 || a1["uR"] != -1 {
		t.Fatalf("tick 1 did not merge both shards: %v", a1)
	}
	// Tick 2 settles legL's missed bet (okL=false), withdrawing legL to legL_brace
	// while legR stays active untouched.
	a2 := parseAct(lines[1])
	if a2["uL"] != 0 || a2["uR"] != -1 {
		t.Fatalf("tick 2 expected legL fallback (0) and legR intact (-1), got %v", a2)
	}
}

func TestWorldShardConflictLogged(t *testing.T) {
	a := &agent{step: 5}
	merged := map[string]json.RawMessage{}
	owners := map[string]string{}
	a.addFragment("world.a", []json.RawMessage{json.RawMessage(`{"u":1,"a":2}`)}, merged, owners)
	a.addFragment("world.b", []json.RawMessage{json.RawMessage(`{"u":9,"b":3}`)}, merged, owners)
	if string(merged["u"]) != "1" || string(merged["a"]) != "2" || merged["b"] != nil {
		t.Fatalf("unexpected merged keys: %v", merged)
	}
	if !strings.Contains(string(a.pending), `"embody.conflict"`) {
		t.Fatalf("expected embody.conflict event, got %s", string(a.pending))
	}
}

func TestTissueSnapshotOrderIndependence(t *testing.T) {
	g := map[string]*edge{
		"a": {name: "a", reflex: true, pos: []float64{0, 0}},
		"b": {name: "b", reflex: true, pos: []float64{0.5, 0}},
	}
	t1 := newTissue(fieldConfig{Enabled: true, Dim: 4, Lambda: 1, Sigma: 2, Seed: 7}, g)
	t1.cells["a"].prevHum = []float64{0.8, -0.2, 0.3, 0.1}
	t1.cells["b"].prevHum = []float64{-0.4, 0.7, 0.2, -0.5}
	t1.cells["a"].prevAmp = 0.6
	t1.cells["b"].prevAmp = 0.9

	t2 := newTissue(fieldConfig{Enabled: true, Dim: 4, Lambda: 1, Sigma: 2, Seed: 7}, g)
	copy(t2.cells["a"].prevHum, t1.cells["a"].prevHum)
	copy(t2.cells["b"].prevHum, t1.cells["b"].prevHum)
	t2.cells["a"].prevAmp = 0.6
	t2.cells["b"].prevAmp = 0.9
	t2.order = []string{"b", "a"}

	trust := func(string) float64 { return 0.9 }
	noWithdraw := func(string) bool { return false }
	t1.beginTick(trust, noWithdraw)
	t2.beginTick(trust, noWithdraw)

	for _, name := range []string{"a", "b"} {
		for k := range t1.cfg.Dim {
			if math.Abs(t1.cells[name].field[k]-t2.cells[name].field[k]) > 1e-12 {
				t.Fatalf("field depended on evaluation order for %s[%d]: %v vs %v", name, k, t1.cells[name].field, t2.cells[name].field)
			}
		}
	}
}

func TestTissueProximityResonanceSurpriseAndWithdrawal(t *testing.T) {
	g := map[string]*edge{
		"near": {name: "near", reflex: true, pos: []float64{0, 0}},
		"mid":  {name: "mid", reflex: true, pos: []float64{0.4, 0}},
		"far":  {name: "far", reflex: true, pos: []float64{3.0, 0}},
	}
	ti := newTissue(fieldConfig{Enabled: true, Dim: 4, Lambda: 1.0, Sigma: 1.5, Seed: 11}, g)
	for _, c := range ti.cells {
		c.prevHum = []float64{0.7, 0.2, 0, 0}
		c.prevAmp = 0.5
	}
	trust := func(string) float64 { return 0.9 }
	withdrawn := map[string]bool{}
	isW := func(name string) bool { return withdrawn[name] }

	ti.beginTick(trust, isW)
	wMid := ti.pairWeight(ti.cells["near"], ti.cells["mid"])
	wFar := ti.pairWeight(ti.cells["near"], ti.cells["far"])
	if !(wMid > wFar*5) {
		t.Fatalf("expected strong proximity decay: mid=%g far=%g", wMid, wFar)
	}

	// Resonance gating: anti-aligning mid's hum reduces its coupling to near.
	ti.cells["mid"].prevHum = []float64{-0.7, -0.2, 0, 0}
	ti.beginTick(trust, isW)
	wMidAnti := ti.pairWeight(ti.cells["near"], ti.cells["mid"])
	if !(wMidAnti < wMid) {
		t.Fatalf("expected resonance gating to lower anti-aligned coupling: aligned=%g anti=%g", wMid, wMidAnti)
	}

	// Acute surprise on far cell amplifies its hum and widens its reach (pebble recruitment).
	ti.recordBet("far", false, 3.0)
	ti.stepHum(ti.cells["far"])
	ti.cells["far"].prevAmp = ti.cells["far"].nextAmp
	ti.beginTick(trust, isW)
	wFarSurprised := ti.pairWeight(ti.cells["near"], ti.cells["far"])
	if !(wFarSurprised > wFar*3) {
		t.Fatalf("expected acute surprise to expand reach & amplitude: calm=%g surprised=%g", wFar, wFarSurprised)
	}

	// Chronic withdrawal pinches gap junctions shut (g -> 0).
	withdrawn["mid"] = true
	ti.beginTick(trust, isW)
	if ti.pairWeight(ti.cells["near"], ti.cells["mid"]) != 0 || ti.cells["near"].fieldW != ti.pairWeight(ti.cells["near"], ti.cells["far"]) {
		t.Fatalf("expected withdrawn cell conductance to pinch to 0, got %g", ti.pairWeight(ti.cells["near"], ti.cells["mid"]))
	}

	// Cut removes messages. A zero want limit disables local exploration separately.
	ti.cfg.Cut = true
	ti.cfg.MaxWant = 0
	ti.beginTick(trust, func(string) bool { return false })
	if ti.cells["near"].fieldW != 0 {
		t.Fatalf("expected cut field weight 0, got %g", ti.cells["near"].fieldW)
	}
	if got := ti.modulateWant("near", 0.5); got != 0.5 {
		t.Fatalf("expected cut want unchanged, got %g", got)
	}
}

func TestTissueMembranesKeepWorldStateSacred(t *testing.T) {
	g := map[string]*edge{
		"a": {name: "a", reflex: true, pos: []float64{0}},
		"b": {name: "b", reflex: true, pos: []float64{0.2}},
	}
	ti := newTissue(fieldConfig{Enabled: true, Dim: 4, Lambda: 1, Fuzz: 0.1, MaxIn: 0.2, MaxWant: 0.3, MaxOut: 0.2, Inputs: map[string]float64{"x": 1}, Outputs: map[string]float64{"u": 2, "u.0": 2, "u.1": 2}, Seed: 3}, g)
	ti.cells["b"].prevHum = []float64{1, 0, 0, 0}
	ti.cells["b"].prevAmp = 1.0
	ti.beginTick(func(string) float64 { return 0.9 }, func(string) bool { return false })

	realState := map[string]any{"x": 2.0, "q": []any{1.0, -1.0}, "step": 1.0}
	rawLine, _ := json.Marshal(realState)
	modState, modLine := ti.modulateInput("a", realState, rawLine, false)
	if realState["x"] != 2.0 {
		t.Fatalf("input membrane mutated real world state: %v", realState)
	}
	if modState["x"] == 2.0 || string(modLine) == string(rawLine) {
		t.Fatalf("expected input membrane to modulate copy: mod=%v", modState)
	}
	if got := ti.modulateWant("a", 0.5); got == 0.5 {
		t.Fatalf("expected want membrane to nudge excitability")
	}
	if got := ti.modulateWant("a", 0.0); got != 0.0 {
		t.Fatalf("expected hard refusal want=0 to remain 0, got %g", got)
	}
	acts := []json.RawMessage{json.RawMessage(`{"u":1.0}`), json.RawMessage(`{"u":[1.0,-1.0]}`)}
	modActs := ti.modulateActs("a", acts)
	if string(modActs[0]) == string(acts[0]) || string(modActs[1]) == string(acts[1]) {
		t.Fatalf("expected output membrane to modulate scalar and array acts: %s %s", modActs[0], modActs[1])
	}
}

func TestTissueSurvivesMindHotSwap(t *testing.T) {
	g := map[string]*edge{
		"legL": {name: "legL", reflex: true, owns: "world.legL", pos: []float64{-0.3, 0}},
		"legR": {name: "legR", reflex: true, owns: "world.legR", pos: []float64{0.3, 0}},
	}
	a := &agent{
		graph:      g,
		slots:      slotOrder(g),
		reflexes:   map[string]*reflexState{},
		slotStates: map[string]*slotState{},
		owed:       map[owedKey]*bet{},
		due:        map[int][]bet{},
		misses:     newSurprise(),
		pool:       newTestPool(t),
		tissue:     newTissue(fieldConfig{Enabled: true, Dim: 4, Seed: 5}, g),
	}
	a.tissue.cells["legR"].wWant[0] = 1.23
	a.tissue.cells["legR"].prevHum[0] = 0.77

	g2 := map[string]*edge{
		"legL": {name: "legL", reflex: true, owns: "world.legL", pos: []float64{-0.4, 0.1}},
		"legR": {name: "legR", reflex: true, owns: "world.legR", pos: []float64{0.3, 0}},
		"armL": {name: "armL", reflex: true, owns: "world.armL", pos: []float64{-0.3, 0.8}},
	}
	a.swap([]string{"legL"}, g2)

	if a.tissue.cells["legR"].wWant[0] != 1.23 || a.tissue.cells["legR"].prevHum[0] != 0.77 {
		t.Fatalf("swap wiped surviving Right Hemisphere state on legR")
	}
	if !slices.Equal(a.tissue.cells["legL"].pos, []float64{-0.4, 0.1}) {
		t.Fatalf("swap did not update legL pos: %v", a.tissue.cells["legL"].pos)
	}
	if a.tissue.cells["armL"] == nil {
		t.Fatalf("swap did not attach new cell armL")
	}
}

func TestTissueBetweenTickHarmonyEvolution(t *testing.T) {
	g := map[string]*edge{
		"ankle": {name: "ankle", reflex: true, pos: []float64{0, 0}},
		"knee":  {name: "knee", reflex: true, pos: []float64{0.3, 0}},
	}
	ti := newTissue(fieldConfig{Enabled: true, Dim: 4, Lambda: 1.0, Sigma: 1.5, Fuzz: 0.04, EvoSteps: 8, Seed: 19}, g)
	trust := func(string) float64 { return 0.9 }
	noW := func(string) bool { return false }

	for step := range 50 {
		ti.beginTick(trust, noW)
		pebble := 0.0
		if step%8 == 0 {
			pebble = 1.5
		}
		ti.modulateInput("ankle", map[string]any{"f": pebble}, nil, true)
		ti.modulateInput("knee", map[string]any{"f": 0.1}, nil, true)
		ti.modulateWant("ankle", 0.5)
		ti.modulateWant("knee", 0.5)
		switch step % 8 {
		case 0:
			ti.recordBet("ankle", false, 2.0)
		case 1:
			ti.recordBet("knee", false, 2.0)
		default:
			ti.recordBet("ankle", true, 0)
			ti.recordBet("knee", true, 0)
		}
		ti.endTick()
	}
	if ti.stats.EvoTrials == 0 || ti.stats.EvoAccepted == 0 {
		t.Fatalf("expected between-tick harmony evolution to accept improvements, got %+v", ti.stats)
	}
}

// A unit test of one-tick transfer of predictive miss signals. This gives
// immediate feedback and fixed trust. bench/field tests actual routing.
func TestTissuePebbleAndBlindLimbsAblation(t *testing.T) {
	runTrial := func(cut bool) (int, int, int, int) {
		var shockKept, shockTotal, calmKept, calmTotal int
		g := map[string]*edge{
			"legL":        {name: "legL", reflex: true, owns: "world.legL", pos: []float64{-0.3, 0}},
			"legR_cruise": {name: "legR_cruise", reflex: true, owns: "world.legR", pos: []float64{0.3, 0}},
			"legR_brace":  {name: "legR_brace", reflex: true, owns: "world.legR", pos: []float64{0.3, 0}},
		}
		ti := newTissue(fieldConfig{
			Enabled:   true,
			Cut:       cut,
			Dim:       4,
			Lambda:    1.0,
			Sigma:     2.0,
			Fuzz:      0.08,
			MaxWant:   0.45,
			MaxIn:     0.15,
			MaxOut:    0.3,
			LearnRate: 0.35,
			EvoSteps:  6,
			Seed:      101,
		}, g)
		trust := func(string) float64 { return 0.9 }
		noW := func(string) bool { return false }

		const totalSteps = 300
		const warmup = 100
		// Aperiodic pebble schedule (irregular gaps 4..11) so a local clock cannot memorize it.
		pebbleSteps := map[int]bool{}
		rng := rand.New(rand.NewSource(11))
		for s := 5; s < totalSteps; s += 4 + rng.Intn(8) {
			pebbleSteps[s] = true

		}
		for step := range totalSteps {
			ti.beginTick(trust, noW)
			pebbleNow := pebbleSteps[step]
			shockOnRight := step > 0 && pebbleSteps[step-1]

			// legL only sees its own foot sensor (pebbleL).
			pVal := 0.0
			if pebbleNow {
				pVal = 2.0
			}
			ti.modulateInput("legL", map[string]any{"pebbleL": pVal}, nil, true)
			ti.modulateWant("legL", 0.6)
			if pebbleNow {
				ti.recordBet("legL", false, 2.5)
			} else {
				ti.recordBet("legL", true, 0)
			}

			// legR is 100% blind to pebbleL: both reflexes propose equal base want=0.5.
			rState := map[string]any{"qR": 0.2}
			ti.modulateInput("legR_cruise", rState, nil, true)
			ti.modulateInput("legR_brace", rState, nil, true)
			wCruise := ti.modulateWant("legR_cruise", 0.5)
			wBrace := ti.modulateWant("legR_brace", 0.5)

			choseBrace := wBrace >= wCruise
			// Shock on tick after pebble requires bracing; calm ticks reward cruising.
			kept := (shockOnRight && choseBrace) || (!shockOnRight && !choseBrace)
			chosen := "legR_cruise"
			if choseBrace {
				chosen = "legR_brace"
			}
			if kept {
				ti.recordBet(chosen, true, 0)
			} else {
				ti.recordBet(chosen, false, 2.5)
			}
			if step >= warmup {
				if shockOnRight {
					shockTotal++
					if kept {
						shockKept++
					}
				} else {
					calmTotal++
					if kept {
						calmKept++
					}
				}
			}
			ti.endTick()
		}
		return shockKept, shockTotal, calmKept, calmTotal
	}

	openShock, shockTotal, openCalm, calmTotal := runTrial(false)
	cutShock, _, cutCalm, _ := runTrial(true)
	t.Logf("pebble-catch ablation: OPEN shocks=%d/%d calm=%d/%d | CUT shocks=%d/%d calm=%d/%d",
		openShock, shockTotal, openCalm, calmTotal, cutShock, shockTotal, cutCalm, calmTotal)
	if openShock <= cutShock+10 {
		t.Fatalf("expected open field to catch far more shocks than cut: open=%d/%d cut=%d/%d",
			openShock, shockTotal, cutShock, shockTotal)
	}
	if float64(openCalm)/float64(calmTotal) < 0.85 {
		t.Fatalf("expected open field to stay calm on non-shock ticks, got %d/%d", openCalm, calmTotal)
	}
}

func TestTissueContinuousOutMembraneAdaptation(t *testing.T) {
	run := func(cut bool, seed int64) (int, int, int) {
		var kept, total, falseAlarms int
		g := map[string]*edge{
			"legL": {name: "legL", reflex: true, owns: "world.legL", pos: []float64{-0.3, 0}},
			"legR": {name: "legR", reflex: true, owns: "world.legR", pos: []float64{0.3, 0}},
		}
		ti := newTissue(fieldConfig{
			Enabled:   true,
			Cut:       cut,
			Dim:       4,
			Lambda:    1.0,
			Sigma:     2.0,
			Fuzz:      0.12,
			MaxWant:   0.0,
			MaxIn:     0.0,
			MaxOut:    0.45,
			LearnRate: 0.45,
			EvoSteps:  4,
			Seed:      seed, Outputs: map[string]float64{"uR": 2},
		}, g)
		trust := func(string) float64 { return 0.9 }
		noW := func(string) bool { return false }

		for step := range 240 {
			ti.beginTick(trust, noW)
			pebble := step%6 == 0
			shock := step > 0 && (step-1)%6 == 0
			pVal := 0.0
			if pebble {
				pVal = 2.0
			}
			ti.modulateInput("legL", map[string]any{"pebbleL": pVal}, nil, true)
			ti.modulateWant("legL", 0.6)
			if pebble {
				ti.recordBet("legL", false, 2.5)
			} else {
				ti.recordBet("legL", true, 0)
			}

			// Single field-blind legR reflex always outputs base torque uR = 1.0.
			// On shock ticks, legR needs stiffened torque (uR > 1.12) to hold balance.
			ti.modulateInput("legR", map[string]any{"qR": 0.0}, nil, true)
			ti.modulateWant("legR", 0.6)
			acts := ti.modulateActs("legR", []json.RawMessage{json.RawMessage(`{"uR":1.0}`)})
			var act map[string]float64
			_ = json.Unmarshal(acts[0], &act)
			braced := act["uR"] > 1.12
			ok := shock == braced
			if step >= 120 && !shock && braced {
				falseAlarms++
			}
			if ok {
				ti.recordBet("legR", true, 0)
			} else {
				ti.recordBet("legR", false, 2.5)
			}
			if step >= 120 && shock {
				total++
				if ok {
					kept++
				}
			}
			ti.endTick()
		}
		return kept, total, falseAlarms
	}
	var openKept, total, openFalse, cutKept, cutFalse int
	for seed := int64(1); seed <= 16; seed++ {
		k, n, f := run(false, seed)
		openKept += k
		total += n
		openFalse += f
		k, _, f = run(true, seed)
		cutKept += k
		cutFalse += f
	}
	t.Logf("continuous out-membrane stiffening: OPEN=%d/%d CUT=%d/%d", openKept, total, cutKept, total)
	t.Logf("false alarms open=%d cut=%d", openFalse, cutFalse)
	if openKept-openFalse <= cutKept-cutFalse {
		t.Fatalf("expected out-membrane to stiffen on pebble shocks: open=%d/%d cut=%d/%d", openKept, total, cutKept, total)
	}
}

func TestEndToEndBioelectricFieldAgent(t *testing.T) {
	// End-to-end test through embody's real loop + world shards + limits.json field config.
	world := `#!/bin/sh
out="$EMBODY_DIR/trace_acts.log"
: > "$out"
for s in 1 2 3 4 5 6; do
  if [ "$s" -eq 2 ]; then
    echo "{\"step\":$s,\"okL\":false,\"okR\":true,\"q\":1.0}"
  else
    echo "{\"step\":$s,\"okL\":true,\"okR\":true,\"q\":1.0}"
  fi
  IFS= read -r act
  echo "$act" >> "$out"
done
`
	dir := folder(t, map[string]string{
		"world": world,
		"limits.json": `{
			"stall": 10,
			"surprise": 100,
			"retries": 0,
			"field": {"enabled": true, "dim": 4, "lambda": 1.0, "sigma": 2.0, "fuzz": 0.05, "max_in": 0.1, "max_want": 0.2, "max_out": 0.2,"outputs":{"uL":2,"uR":2}, "evo_steps": 4}
		}`,
	})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	install := func(name, script string) {
		t.Helper()
		if _, err := self(a.home, []byte(script), "make", "command", name, name); err != nil {
			t.Fatal(err)
		}
	}
	install("legL", "#!/bin/sh\n# owns: world.legL\n# pos: -0.3 0\n# when: always\n# expect: okL\n# within: 1\necho '{\"acts\":[{\"uL\":1.0}]}'\n")
	install("legR", "#!/bin/sh\n# owns: world.legR\n# pos: 0.3 0\n# when: always\n# expect: okR\n# within: 1\necho '{\"acts\":[{\"uR\":1.0}]}'\n")

	a, err = open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	if a.tissue == nil || a.tissue.stats.Ticks != 6 {
		t.Fatalf("expected tissue to run 6 ticks, got %+v", a.tissue)
	}
	raw, err := os.ReadFile(filepath.Join(dir, "trace_acts.log"))
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(string(raw)), "\n")
	if len(lines) != 6 {
		t.Fatalf("expected 6 merged act lines, got %d", len(lines))
	}
	// Verify acts were merged and gently modulated by the output membrane (not exact 1.0).
	var msg struct {
		Acts []map[string]float64 `json:"acts"`
	}
	if err := json.Unmarshal([]byte(lines[5]), &msg); err != nil || len(msg.Acts) != 1 {
		t.Fatalf("bad final act %q: %v", lines[5], err)
	}
	if msg.Acts[0]["uL"] == 1.0 && msg.Acts[0]["uR"] == 1.0 {
		t.Fatalf("expected bioelectric out-membrane to modulate acts, got exact %v", msg.Acts[0])
	}
}

// Immediate feedback helper for isolated tissue unit tests.
func (t *tissue) recordBet(name string, kept bool, bits float64) {
	t.reinforce(name, t.capture(name), kept, bits)
}

func newTestPool(t *testing.T) *resident.Pool {
	t.Helper()
	return resident.NewPool(t.TempDir(), nil)
}
