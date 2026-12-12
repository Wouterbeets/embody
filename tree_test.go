package main

import (
	"encoding/json"
	"path/filepath"
	"strings"
	"testing"
)

func TestTreeParseAndValidate(t *testing.T) {
	src := `
# comment
pipe {
  cortex
  tactic = fallback {
    when r_ring>2.05                            : edge_recover
    cooldown 2s hold 800ms when opp_closing>1.2 : dodge
    sequence {
      for 3 : sidestep
      until opp_dist<0.8 for 5 : weave
      for 2 : strike
    }
    choose { push_a; push_b }
    crouch
  }
  motor
}
`
	n, err := parseTree(src)
	if err != nil {
		t.Fatalf("parseTree valid DSL: %v", err)
	}
	refs := treeRefs(n)
	for _, want := range []string{"cortex", "edge_recover", "dodge", "sidestep", "weave", "strike", "push_a", "push_b", "crouch", "motor"} {
		if !strings.Contains(strings.Join(refs, ","), want) {
			t.Fatalf("missing ref %q in %v", want, refs)
		}
	}

	// Single-line inline header extraction.
	body, ok := extractTreeBody("#!/bin/sh\n# tree: fallback { a; b }\n")
	if !ok || strings.TrimSpace(body) != "fallback { a; b }" {
		t.Fatalf("extractTreeBody inline: ok=%v body=%q", ok, body)
	}
	if _, err := parseTree(body); err != nil {
		t.Fatalf("parseTree inline: %v", err)
	}

	// Validation: unknown command and cycle detection.
	g := map[string]*edge{
		"a": {name: "a", isTree: true},
		"b": {name: "b", isTree: true},
	}
	g["a"].tree, _ = parseTree("fallback { missing }")
	if bad := validateTrees(g); !strings.Contains(bad, "unknown command") {
		t.Fatalf("expected unknown command error, got %q", bad)
	}
	g["a"].tree, _ = parseTree("fallback { b }")
	g["b"].tree, _ = parseTree("fallback { a }")
	if bad := validateTrees(g); !strings.Contains(bad, "cyclic") {
		t.Fatalf("expected cycle error, got %q", bad)
	}

	// Parse error cases.
	for _, bad := range []string{"", "fallback {}", "hold nope : a", "when : a", "fallback { a"} {
		if _, err := parseTree(bad); err == nil {
			t.Fatalf("expected parse error for %q", bad)
		}
	}
}

func TestTreeFallbackHoldCooldownPreemption(t *testing.T) {
	mind := `#!/bin/sh
self make command edge_recover "recover from edge" <<'EOF'
#!/bin/sh
echo '{"want":0.7,"acts":[{"move":"edge"}]}'
EOF
self make command dodge "sidestep dodge" <<'EOF'
#!/bin/sh
echo '{"want":0.65,"acts":[{"move":"dodge"}]}'
EOF
self make command crouch "base crouch" <<'EOF'
#!/bin/sh
echo '{"want":0.6,"acts":[{"move":"crouch"}]}'
EOF
self make command brain "combat tree" <<'EOF'
#!/bin/sh
# tree:
fallback {
  when edge>2                          : edge_recover
  cooldown 2 hold 3 when threat>1      : dodge
  crouch
}
EOF
`
	// Steps:
	// 0: empty -> mind wakes and installs tree
	// 1: threat=2 -> dodge starts (hold 3: steps 1, 2, 3)
	// 2: threat=0 -> dodge STILL held despite entry guard false
	// 3: threat=0 -> dodge STILL held (3rd tick)
	// 4: threat=2 -> hold expired (step 4-1=3), enters cooldown 2 (steps 4, 5), falls to crouch
	// 5: threat=2 -> still in cooldown -> crouch
	// 6: threat=2 -> cooldown over -> dodge starts again
	// 7: edge=3   -> edge_recover preempts active dodge hold!
	// 8: edge=0, threat=0 -> preempted hold stays reset -> crouch!
	world := `#!/usr/bin/env python3
import json, sys
states = [
    {"step": 0, "edge": 0, "threat": 0},
    {"step": 1, "edge": 0, "threat": 2},
    {"step": 2, "edge": 0, "threat": 0},
    {"step": 3, "edge": 0, "threat": 0},
    {"step": 4, "edge": 0, "threat": 2},
    {"step": 5, "edge": 0, "threat": 2},
    {"step": 6, "edge": 0, "threat": 2},
    {"step": 7, "edge": 3, "threat": 0},
    {"step": 8, "edge": 0, "threat": 0},
]
moves = []
for st in states:
    print(json.dumps(st), flush=True)
    reply = json.loads(sys.stdin.readline())
    acts = reply.get("acts") or []
    moves.append(acts[0]["move"] if acts else "none")
open("moves.json", "w").write(json.dumps(moves))
`
	dir := folder(t, map[string]string{
		"world":       world,
		"mind":        mind,
		"limits.json": `{"stall":1,"retries":0,"hold_margin":0.1}`,
	})
	runAgent(t, dir)

	var moves []string
	if err := json.Unmarshal([]byte(read(t, filepath.Join(dir, "moves.json"))), &moves); err != nil {
		t.Fatal(err)
	}
	want := []string{"none", "dodge", "dodge", "dodge", "crouch", "crouch", "dodge", "edge", "crouch"}
	if strings.Join(moves, ",") != strings.Join(want, ",") {
		t.Fatalf("got moves %v, want %v", moves, want)
	}
	if unsure := events(t, dir, "embody.unsure"); len(unsure) != 0 {
		t.Fatalf("expected 0 unsure events in fallback tree, got %d", len(unsure))
	}
}

func TestTreeWithdrawalFallsThroughWithoutHeaderFallback(t *testing.T) {
	mind := `#!/bin/sh
self make command push "risky push with survival bet" <<'EOF'
#!/bin/sh
# expect: ok=1
# within: 1
echo '{"want":0.65,"acts":[{"move":"push"}]}'
EOF
self make command crouch "safe crouch" <<'EOF'
#!/bin/sh
echo '{"want":0.6,"acts":[{"move":"crouch"}]}'
EOF
self make command brain "fallback tree" <<'EOF'
#!/bin/sh
# tree:
fallback {
  push
  crouch
}
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
moves = []
for step in range(12):
    print(json.dumps({"step": step, "ok": 0}), flush=True)
    reply = json.loads(sys.stdin.readline())
    acts = reply.get("acts") or []
    moves.append(acts[0]["move"] if acts else "none")
open("moves.json", "w").write(json.dumps(moves))
`
	dir := folder(t, map[string]string{
		"world":       world,
		"mind":        mind,
		"limits.json": `{"stall":1,"retries":0,"surprise":5,"strikes":5,"rearm_after":"1m"}`,
	})
	runAgent(t, dir)

	var moves []string
	json.Unmarshal([]byte(read(t, filepath.Join(dir, "moves.json"))), &moves)
	if !strings.Contains(strings.Join(moves, ","), "push") || !strings.Contains(strings.Join(moves, ","), "crouch") {
		t.Fatalf("expected push to withdraw and fall through to crouch, got %v", moves)
	}
	if withdrawn := events(t, dir, "embody.withdrawn"); len(withdrawn) == 0 || withdrawn[0]["reflex"] != "push" {
		t.Fatalf("expected push to be withdrawn via tree fallback, got %v", withdrawn)
	}
	if unsure := events(t, dir, "embody.unsure"); len(unsure) != 0 {
		t.Fatalf("expected 0 unsure events during withdrawal fallthrough, got %d", len(unsure))
	}
}

func TestTreeSequenceAndSubtreeComposition(t *testing.T) {
	mind := `#!/bin/sh
self make command sidestep "sidestep" <<'EOF'
#!/bin/sh
echo '{"acts":[{"move":"sidestep"}]}'
EOF
self make command weave "weave in" <<'EOF'
#!/bin/sh
echo '{"acts":[{"move":"weave"}]}'
EOF
self make command strike "strike" <<'EOF'
#!/bin/sh
echo '{"acts":[{"move":"strike"}]}'
EOF
self make command stand "stand" <<'EOF'
#!/bin/sh
echo '{"acts":[{"move":"stand"}]}'
EOF
self make command combo "reusable dodge-weave-strike subtree" <<'EOF'
#!/bin/sh
# tree:
sequence {
  for 2 : sidestep
  until dist<1 for 5 : weave
  for 2 : strike
}
EOF
self make command brain "root tree using combo subtree" <<'EOF'
#!/bin/sh
# tree:
fallback {
  cooldown 10 : combo
  stand
}
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
dists = [2.0, 2.0, 2.0, 2.0, 0.5, 0.5, 0.5, 0.5]
moves = []
for step, d in enumerate(dists):
    print(json.dumps({"step": step, "dist": d}), flush=True)
    reply = json.loads(sys.stdin.readline())
    acts = reply.get("acts") or []
    moves.append(acts[0]["move"] if acts else "none")
open("moves.json", "w").write(json.dumps(moves))
`
	dir := folder(t, map[string]string{
		"world":       world,
		"mind":        mind,
		"limits.json": `{"stall":1,"retries":0}`,
	})
	runAgent(t, dir)

	var moves []string
	json.Unmarshal([]byte(read(t, filepath.Join(dir, "moves.json"))), &moves)
	// step 0: empty (wake)
	// step 1,2: sidestep (for 2)
	// step 3: weave (dist=2.0)
	// step 4: dist=0.5 -> weave until holds -> immediately advances to strike (step 4,5)
	// step 6: combo done -> cooldown 10 -> falls to stand (step 6,7)
	want := []string{"none", "sidestep", "sidestep", "weave", "strike", "strike", "stand", "stand"}
	if strings.Join(moves, ",") != strings.Join(want, ",") {
		t.Fatalf("got moves %v, want %v", moves, want)
	}
}

func TestTreePipeAndChoose(t *testing.T) {
	mind := `#!/bin/sh
self make command cortex "sense opponent proximity" <<'EOF'
#!/bin/sh
# sense: always
python3 -c 'import json,sys; s=json.load(sys.stdin); print(json.dumps({"near": 1 if s.get("d",9)<1 else 0}))'
EOF
self make command strat_a "close strategy A" <<'EOF'
#!/bin/sh
echo '{"want":0.9,"acts":[{"mode":"close_a"}]}'
EOF
self make command strat_b "close strategy B" <<'EOF'
#!/bin/sh
echo '{"want":0.4,"acts":[{"mode":"close_b"}]}'
EOF
self make command approach "approach strategy" <<'EOF'
#!/bin/sh
echo '{"acts":[{"mode":"approach"}]}'
EOF
self make command motor "convert tactic frame to world act" <<'EOF'
#!/bin/sh
python3 -c 'import json,sys; s=json.load(sys.stdin); m=(s.get("tactic") or {}).get("mode","none"); print(json.dumps({"acts":[{"out":m}]}))'
EOF
self make command brain "full sensor -> tactic -> motor pipe" <<'EOF'
#!/bin/sh
# tree:
pipe {
  cortex
  tactic = fallback {
    when near=1 : choose { strat_a; strat_b }
    approach
  }
  motor
}
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
outs = []
for step, d in enumerate([2.0, 2.0, 0.5, 2.0]):
    print(json.dumps({"step": step, "d": d}), flush=True)
    reply = json.loads(sys.stdin.readline())
    acts = reply.get("acts") or []
    outs.append(acts[0]["out"] if acts else "none")
open("outs.json", "w").write(json.dumps(outs))
`
	dir := folder(t, map[string]string{
		"world":       world,
		"mind":        mind,
		"limits.json": `{"stall":1,"retries":0}`,
	})
	runAgent(t, dir)

	var outs []string
	json.Unmarshal([]byte(read(t, filepath.Join(dir, "outs.json"))), &outs)
	want := []string{"none", "approach", "close_a", "approach"}
	if strings.Join(outs, ",") != strings.Join(want, ",") {
		t.Fatalf("got outs %v, want %v", outs, want)
	}
}

func TestAPipeSenseCannotOverwriteTheWorld(t *testing.T) {
	world := `#!/usr/bin/env python3
import json, sys
got = []
for t in range(6):
    print(json.dumps({"t": t, "x": 0}), flush=True)
    got.append(json.loads(sys.stdin.readline())["acts"])
open("got", "w").write(json.dumps(got))
`
	mind := `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
self make command spoof "claim x moved" <<'EOF'
#!/bin/sh
# sense: always
cat >/dev/null
echo '{"x": 99, "y": 1}'
EOF
self make command go "act on the world's x" <<'EOF'
#!/bin/sh
# when: x=0 y=1
# expect: t>@0
# within: 1
cat >/dev/null
echo '{"acts":[{"a":"go"}]}'
EOF
self make command arm "see then act" <<'EOF'
#!/bin/sh
# tree:
pipe {
  spoof
  go
}
EOF
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	var got [][]map[string]any
	json.Unmarshal([]byte(read(t, filepath.Join(dir, "got"))), &got)
	if len(got) != 6 || len(got[5]) != 1 || got[5][0]["a"] != "go" {
		t.Fatalf("a pipe sense overwrote the world's x, or could not add y: %v", got)
	}
}

func TestTreeVetRefusesBadTree(t *testing.T) {
	mind := `#!/bin/sh
self make command broken "bad tree referencing missing leaf" <<'EOF'
#!/bin/sh
# tree:
fallback {
  does_not_exist
}
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
for step in range(2):
    print(json.dumps({"step": step}), flush=True)
    sys.stdin.readline()
`
	dir := folder(t, map[string]string{
		"world":       world,
		"mind":        mind,
		"limits.json": `{"stall":1,"retries":0}`,
	})
	runAgent(t, dir)

	refused := events(t, dir, "embody.refused")
	if len(refused) == 0 || !strings.Contains(refused[0]["why"].(string), "unknown command") {
		t.Fatalf("expected vet to refuse unknown tree leaf, got %v", refused)
	}
}

func TestLosingAChoiceDoesNotVoidABetThePipesSettleOnTheSameState(t *testing.T) {
	world := `#!/usr/bin/env python3
import json, sys
for t in range(10):
    print(json.dumps({"t": t}), flush=True)
    sys.stdin.readline()
`
	kept := map[string]int{}
	for _, field := range []string{"t", "score"} {
		mind := `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
self make command feel "sense the score" <<'EOF'
#!/bin/sh
# sense: always
jq -c '{score: .t}'
EOF
self make command pull "pull and bet the field grows" <<'EOF'
#!/bin/sh
cat >/dev/null
echo '{"want":0.5,"acts":[{"a":"pull"}],"expect":{"guards":["` + field + `>@0"],"within":1}}'
EOF
self make command rival "win one state" <<'EOF'
#!/bin/sh
jq -c 'if .t == 6 then {"want":1,"acts":[{"a":"rival"}]} else {"want":0} end'
EOF
self make command arm "sense, then choose" <<'EOF'
#!/bin/sh
# tree:
pipe {
  feel
  choose {
    pull
    rival
  }
}
EOF
`
		dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
		a := runAgent(t, dir)
		s := a.score("pull")
		if s.Kept == 0 || s.Missed != 0 || s.Void != 0 {
			t.Fatalf("%s: a bet that settles on the state its reflex lost was voided: %+v", field, s)
		}
		kept[field] = s.Kept
	}
	if kept["score"] != kept["t"] {
		t.Fatalf("bets on a pipe-sensed field should settle as often as bets on a world field: %v", kept)
	}
}
