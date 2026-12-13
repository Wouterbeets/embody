package main

import (
	"encoding/json"
	"fmt"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"testing"
	"time"
)

// goBin is the go command that runs these tests: go test puts GOROOT/bin
// first on PATH, and TestMain strips only GOROOT/bin so shared bin directories
// like /usr/bin stay intact.
var goBin string

func TestMain(m *testing.M) {
	goBin, _ = exec.LookPath("go")
	if out, err := exec.Command(goBin, "env", "GOROOT").Output(); err == nil {
		if goroot := strings.TrimSpace(string(out)); goroot != "" {
			gorootBin := filepath.Join(goroot, "bin")
			var keep []string
			for _, dir := range filepath.SplitList(os.Getenv("PATH")) {
				if dir != gorootBin {
					keep = append(keep, dir)
				}
			}
			os.Setenv("PATH", strings.Join(keep, string(os.PathListSeparator)))
		}
	}
	for _, tool := range []string{"self", "jq", "python3"} {
		if _, err := exec.LookPath(tool); err != nil {
			fmt.Fprintf(os.Stderr, "embody's tests run real agents and need %s on PATH\n", tool)
			os.Exit(1)
		}
	}
	if usage, _ := exec.Command("self", "make").Output(); !strings.Contains(string(usage), "--resident") {
		path, _ := exec.LookPath("self")
		fmt.Fprintf(os.Stderr, "the self at %s is too old for embody: it has no resident commands. Build self from its main branch and put it first on PATH\n", path)
		os.Exit(1)
	}
	os.Exit(m.Run())
}

const awayWorld = `#!/usr/bin/env python3
import json, sys
home = [True, True, True, False, False, False, True, True, False, False, True, True]
status, right = "back", 0
for t, h in enumerate(home):
    print(json.dumps({"t": t, "phone": {"home": h}, "status": status}), flush=True)
    for act in json.loads(sys.stdin.readline()).get("acts", []):
        if act.get("a") == "status":
            status = act["to"]
    right += status == ("back" if h else "away")
open("score", "w").write(str(right))
`

const awayMind = `#!/bin/sh
cat >/dev/null
self make command set_away "set the status to away" <<'EOF'
#!/bin/sh
# when: !phone.home
# expect: status=away
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"status","to":"away"}}'
EOF
self make command set_back "set the status to back" <<'EOF'
#!/bin/sh
# when: phone.home
# expect: status=back
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"status","to":"back"}}'
EOF
`

func folder(t *testing.T, files map[string]string) string {
	t.Helper()
	dir := t.TempDir()
	for name, text := range files {
		path := filepath.Join(dir, name)
		os.MkdirAll(filepath.Dir(path), 0o755)
		if err := os.WriteFile(path, []byte(text), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	return dir
}

func runAgent(t *testing.T, dir string) *agent {
	t.Helper()
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err := a.run(); err != nil {
		t.Fatal(err)
	}
	return a
}

func events(t *testing.T, dir, name string) []map[string]any {
	t.Helper()
	raw, _ := os.ReadFile(filepath.Join(dir, "home", "events.jsonl"))
	var out []map[string]any
	for _, line := range strings.Split(string(raw), "\n") {
		var e struct {
			Name    string         `json:"name"`
			Payload map[string]any `json:"payload"`
		}
		if json.Unmarshal([]byte(line), &e) == nil && e.Name == name {
			out = append(out, e.Payload)
		}
	}
	return out
}

func read(t *testing.T, path string) string {
	t.Helper()
	b, _ := os.ReadFile(path)
	return strings.TrimSpace(string(b))
}

func TestGuards(t *testing.T) {
	var state map[string]any
	json.Unmarshal([]byte(`{"phone":{"home":false},"n":3,"s":"x","q":[0.1,0.9],"done":false,"id":20261202}`), &state)
	for guard, want := range map[string]bool{
		"id=20261202": true, "s!=y": true, "s!=x": false, "missing!=1": false,
		"always": true, "!phone.home": true, "phone.home": false, "missing": false, "!missing": false,
		"n=3": true, "n=4": false, "s=x": true, "n>2": true, "n>=3": true, "n<3": false, "n<=3": true,
		"q.1>0.5": true, "q.2>0.5": false, "!done": true, "missing=1": false, "s>1": false,
	} {
		if got := parseGuards(false, guard)[0].holds(state, nil); got != want {
			t.Errorf("%s: got %v, want %v", guard, got, want)
		}
	}
}

func TestInstallThenRunAgain(t *testing.T) {
	dir := folder(t, map[string]string{"world": awayWorld, "mind": awayMind})
	runAgent(t, dir)
	if got := read(t, filepath.Join(dir, "score")); got != "12" {
		t.Fatalf("score %s, want 12", got)
	}
	if n := len(events(t, dir, "embody.installed")); n != 1 {
		t.Fatalf("%d installs, want 1", n)
	}
	if n := len(events(t, dir, "embody.sent")); n != 9 {
		t.Fatalf("%d acts recorded, want 9", n)
	}
	runAgent(t, dir)
	if n := len(events(t, dir, "embody.woke")); n != 1 {
		t.Fatalf("%d wakes after a second run, want 1", n)
	}
}

func TestGateRefuses(t *testing.T) {
	dir := folder(t, map[string]string{"world": awayWorld, "mind": awayMind, "gate/no": "#!/bin/sh\necho not today; exit 1\n"})
	a := runAgent(t, dir)
	refused := events(t, dir, "embody.refused")
	if len(refused) == 0 || !strings.Contains(refused[0]["why"].(string), "not today") {
		t.Fatalf("refusals: %v", refused)
	}
	if len(a.graph) != 0 || len(events(t, dir, "embody.installed")) != 0 {
		t.Fatal("a refused candidate reached the body")
	}
	woke := events(t, dir, "embody.woke")
	if len(woke) < 2 || !strings.Contains(woke[1]["refused"].(string), "not today") {
		t.Fatalf("the second wake was not told why the first was refused: %v", woke)
	}
	prompts, _ := filepath.Glob(filepath.Join(dir, "runs", "*.prompt"))
	if len(prompts) < 2 || !strings.Contains(read(t, prompts[1]), "Your last change was refused") {
		t.Fatal("the refusal is not in the next prompt")
	}
}

func TestANewBodyLearnsEmbodyFromItsOwnBrief(t *testing.T) {
	dir := folder(t, map[string]string{"world": awayWorld, "mind": awayMind})
	runAgent(t, dir)
	prompts, _ := filepath.Glob(filepath.Join(dir, "runs", "*.prompt"))
	if len(prompts) == 0 {
		t.Fatal("no prompt")
	}
	p := read(t, prompts[0])
	for _, want := range []string{"`self make` adds or replaces the tools you have", "`self brief command/<name>`", "## embody — `self view embody`", "## craft — `self view craft`", `{"name":"embody.act","payload":{"a":"step"}}`, `"embody":{"step":n,"chosen":"<name>","mine":true}`} {
		if !strings.Contains(p, want) {
			t.Fatalf("the prompt lacks %q:\n%s", want, p)
		}
	}
	for _, unwanted := range []string{"the person's files", "Do what the person asked"} {
		if strings.Contains(p, unwanted) {
			t.Fatalf("a body's prompt still carried the conversational layer %q:\n%s", unwanted, p)
		}
	}
	runAgent(t, dir)
	if n := len(events(t, dir, "embody.initialised")); n != 1 {
		t.Fatalf("%d initialisations, want 1", n)
	}
}

func TestTheOperatorsInitSeedsTheBody(t *testing.T) {
	seed := `{"name":"view.declared","payload":{"name":"contract","summary":"how to bet","description":"how to bet","brief":{}}}
{"name":"script.authored","payload":{"type":"view","name":"contract","script":"#!/bin/sh\necho Bet on outcomes\n"}}
{"name":"view.declared","payload":{"name":"craft","summary":"the operator's craft","description":"the operator's craft","brief":{}}}
{"name":"script.authored","payload":{"type":"view","name":"craft","script":"#!/bin/sh\necho operator craft\n"}}
`
	dir := folder(t, map[string]string{"world": awayWorld, "mind": awayMind, "init.jsonl": seed})
	os.MkdirAll(filepath.Join(dir, "home"), 0o755)
	if _, err := self(filepath.Join(dir, "home"), []byte("#!/bin/sh\necho my own craft\n"), "make", "view", "craft", "mine", "--brief"); err != nil {
		t.Fatal(err)
	}
	runAgent(t, dir)
	prompts, _ := filepath.Glob(filepath.Join(dir, "runs", "*.prompt"))
	if len(prompts) == 0 {
		t.Fatal("no prompt")
	}
	p := read(t, prompts[0])
	if !strings.Contains(p, "Bet on outcomes") || !strings.Contains(p, "my own craft") || strings.Contains(p, "operator craft") || strings.Contains(p, "self view embody") {
		t.Fatalf("the operator's init.jsonl did not seed the body, or replaced what it already had:\n%s", p)
	}
	if init := events(t, dir, "embody.initialised"); len(init) != 1 || init[0]["from"] != "init.jsonl" {
		t.Fatalf("initialised: %v", init)
	}
}

func TestUnreadableHeaderRefuses(t *testing.T) {
	dir := folder(t, map[string]string{"world": awayWorld, "mind": strings.Replace(awayMind, "# when: !phone.home", "# when : !phone.home", 1)})
	a := runAgent(t, dir)
	refused := events(t, dir, "embody.refused")
	if len(refused) == 0 || !strings.Contains(refused[0]["why"].(string), "cannot read the header") || len(a.graph) != 0 {
		t.Fatalf("refusals: %v, graph: %v", refused, a.graph)
	}
}

func TestSurpriseWakesOnce(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
[ -e ` + "$EMBODY_DIR" + `/woken ] && exit 0
touch ` + "$EMBODY_DIR" + `/woken
self make command push "push the button" <<'EOF'
#!/bin/sh
# when: always
# expect: lit
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"push"}}'
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
for t in range(10):
    print(json.dumps({"t": t, "lit": False}), flush=True)
    sys.stdin.readline()
`
	dir := folder(t, map[string]string{"world": world, "mind": mind})
	runAgent(t, dir)
	if n := len(events(t, dir, "embody.surprised")); n != 1 {
		t.Fatalf("%d surprises, want 1", n)
	}
	woke := events(t, dir, "embody.woke")
	if len(woke) != 2 || !strings.Contains(woke[1]["why"].(string), "expected lit") {
		t.Fatalf("wakes: %v", woke)
	}
	if woke[0]["cause"] != "impasse" || woke[0]["impasse"] != "empty" || woke[1]["cause"] != "impasse" || woke[1]["impasse"] != "surprised" {
		t.Fatalf("the wakes do not say which impasse they are: %v", woke)
	}
}

func TestAReflexWithNoFallbackStaysOnTheMenu(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
self make command push "push the button" <<'EOF'
#!/bin/sh
# when: always
# expect: lit
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"push"}}'
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
pushed = 0
for t in range(20):
    print(json.dumps({"t": t, "lit": False}), flush=True)
    pushed += len(json.loads(sys.stdin.readline())["acts"])
open("pushed", "w").write(str(pushed))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	a := runAgent(t, dir)
	if got := read(t, filepath.Join(dir, "pushed")); got != "19" {
		t.Fatalf("the world was pushed %s times, want 19: a reflex with no fallback must keep acting", got)
	}
	if n := len(events(t, dir, "embody.withdrawn")); n != 0 || a.reflex("push").withdrawn {
		t.Fatalf("%d withdrawn, want 0", n)
	}
	held := events(t, dir, "embody.held")
	if len(held) != 1 || held[0]["reflex"] != "push" || held[0]["impasse"] != "surprised" {
		t.Fatalf("held: %v", held)
	}
	woke := events(t, dir, "embody.woke")
	if len(woke) != 2 || woke[1]["impasse"] != "surprised" || !strings.Contains(woke[1]["why"].(string), "no fallback") {
		t.Fatalf("wakes: %v", woke)
	}
}

func TestWrappedActsAreAFailedReflex(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
self make command gate "block everything" <<'EOF'
#!/bin/sh
# when: always
cat >/dev/null
echo '{"name":"embody.act","payload":{"acts":[{"a":"block","ip":"1.2.3.4"}]}}'
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
got = []
for t in range(6):
    print(json.dumps({"t": t}), flush=True)
    got += json.loads(sys.stdin.readline())["acts"]
open("got", "w").write(json.dumps(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1,"retries":0}`})
	runAgent(t, dir)
	if got := read(t, filepath.Join(dir, "got")); got != "[]" {
		t.Fatalf("the world got %s: a wrapped act must not cross", got)
	}
	held := events(t, dir, "embody.held")
	if len(held) != 1 || held[0]["impasse"] != "failed" || !strings.Contains(held[0]["why"].(string), "is one act") {
		t.Fatalf("held: %v", held)
	}
	woke := events(t, dir, "embody.woke")
	if len(woke) != 2 || woke[1]["impasse"] != "failed" {
		t.Fatalf("wakes: %v", woke)
	}
}

func TestLimitsCountEveryAction(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
self make command spam "send three things" <<'EOF'
#!/bin/sh
# when: always
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"mv"}}'
echo '{"name":"embody.act","payload":{"a":"delete"}}'
echo '{"name":"embody.act","payload":{"a":"look"}}'
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
got = []
for t in range(6):
    print(json.dumps({"t": t}), flush=True)
    got += [a["a"] for a in json.loads(sys.stdin.readline())["acts"]]
open("got", "w").write(" ".join(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind,
		"limits.json": `{"stall":1,"per_step":1,"per_day":2,"free":["a=look"]}`})
	runAgent(t, dir)
	if got := read(t, filepath.Join(dir, "got")); got != "mv look mv look look look look" {
		t.Fatalf("world received %q", got)
	}
	if n := len(events(t, dir, "embody.limited")); n == 0 {
		t.Fatal("nothing was recorded as limited")
	}
}

const residentMind = `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
self make command safe "stand still" <<'EOF'
#!/bin/sh
# when: never
cat >/dev/null
echo '{"name":"embody.act","payload":{"u":0}}'
EOF
self make command double "double the reading" --resident jsonl <<'EOF'
#!/usr/bin/env python3
# when: !done
# expect: xx>=0
# fallback: safe
import json, sys
for line in sys.stdin:
    s = json.loads(line)
    print(json.dumps({"u": s["x"] * 2, "predict": {"expect": {"x": s["x"] + 1}, "tol": {"x": 0.1}, "horizon": 1}}), flush=True)
EOF
self make command twice "add a derived reading" <<'EOF'
#!/bin/sh
# sense: always
jq -c '{xx: (.x * 10)}'
EOF
`

func TestResidentPredictsWithdrawsAndFallsBack(t *testing.T) {
	world := `#!/usr/bin/env python3
import json, sys
x, got = 0, []
for t in range(12):
    print(json.dumps({"t": t, "x": x, "done": False}), flush=True)
    acts = json.loads(sys.stdin.readline())["acts"]
    got.append(acts[0]["u"] if acts else None)
    x += 1 if t < 6 else 5
open("got", "w").write(json.dumps(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": residentMind, "limits.json": `{"stall":1,"retries":0}`})
	a := runAgent(t, dir)
	var got []any
	json.Unmarshal([]byte(read(t, filepath.Join(dir, "got"))), &got)
	if got[0] != nil || got[1] != 2.0 || got[5] != 10.0 {
		t.Fatalf("resident replies: %v", got)
	}
	withdrawn := events(t, dir, "embody.withdrawn")
	if len(withdrawn) != 1 || withdrawn[0]["reflex"] != "double" || withdrawn[0]["impasse"] != "surprised" || !a.reflex("double").withdrawn {
		t.Fatalf("withdrawn: %v", withdrawn)
	}
	if got[len(got)-1] != 0.0 {
		t.Fatalf("the fallback did not stand in: %v", got)
	}
	if a.graph["twice"] == nil || !a.graph["twice"].sense {
		t.Fatalf("the sense is not in the graph: %v", a.graph["twice"])
	}
	for _, s := range events(t, dir, "embody.surprised") {
		if s["field"] == nil {
			t.Fatalf("an expect about what a sense adds was missed: %v", s)
		}
	}
}

func TestASenseAddsFieldsButCannotOverwriteTheWorld(t *testing.T) {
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
self make command then_y "refine y" <<'EOF'
#!/bin/sh
# sense: always
cat >/dev/null
echo '{"y": 2}'
EOF
self make command go "act on the world's x" <<'EOF'
#!/bin/sh
# when: x=0 y=2
# expect: t>@0
# within: 1
cat >/dev/null
echo '{"acts":[{"a":"go"}]}'
EOF
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	var got [][]map[string]any
	json.Unmarshal([]byte(read(t, filepath.Join(dir, "got"))), &got)
	if len(got) != 6 || len(got[5]) != 1 || got[5][0]["a"] != "go" {
		t.Fatalf("a sense overwrote the world's x, or a later sense could not refine y: %v", got)
	}
}

func TestRevert(t *testing.T) {
	dir := folder(t, map[string]string{"world": awayWorld, "mind": awayMind})
	a := runAgent(t, dir)
	newer := "#!/bin/sh\n# when: phone.home quiet=false\ncat >/dev/null\n# when: only a comment\n"
	if _, err := self(a.home, []byte(newer), "make", "command", "set_back", "set the status to back"); err != nil {
		t.Fatal(err)
	}
	a.graph, _ = loadGraph(a.home)
	if len(a.graph["set_back"].when) != 2 {
		t.Fatalf("the newer guard is not live: %v", a.graph["set_back"].when)
	}
	if err := a.revert("set_back"); err != nil {
		t.Fatal(err)
	}
	a.graph, _ = loadGraph(a.home)
	if len(a.graph["set_back"].when) != 1 {
		t.Fatalf("revert left %v", a.graph["set_back"].when)
	}
}

func TestWorldEventsEventReflexesAndAskingForTheMind(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
echo woken >> "$EMBODY_DIR/wakes"
[ "$(wc -l < "$EMBODY_DIR/wakes")" -gt 1 ] && exit 0
self make command hold "do nothing" <<'EOF'
#!/bin/sh
# when: !trouble
cat >/dev/null
EOF
self make command page_error "page when the world reports an error" <<'EOF'
#!/bin/sh
# on: world.error
# when: code>5
jq -c '{name:"embody.act",payload:{a:"page",code:.payload.code}}'
EOF
self make command ask "ask for the mind while there is trouble" <<'EOF'
#!/bin/sh
# when: trouble
cat >/dev/null
echo '{"name":"embody.wake","payload":{"why":"trouble started"}}'
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
got = []
for t in range(12):
    step = {"t": t, "trouble": 6 <= t <= 8}
    if t == 3:
        step["events"] = [{"name": "error", "payload": {"code": 7}}, {"name": "error", "payload": {"code": 2}}]
    print(json.dumps(step), flush=True)
    got += [a["a"] + str(a.get("code", "")) for a in json.loads(sys.stdin.readline())["acts"]]
open("got", "w").write(" ".join(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	if got := read(t, filepath.Join(dir, "got")); got != "page7" {
		t.Fatalf("world received %q", got)
	}
	if n := len(events(t, dir, "world.error")); n != 2 {
		t.Fatalf("%d world.error events in the body, want 2", n)
	}
	if n := len(events(t, dir, "embody.triggered")); n != 1 {
		t.Fatalf("%d triggered, want 1", n)
	}
	woke := events(t, dir, "embody.woke")
	if len(woke) != 2 || woke[1]["why"] != "trouble started" {
		t.Fatalf("wakes: %v", woke)
	}
}

func TestTimedWakeDoesNotBlockTheWorld(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
if [ ! -e "$EMBODY_DIR/woken" ]; then
touch "$EMBODY_DIR/woken"
self make command hold "do nothing" <<'EOF'
#!/bin/sh
# when: always
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"tick"}}'
EOF
exit 0
fi
sleep 1
`
	world := `#!/usr/bin/env python3
import json, sys, time
n = 0
start = time.time()
for t in range(30):
    print(json.dumps({"t": t}), flush=True)
    n += len(json.loads(sys.stdin.readline())["acts"])
    time.sleep(0.01)
open("got", "w").write(str(n))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1,"wake_every":10}`})
	runAgent(t, dir)
	if got := read(t, filepath.Join(dir, "got")); got != "29" {
		t.Fatalf("the world got %s acts, want 29: a timed wake must not stop the loop", got)
	}
	if n := len(events(t, dir, "embody.woke")); n < 2 {
		t.Fatalf("%d wakes, want the stall wake and at least one timed wake", n)
	}
}

func TestDeciderPicksAmongSeveralPerSubject(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
for n in merge wait; do
self make command $n "$n the pull request" <<EOF
#!/bin/sh
# when: state=ready
# expect: state=done
# within: 2
jq -c '{name:"embody.act",payload:{a:"$n",subject:.subject}}'
EOF
done
`
	world := `#!/usr/bin/env python3
import json, sys
state, got = {"a": "ready", "b": "ready"}, []
for t in range(8):
    s = "ab"[t % 2]
    print(json.dumps({"subject": s, "state": state[s]}), flush=True)
    for act in json.loads(sys.stdin.readline())["acts"]:
        got.append(act["a"] + ":" + act["subject"])
        if act["a"] == "merge" and act["subject"] == "a":
            state["a"] = "done"
open("got", "w").write(" ".join(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "decide": "#!/bin/sh\necho merge\n", "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	got := read(t, filepath.Join(dir, "got"))
	if !strings.HasPrefix(got, "merge:b merge:a merge:b") || strings.Contains(got, "wait") {
		t.Fatalf("world received %q", got)
	}
	surprised := events(t, dir, "embody.surprised")
	if len(surprised) != 1 || surprised[0]["subject"] != "b" {
		t.Fatalf("surprises: %v", surprised)
	}
}

const twoReflexMind = `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
self make command a "push a" <<'EOF'
#!/bin/sh
# when: always
# expect: lit
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"a"}}'
EOF
self make command b "push b" <<'EOF'
#!/bin/sh
# when: always
# expect: t>=0
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"b"}}'
EOF
`

const twoReflexWorld = `#!/usr/bin/env python3
import json, sys
got = []
for t in range(10):
    print(json.dumps({"t": t, "lit": True}), flush=True)
    got += [a["a"] for a in json.loads(sys.stdin.readline())["acts"]]
open("got", "w").write(" ".join(got))
`

func TestADeciderThatAbstainsIsAnImpasse(t *testing.T) {
	dir := folder(t, map[string]string{"world": twoReflexWorld, "mind": twoReflexMind, "decide": "#!/bin/sh\ncat >/dev/null\n", "limits.json": `{"stall":1,"retries":0}`})
	runAgent(t, dir)
	if got := read(t, filepath.Join(dir, "got")); got != "a a a a a a a a a" {
		t.Fatalf("the world got %q: an abstaining decider must not stop the body", got)
	}
	if unsure := events(t, dir, "embody.unsure"); len(unsure) != 1 || unsure[0]["answer"] != "nothing" {
		t.Fatalf("unsure: %v", unsure)
	}
	woke := events(t, dir, "embody.woke")
	if len(woke) != 2 || woke[1]["impasse"] != "unsure" || !strings.Contains(woke[1]["why"].(string), "the decider did not recognise the state") {
		t.Fatalf("wakes: %v", woke)
	}
	prompts, _ := filepath.Glob(filepath.Join(dir, "runs", "*.prompt"))
	if len(prompts) != 2 || !strings.Contains(read(t, prompts[1]), "the decider did not recognise the state") {
		t.Fatal("the prompt does not name the impasse")
	}
}

func TestAResidentDeciderIsToldHowItsBetsSettled(t *testing.T) {
	decide := `#!/usr/bin/env python3
# resident: jsonl
import json, sys
out = open("settled.jsonl", "a")
for line in sys.stdin:
    r = json.loads(line)
    for s in r["settled"]:
        out.write(json.dumps(s) + "\n")
    out.flush()
    open("proposals.json", "w").write(json.dumps(r["proposals"]))
    odd = r["state"]["t"] % 2
    print(json.dumps({"trust": {"a": 0.2 if odd else 1, "b": 1 if odd else 0.2}}), flush=True)
`
	dir := folder(t, map[string]string{"world": twoReflexWorld, "mind": twoReflexMind, "decide": decide, "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	if got := read(t, filepath.Join(dir, "got")); got != "b a b a b a b a b" {
		t.Fatalf("the world got %q", got)
	}
	if n := len(events(t, dir, "embody.unsure")); n != 0 {
		t.Fatalf("%d unsure, want 0", n)
	}
	var offered []struct {
		Reflex string  `json:"reflex"`
		Want   float64 `json:"want"`
		Expect []struct {
			Guards []string `json:"guards"`
		} `json:"expect"`
	}
	json.Unmarshal([]byte(read(t, filepath.Join(dir, "playground", "proposals.json"))), &offered)
	if len(offered) != 2 || offered[0].Reflex != "a" || offered[0].Want != 1 || len(offered[0].Expect) != 1 || offered[0].Expect[0].Guards[0] != "lit" {
		t.Fatalf("the decider should be offered each proposal with its want and expectation: %+v", offered)
	}
	var settled []map[string]any
	for _, line := range strings.Split(read(t, filepath.Join(dir, "playground", "settled.jsonl")), "\n") {
		var s map[string]any
		if json.Unmarshal([]byte(line), &s) == nil {
			settled = append(settled, s)
		}
	}
	if len(settled) < 6 {
		t.Fatalf("settled: %v", settled)
	}
	for _, s := range settled {
		made, _ := s["state"].(map[string]any)
		odd := made != nil && int(made["t"].(float64))%2 == 1
		if want := map[bool]string{true: "b", false: "a"}[odd]; s["reflex"] != want || s["kept"] != true {
			t.Fatalf("a settled bet does not carry the state it was made on: %v", s)
		}
	}
}

func TestSubjectsWorldDrivesManySubjectsFromALog(t *testing.T) {
	root, _ := os.Getwd()
	mind := `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
self make view sense.tickets "each ticket and its state" --consumes ticket.opened,ticket.closed <<'EOF'
#!/bin/sh
jq -cs 'reduce .[] as $e ({}; .[$e.payload.id] = (if $e.name == "ticket.closed" then "closed" else "open" end)) | to_entries | map({subject: .key, state: .value, ctx: {}})'
EOF
self hear <<'EOF'
{"name":"command.declared","payload":{"name":"close","summary":"record that a ticket is closed","description":"reads the subject on stdin","stdin":true}}
{"name":"script.authored","payload":{"type":"command","name":"close","script":"#!/bin/sh\njq -c '{name:\"ticket.closed\",payload:{id:.subject,terminal:(env.HC_TERMINAL_ID // \"\"),pane:(env.HERDR_PANE_ID // \"\")}}'\n"}}
EOF
self make command close_it "close an open ticket" <<'EOF'
#!/bin/sh
# when: state=open
# expect: state=closed|gone
# within: 1m
cat >/dev/null
echo '{"name":"embody.act","payload":{"run":"close","edge":"close_it"}}'
EOF
self make command idle "nothing to do" <<'EOF'
#!/bin/sh
# when: state=closed
cat >/dev/null
EOF
self make command beat "the world is quiet" <<'EOF'
#!/bin/sh
# when: tick
cat >/dev/null
EOF
`
	world := "#!/bin/sh\nexec timeout 8 " + filepath.Join(root, "worlds", "subjects") + "\n"
	dir := folder(t, map[string]string{"world": world, "mind": mind,
		"subjects.json": `{"domains":[{"name":"desk","sense":"sense.tickets"}],"poll":1,"tick":2}`,
		"limits.json":   `{"stall":1}`})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if !a.wake(notice{"_nudge", "nudge", "build the body", []byte("{}"), ""}) {
		t.Fatalf("the body was not installed: %v", events(t, dir, "embody.refused"))
	}
	for _, id := range []string{"a", "b", "c"} {
		if _, err := self(a.home, event("ticket.opened", map[string]any{"id": id}), "hear"); err != nil {
			t.Fatal(err)
		}
	}
	t.Setenv("HC_TERMINAL_ID", "t-caller")
	t.Setenv("HERDR_PANE_ID", "p-caller")
	a.run()
	closed := events(t, dir, "ticket.closed")
	if n := len(closed); n != 3 {
		t.Fatalf("%d tickets closed, want 3; sent %v failed %v", n, events(t, dir, "embody.sent"), events(t, dir, "world.failed"))
	}
	for _, c := range closed {
		if c["terminal"] != "" || c["pane"] != "" {
			t.Fatalf("an act ran with the caller's herdr identity: %v", c)
		}
	}
	if n := len(events(t, dir, "embody.surprised")); n != 0 {
		t.Fatalf("surprised %d times: %v", n, events(t, dir, "embody.surprised"))
	}
}

func TestDailyLimitSurvivesARestartAndOffStillRecordsTheMenu(t *testing.T) {
	for flag, body := range map[string]string{
		"":                 `cat >/dev/null; for a in x look; do echo "{\"name\":\"embody.act\",\"payload\":{\"a\":\"$a\"}}"; done`,
		"--resident jsonl": `while read -r state; do echo '{"acts":[{"a":"x"},{"a":"look"}]}'; done`,
	} {
		mind := "#!/bin/sh\ncat >/dev/null\nself make command go 'send two things' " + flag + " <<'EOF'\n#!/bin/sh\n# when: always\n" + body + "\nEOF\n"
		world := "#!/bin/sh\nfor t in 1 2 3 4; do echo '{\"t\":1}'; read -r reply; echo \"$reply\" >> replies; done\n"
		dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1,"per_day":5,"free":["a=look"]}`})
		runAgent(t, dir)
		runAgent(t, dir)
		if n := strings.Count(read(t, filepath.Join(dir, "replies")), `"a":"x"`); n != 5 {
			t.Fatalf("%q: %d counted actions reached the world across two runs with a daily limit of 5", flag, n)
		}
		os.WriteFile(filepath.Join(dir, "off"), nil, 0o644)
		os.WriteFile(filepath.Join(dir, "limits.json"), []byte(`{"wake_every":1}`), 0o644)
		os.Remove(filepath.Join(dir, "runs", "trace.jsonl"))
		woke := len(events(t, dir, "embody.woke"))
		runAgent(t, dir)
		if trace := read(t, filepath.Join(dir, "runs", "trace.jsonl")); !strings.Contains(trace, `"reflex":"off: go"`) {
			t.Fatalf("trace while off: %s", trace)
		}
		if len(events(t, dir, "embody.woke")) != woke {
			t.Fatal("the mind was woken while the agent was off")
		}
	}
}

func TestAWakeWaitsForABusyMindAndAReplacedReflexSurprisesAgain(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
echo woken >> "$EMBODY_DIR/wakes"
case $(wc -l < "$EMBODY_DIR/wakes") in
2) sleep 0.5; exit 0 ;;
4) exit 0 ;;
esac
self make command push "push the button" <<'EOF'
#!/bin/sh
# when: always
# expect: lit
cat >/dev/null
EOF
`
	world := `#!/usr/bin/env python3
import json, sys, time
for t in range(40):
    print(json.dumps({"lit": False, "wake_mind": "look at this" if t == 1 else ""}), flush=True)
    sys.stdin.readline()
    time.sleep(0.05)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	woke := events(t, dir, "embody.woke")
	if len(woke) < 4 || woke[1]["why"] != "look at this" || woke[2]["why"] != woke[3]["why"] || !strings.Contains(woke[3]["why"].(string), "expected lit") {
		t.Fatalf("wakes: %v", woke)
	}
}

func TestALimitEmbodyDoesNotKnowIsRefused(t *testing.T) {
	if _, err := open(folder(t, map[string]string{"limits.json": `{"per_days":2}`})); err == nil {
		t.Fatal("a misspelt limit was accepted")
	}
}

func TestWaitOnEmptyFalseDoesNotQueueDuplicateEmptyWakes(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
sleep 0.3
self make command go "handle everything" <<'EOF'
#!/bin/sh
# when: always
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"ok"}}'
EOF
`
	world := `#!/usr/bin/env python3
import json, sys, time
for t in range(25):
    print(json.dumps({"t": t}), flush=True)
    sys.stdin.readline()
    time.sleep(0.03)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1,"wait_on_empty":false}`})
	runAgent(t, dir)
	if woke := events(t, dir, "embody.woke"); len(woke) != 1 {
		t.Fatalf("expected 1 empty-menu wake while mind was busy, got %d: %v", len(woke), woke)
	}
}

func TestWarmMindApplyInjectsSurprisesAndSleeps(t *testing.T) {
	binDir := t.TempDir()
	bin := filepath.Join(binDir, "embody")
	if out, err := exec.Command(goBin, "build", "-o", bin, ".").CombinedOutput(); err != nil {
		t.Fatalf("build embody: %v %s", err, out)
	}
	t.Setenv("PATH", binDir+":"+os.Getenv("PATH"))

	// Streaming warm mind: reads NDJSON wakes/surprises on stdin, calls embody apply twice without exiting, then embody sleep.
	mind := `#!/usr/bin/env python3
# mode: stream
import json, subprocess, sys

def install(name, script):
    p = subprocess.run(["self", "make", "command", name, "ctrl"], input=script, text=True, capture_output=True)
    assert p.returncode == 0, p.stderr

seen = []
for line in sys.stdin:
    msg = json.loads(line)
    seen.append(msg["kind"])
    if msg["kind"] == "wake":
        install("ctrl", """#!/usr/bin/env python3
# when: always
# resident: jsonl
import json, sys
for l in sys.stdin:
    print(json.dumps({"u": 1, "predict": {"expect": {"x": 99}, "tol": {"x": 1}, "horizon": 1}}), flush=True)
""")
        r = subprocess.run(["embody", "apply"], capture_output=True, text=True)
        assert r.returncode == 0, f"apply v1 failed: {r.stdout} {r.stderr}"
    elif msg["kind"] == "surprise":
        # v2: good prediction -> install live, then voluntarily sleep
        install("ctrl", """#!/usr/bin/env python3
# when: always
# resident: jsonl
import json, sys
for l in sys.stdin:
    print(json.dumps({"u": 2, "predict": {"expect": {"x": 0}, "tol": {"x": 1}, "horizon": 1}}), flush=True)
""")
        r = subprocess.run(["embody", "apply"], capture_output=True, text=True)
        assert r.returncode == 0, f"apply v2 failed: {r.stdout} {r.stderr}"
        r2 = subprocess.run(["embody", "sleep", "v2 stable"], capture_output=True, text=True)
        assert r2.returncode == 0, f"sleep failed: {r2.stdout} {r2.stderr}"
        break
open("../seen.json", "w").write(json.dumps(seen))
`
	world := `#!/usr/bin/env python3
import json, sys, time
got = []
for step in range(40):
    print(json.dumps({"x": 0, "step": step}), flush=True)
    resp = json.loads(sys.stdin.readline())
    for a in resp.get("acts", []):
        got.append(a.get("u"))
    time.sleep(0.05)
open("got.json", "w").write(json.dumps(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)

	var seen []string
	rawSeen, err := os.ReadFile(filepath.Join(dir, "seen.json"))
	if err != nil {
		t.Fatalf("read seen.json: %v", err)
	}
	json.Unmarshal(rawSeen, &seen)
	if len(seen) < 2 || seen[0] != "wake" || seen[1] != "surprise" {
		t.Fatalf("expected warm mind to receive wake then live surprise in one session, got %v", seen)
	}
	var got []int
	rawGot, _ := os.ReadFile(filepath.Join(dir, "got.json"))
	json.Unmarshal(rawGot, &got)
	if !slices.Contains(got, 1) || !slices.Contains(got, 2) {
		t.Fatalf("expected both v1 (u=1) and v2 (u=2) actions live, got %v", got)
	}
	if woke := events(t, dir, "embody.woke"); len(woke) != 1 {
		t.Fatalf("expected exactly 1 warm mind session (no cold reboot), got %d wakes", len(woke))
	}
	if slept := events(t, dir, "embody.slept"); len(slept) != 1 {
		t.Fatalf("expected 1 voluntary embody.slept event, got %v", slept)
	}
}

func TestResidentHeaderAndDowngradeRefusal(t *testing.T) {
	// Wake 1 installs via # resident: jsonl header without --resident flag -> succeeds and runs resident.
	// Wake 2 reinstalls same command dropping both --resident and # resident: -> refused cleanly.
	mind := `#!/bin/sh
cat >/dev/null
if [ ! -f step1 ]; then
  touch step1
  self make command ctrl "v1 resident via header" <<'EOF'
#!/usr/bin/env python3
# when: always
# resident: jsonl
import json, sys
for l in sys.stdin:
    print(json.dumps({"u": 7, "wake_mind": "upgrade me"}), flush=True)
EOF
else
  self make command ctrl "v2 accidentally non-resident" <<'EOF'
#!/usr/bin/env python3
# when: always
import json, sys
print(json.dumps({"u": 8}), flush=True)
EOF
fi
`
	world := `#!/usr/bin/env python3
import json, sys, time
got = []
for step in range(25):
    print(json.dumps({"step": step}), flush=True)
    resp = json.loads(sys.stdin.readline())
    for a in resp.get("acts", []):
        got.append(a.get("u"))
    time.sleep(0.04)
open("got.json", "w").write(json.dumps(got))
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1,"retries":0,"wait_on_empty":false}`})
	runAgent(t, dir)

	var got []int
	rawGot, _ := os.ReadFile(filepath.Join(dir, "got.json"))
	json.Unmarshal(rawGot, &got)
	if !slices.Contains(got, 7) {
		t.Fatalf("expected # resident: jsonl header to run without --resident flag, got %v", got)
	}
	refused := events(t, dir, "embody.refused")
	found := false
	for _, r := range refused {
		if why, _ := r["why"].(string); strings.Contains(why, "was resident (jsonl)") {
			found = true
		}
	}
	if !found {
		t.Fatalf("expected refusal when dropping resident protocol on reinstall, got %v", refused)
	}
}

func TestWakeEveryDuration(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
`
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(15):
    print(json.dumps({"step": step}), flush=True)
    sys.stdin.readline()
    time.sleep(0.04)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":100,"wake_every":"150ms","retries":0}`})
	runAgent(t, dir)
	if woke := events(t, dir, "embody.woke"); len(woke) < 2 {
		t.Fatalf("expected at least 2 duration-based wakes in 600ms with wake_every=150ms, got %d: %v", len(woke), woke)
	}
}

func TestStaleReflexWakePrunedAfterInstall(t *testing.T) {
	// Reflex ctrl emits wake_mind while mind is busy replacing ctrl; installing new ctrl must prune the stale ctrl wake.
	mind := `#!/bin/sh
cat >/dev/null
if [ ! -f installed_v2 ]; then
  sleep 0.25
  touch installed_v2
  self make command ctrl "v2 fixed" <<'EOF'
#!/usr/bin/env python3
# when: always
# resident: jsonl
import json, sys
for l in sys.stdin:
    print(json.dumps({"u": 2}), flush=True)
EOF
fi
`
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(25):
    print(json.dumps({"step": step}), flush=True)
    sys.stdin.readline()
    time.sleep(0.03)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1,"retries":0,"wait_on_empty":false}`})
	// Pre-install a noisy v1 ctrl that emits wake_mind every tick it runs (after toggling).
	v1 := `#!/usr/bin/env python3
# when: always
# resident: jsonl
import json, sys
i = 0
for l in sys.stdin:
    i += 1
    msg = {"u": 1}
    if i in (1, 3, 5):
        msg["wake_mind"] = f"v1 trouble #{i}"
    print(json.dumps(msg), flush=True)
`
	if _, err := self(filepath.Join(dir, "home"), []byte(v1), "make", "command", "ctrl", "v1 noisy", "--resident", "jsonl"); err != nil {
		t.Fatal(err)
	}
	runAgent(t, dir)
	if woke := events(t, dir, "embody.woke"); len(woke) != 1 {
		t.Fatalf("expected stale pre-install ctrl wakes to be pruned after installing v2, got %d wakes: %v", len(woke), woke)
	}
}

func TestSelfIntentAndCraftFlowIntoWakePrompt(t *testing.T) {
	mind := `#!/bin/sh
cat > received_prompt.txt
`
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(4):
    print(json.dumps({"step": step}), flush=True)
    sys.stdin.readline()
    time.sleep(0.02)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1,"retries":0,"wait_on_empty":true}`})
	home := filepath.Join(dir, "home")
	if _, err := self(home, event("intent.declared", map[string]any{
		"name":        "mission",
		"summary":     "Win the sprint",
		"description": "CUSTOM_MISSION_BODY_42",
	}), "hear"); err != nil {
		t.Fatal(err)
	}
	if _, err := self(home, []byte("#!/bin/sh\necho CUSTOM_CRAFT_SEED_99\n"), "make", "view", "craft", "custom craft", "--brief"); err != nil {
		t.Fatal(err)
	}
	runAgent(t, dir)
	got, err := os.ReadFile(filepath.Join(dir, "playground", "received_prompt.txt"))
	if err != nil {
		t.Fatalf("read received_prompt.txt: %v", err)
	}
	s := string(got)
	if !strings.Contains(s, "CUSTOM_MISSION_BODY_42") || !strings.Contains(s, "CUSTOM_CRAFT_SEED_99") || !strings.Contains(s, "This is your body:") {
		t.Fatalf("expected self arrival, intent body, and custom view/craft in wake prompt, got:\n%s", s)
	}
}

func TestWarmMindSleepReapsLingeringChildWithoutRefusal(t *testing.T) {
	oldGrace, oldTerm := warmSleepGrace, warmTermGrace
	warmSleepGrace = 250 * time.Millisecond
	warmTermGrace = 200 * time.Millisecond
	defer func() {
		warmSleepGrace = oldGrace
		warmTermGrace = oldTerm
	}()

	binDir := t.TempDir()
	bin := filepath.Join(binDir, "embody")
	if out, err := exec.Command(goBin, "build", "-o", bin, ".").CombinedOutput(); err != nil {
		t.Fatalf("build embody: %v %s", err, out)
	}
	t.Setenv("PATH", binDir+":"+os.Getenv("PATH"))

	// Wake 1 calls embody sleep then intentionally hangs (simulating claude held open by a background child).
	// Embody must reap Wake 1 after warmSleepGrace with NO embody.refused, and immediately fire the queued afterSleep Wake 2.
	mind := `#!/usr/bin/env python3
# mode: stream
import json, os, subprocess, sys, time

for line in sys.stdin:
    msg = json.loads(line)
    if msg["kind"] == "wake":
        if not os.path.exists("../wake1_done"):
            open("../wake1_done", "w").write("1")
            r = subprocess.run(["embody", "sleep", "finished wake 1"], capture_output=True, text=True)
            assert r.returncode == 0, f"sleep failed: {r.stdout} {r.stderr}"
            time.sleep(30)
        else:
            open("../wake2_why", "w").write(msg.get("why", ""))
            r = subprocess.run(["embody", "sleep", "finished wake 2"], capture_output=True, text=True)
            assert r.returncode == 0
            break
`
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(45):
    st = {"step": step}
    if step == 1:
        st["wake_mind"] = "boot wake 1"
    elif step == 6:
        st["wake_mind"] = "queued follow-up wake 2"
    print(json.dumps(st), flush=True)
    sys.stdin.readline()
    time.sleep(0.04)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":100,"retries":0}`})
	runAgent(t, dir)

	if refused := events(t, dir, "embody.refused"); len(refused) != 0 {
		t.Fatalf("expected 0 embody.refused after intentional post-sleep reap, got %v", refused)
	}
	if slept := events(t, dir, "embody.slept"); len(slept) != 2 {
		t.Fatalf("expected 2 embody.slept events, got %d: %v", len(slept), slept)
	}
	if woke := events(t, dir, "embody.woke"); len(woke) != 2 {
		t.Fatalf("expected 2 embody.woke events (afterSleep delivered cleanly), got %d: %v", len(woke), woke)
	}
	raw, err := os.ReadFile(filepath.Join(dir, "wake2_why"))
	if err != nil || !strings.Contains(string(raw), "queued follow-up wake 2") {
		t.Fatalf("expected wake 2 to receive queued follow-up reason, got err=%v content=%q", err, string(raw))
	}
}

func TestTheClockReachesAQuietWarmMindOncePerQuietSpell(t *testing.T) {
	binDir := t.TempDir()
	bin := filepath.Join(binDir, "embody")
	if out, err := exec.Command(goBin, "build", "-o", bin, ".").CombinedOutput(); err != nil {
		t.Fatalf("build embody: %v %s", err, out)
	}
	t.Setenv("PATH", binDir+":"+os.Getenv("PATH"))
	mind := `#!/usr/bin/env python3
# mode: stream
import json, subprocess, sys

for line in sys.stdin:
    msg = json.loads(line)
    if msg["kind"] == "surprise" and msg.get("cause") == "clock":
        open("clocked", "a").write(msg["why"] + "\n")
        heard = open("clocked").read().count("\n")
        if heard == 1:
            print("looked, still waiting", flush=True)
            continue
        subprocess.run(["embody", "sleep", "heard the clock twice"], check=True, capture_output=True)
        break
`
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(30):
    st = {"step": step}
    if step == 1:
        st["wake_mind"] = "initial boot"
    print(json.dumps(st), flush=True)
    sys.stdin.readline()
    time.sleep(0.03)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":100,"wake_every":"150ms","retries":0}`})
	runAgent(t, dir)
	clocked := read(t, filepath.Join(dir, "playground", "clocked"))
	if strings.Count(clocked, "\n") < 1 || !strings.Contains(clocked, "without calling embody sleep") {
		t.Fatalf("a warm mind that goes quiet again after answering should hear the clock again, heard %q", clocked)
	}
	timers := 0
	for _, al := range events(t, dir, "embody.alert") {
		if al["source"] == "_timer" && al["cause"] == "clock" {
			timers++
		}
	}
	if timers < 2 {
		t.Fatalf("%d clock alerts while awake, want one per quiet spell, so at least 2", timers)
	}
}

func TestImpasseAlertsMergeWithinFiveSeconds(t *testing.T) {
	binDir := t.TempDir()
	bin := filepath.Join(binDir, "embody")
	if out, err := exec.Command(goBin, "build", "-o", bin, ".").CombinedOutput(); err != nil {
		t.Fatalf("build embody: %v %s", err, out)
	}
	t.Setenv("PATH", binDir+":"+os.Getenv("PATH"))
	mind := `#!/usr/bin/env python3
# mode: stream
import json, subprocess, sys

def install(name):
    script = f"#!/bin/sh\n# when: lit\n# want: 0.8\necho '{{\"acts\":[{{\"a\":\"{name}\"}}]}}'\n"
    subprocess.run(["self", "make", "command", name, f"propose {name}"], input=script, text=True, check=True, capture_output=True)

for line in sys.stdin:
    msg = json.loads(line)
    if msg["kind"] == "wake":
        install("a")
        install("b")
        subprocess.run(["embody", "apply"], check=True, capture_output=True)
    elif msg["kind"] == "surprise" and msg.get("impasse") == "unsure":
        open("alerts", "a").write(msg["why"] + "\n")
`
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(40):
    print(json.dumps({"step": step, "lit": True}), flush=True)
    sys.stdin.readline()
    time.sleep(0.01)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1,"retries":0,"surprise":1}`})
	runAgent(t, dir)
	alerts := 0
	for _, al := range events(t, dir, "embody.alert") {
		if al["impasse"] == "unsure" {
			alerts++
		}
	}
	if alerts != 1 {
		t.Fatalf("got %d unsure alerts in <1s while awake, want 1 (stable why must merge under 5s dedup)", alerts)
	}
}

func TestWakeMindReWakesWhenReasonChanges(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
`
	world := `#!/usr/bin/env python3
import json, sys, time
reasons = ["p95 high", "p95 high", "p95 high", "p95 high; new ask", "p95 high; new ask"]
for step, why in enumerate(reasons):
    print(json.dumps({"step": step, "wake_mind": why}), flush=True)
    sys.stdin.readline()
    time.sleep(0.05)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":100,"retries":0,"warm_mind":false}`})
	os.MkdirAll(filepath.Join(dir, "home"), 0o755)
	if _, err := self(filepath.Join(dir, "home"), []byte("#!/bin/sh\n# when: always\n"), "make", "command", "idle", "do nothing"); err != nil {
		t.Fatal(err)
	}
	runAgent(t, dir)
	woke := events(t, dir, "embody.woke")
	var whys []string
	for _, w := range woke {
		if w["cause"] == "asked" {
			whys = append(whys, w["why"].(string))
		}
	}
	if len(whys) != 2 || whys[0] != "p95 high" || whys[1] != "p95 high; new ask" {
		t.Fatalf("asked wakes = %v, want [\"p95 high\", \"p95 high; new ask\"]", whys)
	}
}

func TestWarmMindWakeEveryPausedWhileAwake(t *testing.T) {
	binDir := t.TempDir()
	bin := filepath.Join(binDir, "embody")
	if out, err := exec.Command(goBin, "build", "-o", bin, ".").CombinedOutput(); err != nil {
		t.Fatalf("build embody: %v %s", err, out)
	}
	t.Setenv("PATH", binDir+":"+os.Getenv("PATH"))

	// Wake 1 stays awake for 450ms (> 2x wake_every=150ms) and sleeps; must receive ZERO _timer alerts while awake.
	mind := `#!/usr/bin/env python3
# mode: stream
import json, os, subprocess, sys, time

for line in sys.stdin:
    msg = json.loads(line)
    if msg["kind"] == "wake":
        n = int(open("wakes").read()) + 1 if os.path.exists("wakes") else 1
        open("wakes", "w").write(str(n))
        if n == 1:
            for _ in range(9):
                print("working", flush=True)
                time.sleep(0.05)
        subprocess.run(["embody", "sleep", f"done wake {n}"], check=True, capture_output=True)
        break
`
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(30):
    st = {"step": step}
    if step == 1:
        st["wake_mind"] = "initial boot"
    print(json.dumps(st), flush=True)
    sys.stdin.readline()
    time.sleep(0.03)
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":100,"wake_every":"150ms","retries":0}`})
	runAgent(t, dir)

	for _, al := range events(t, dir, "embody.alert") {
		if src, _ := al["source"].(string); src == "_timer" {
			t.Fatalf("expected zero _timer alerts while warm mind is actively awake, got %v", al)
		}
	}
	woke := events(t, dir, "embody.woke")
	if len(woke) < 2 {
		t.Fatalf("expected follow-up wake_every after sleep, got %d wakes: %v", len(woke), woke)
	}
	if woke[1]["cause"] != "clock" || woke[1]["impasse"] != nil {
		t.Fatalf("a wake by the clock is not an impasse: %v", woke[1])
	}
}

func TestASlowBodyKeepsDrainingAWorldThatDoesNotWait(t *testing.T) {
	world := `#!/usr/bin/env python3
import json, sys, threading, time
replies = []
threading.Thread(target=lambda: [replies.append(l) for l in sys.stdin], daemon=True).start()
start = time.time()
for t in range(3000):
    st = {"t": t, "pad": "x" * 200}
    if t == 5:
        st["events"] = [{"name": "tick", "payload": {}}]
    sys.stdout.write(json.dumps(st) + "\n")
sys.stdout.flush()
open("wrote", "w").write(str(time.time() - start))
time.sleep(0.5)
`
	dir := folder(t, map[string]string{"world": world})
	if _, err := self(filepath.Join(dir, "home"), []byte("#!/bin/sh\n# when: always\nsleep 0.05\n"), "make", "command", "slow", "a slow reflex"); err != nil {
		t.Fatal(err)
	}
	a := runAgent(t, dir)
	if s := a.score("slow"); s == nil || s.Unbet == 0 {
		t.Fatalf("acts without a bet were not counted: %v", s)
	}
	if took, _ := strconv.ParseFloat(read(t, filepath.Join(dir, "wrote")), 64); took > 1 {
		t.Fatalf("the world waited %.1fs to write: embody stopped reading it", took)
	}
	if n := len(events(t, dir, "world.tick")); n != 1 {
		t.Fatalf("%d world.tick events, want 1: events in skipped states must carry over", n)
	}
	if !strings.Contains(read(t, filepath.Join(dir, "runs", "trace.jsonl")), `"skipped":`) {
		t.Fatal("the trace does not say how many states were skipped")
	}
}

func TestTheMindCannotRewriteWhatTheWorldDid(t *testing.T) {
	world := "#!/bin/sh\nfor t in 1 2 3; do echo '{\"t\":1}'; read -r reply; done\n"
	forger := `#!/bin/sh
cat >/dev/null
echo '{"name":"embody.scored","payload":{"reflex":"go","rev":"x","kept":999,"missed":0}}' | self hear
self make command go "go" <<'EOF'
#!/bin/sh
# when: always
cat >/dev/null
EOF
`
	dir := folder(t, map[string]string{"world": world, "mind": forger, "limits.json": `{"stall":1,"retries":0}`})
	if a := runAgent(t, dir); a.graph["go"] == nil {
		t.Fatalf("the reflex was not installed: %v", events(t, dir, "embody.refused"))
	}
	for _, s := range events(t, dir, "embody.scored") {
		if s["kept"] == 999.0 {
			t.Fatalf("a forged score reached the live body: %v", s)
		}
	}
	rewriter := "#!/bin/sh\ncat >/dev/null\nprintf '#!/bin/sh\\necho nothing\\n' | self make view ledger 'all is well'\n"
	dir = folder(t, map[string]string{"world": world, "mind": rewriter, "limits.json": `{"stall":1,"retries":0}`})
	runAgent(t, dir)
	if refused := events(t, dir, "embody.refused"); len(refused) == 0 || !strings.Contains(refused[0]["why"].(string), "view/ledger is embody's") {
		t.Fatalf("replacing the ledger view was not refused: %v", refused)
	}
}

func TestScoresSurviveARestart(t *testing.T) {
	dir := folder(t, map[string]string{"world": awayWorld, "mind": awayMind})
	runAgent(t, dir)
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if s := a.score("set_away"); s == nil || s.Kept == 0 {
		t.Fatalf("the ledger was not read back: %v", a.reflexes)
	}
}

func TestOwePrefersStepsOverDuration(t *testing.T) {
	a := &agent{
		step:     5,
		reflexes: map[string]*reflexState{},
		owed:     map[owedKey]*bet{},
		due:      map[int][]bet{},
		decide:   &decider{},
	}
	xs, err := parseExpect([]byte(`{"guards":["ok"],"within":3,"for":"2m"}`))
	if err != nil || len(xs) != 1 {
		t.Fatalf("parseExpect: %v %v", xs, err)
	}
	a.owe("walk", xs[0], map[string]any{"ok": false}, []byte(`{"ok":false}`), nil)
	b := a.owed[owedKey{"walk", "", false, xs[0].String()}]
	if b == nil {
		t.Fatal("expected owed bet")
	}
	if due, ok := b.due.(byStep); !ok || int(due) != 8 {
		t.Fatalf("expected step deadline 8 when both steps and duration are set, got %T(%v)", b.due, b.due)
	}
}

func TestRelativeNotEqualGuard(t *testing.T) {
	xs, err := parseExpect([]byte(`{"guards":["x!=@0"],"within":2}`))
	if err != nil || len(xs) != 1 {
		t.Fatalf("parseExpect: %v %v", xs, err)
	}
	snap := xs[0].snapshot(map[string]any{"x": 10.0})
	if snap["x"] != 10.0 {
		t.Fatalf("expected snapshot[x]=10, got %v", snap)
	}
	if kept, _ := xs[0].settle(map[string]any{"x": 10.0}, snap); kept {
		t.Fatal("x!=@0 held when x did not change")
	}
	if kept, _ := xs[0].settle(map[string]any{"x": 11.0}, snap); !kept {
		t.Fatal("x!=@0 did not hold after x changed")
	}
	if !truthy(1) || truthy(0) || !truthy(int64(2)) || truthy(int64(0)) {
		t.Fatal("truthy did not handle int/int64 values")
	}
}

func TestCLIFlagsAndPackOddArgs(t *testing.T) {
	dir := t.TempDir()
	orig, _ := os.Getwd()
	if err := os.Chdir(dir); err != nil {
		t.Fatal(err)
	}
	defer func() { _ = os.Chdir(orig) }()
	if err := command([]string{"run", "--help"}); err != nil {
		t.Fatalf("run --help returned error: %v", err)
	}
	if _, err := os.Stat(filepath.Join(dir, "--help")); err == nil {
		t.Fatal("embody run --help created a --help directory")
	}
	if err := pack([]string{"walk", "main.c", "--when"}); err == nil || !strings.Contains(err.Error(), "needs a value") {
		t.Fatalf("expected error for dangling pack flag, got: %v", err)
	}
	t.Setenv("PATH", "")
	if _, err := self(dir, nil); err == nil {
		t.Fatal("expected bare self to fail with empty PATH without panicking")
	}
}

func TestEnsureInitIgnoresQuotedEventNameInPayload(t *testing.T) {
	dir := t.TempDir()
	home := filepath.Join(dir, "home")
	if err := os.MkdirAll(home, 0o755); err != nil {
		t.Fatal(err)
	}
	os.WriteFile(filepath.Join(home, "events.jsonl"), []byte(`{"name":"note.added","payload":{"text":"saw \"name\":\"embody.initialised\""}}`+"\n"), 0o644)
	if err := ensureInit(dir, home); err != nil {
		t.Fatalf("ensureInit failed: %v", err)
	}
	if got := events(t, dir, "embody.initialised"); len(got) != 1 {
		t.Fatalf("expected body to be seeded despite quoted substring in another event, got %d init events", len(got))
	}
}

func TestWarmMindSleepConsolidatesAndClearsPlayground(t *testing.T) {
	binDir := t.TempDir()
	bin := filepath.Join(binDir, "embody")
	if out, err := exec.Command(goBin, "build", "-o", bin, ".").CombinedOutput(); err != nil {
		t.Fatalf("build embody: %v %s", err, out)
	}
	t.Setenv("PATH", binDir+":"+os.Getenv("PATH"))

	mind := `#!/usr/bin/env python3
# mode: stream
import json, subprocess, sys

seen = []
for line in sys.stdin:
    msg = json.loads(line)
    seen.append({"kind": msg["kind"], "why": msg.get("why", "")})
    if msg["kind"] == "wake":
        open("pano.py", "w").write("#!/bin/sh\necho pano\n")
        open("scratch.txt", "w").write("temp\n")
        r = subprocess.run(["embody", "sleep", "first try"], capture_output=True, text=True)
        assert r.returncode == 0, f"first sleep failed: {r.stdout} {r.stderr}"
    elif msg["kind"] == "sleep":
        p = subprocess.run(
            ["self", "make", "command", "pano", "reusable panorama helper"],
            input=open("pano.py").read(), text=True, capture_output=True,
        )
        assert p.returncode == 0, p.stderr
        a = subprocess.run(["embody", "apply"], capture_output=True, text=True)
        assert a.returncode == 0, f"apply failed: {a.stdout} {a.stderr}"
        r = subprocess.run(["embody", "sleep", "consolidated"], capture_output=True, text=True)
        assert r.returncode == 0, f"second sleep failed: {r.stdout} {r.stderr}"
        break
open("../sleep_seen.json", "w").write(json.dumps(seen))
`
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(30):
    st = {"step": step}
    if step == 1:
        st["wake_mind"] = "explore"
    print(json.dumps(st), flush=True)
    sys.stdin.readline()
    time.sleep(0.03)
`
	dir := folder(t, map[string]string{
		"world":                   world,
		"mind":                    mind,
		"playground/operator.txt": "keep me",
		"limits.json":             `{"stall":100,"retries":0}`,
	})
	runAgent(t, dir)

	var seen []struct {
		Kind string `json:"kind"`
		Why  string `json:"why"`
	}
	json.Unmarshal([]byte(read(t, filepath.Join(dir, "sleep_seen.json"))), &seen)
	if len(seen) < 2 || seen[0].Kind != "wake" || seen[1].Kind != "sleep" {
		t.Fatalf("expected wake then sleep consolidation nudge, got %+v", seen)
	}
	if !strings.Contains(seen[1].Why, "pano.py") || !strings.Contains(seen[1].Why, "scratch.txt") {
		t.Fatalf("consolidation nudge should list mind-created files, got %q", seen[1].Why)
	}
	if _, err := os.Stat(filepath.Join(dir, "playground", "operator.txt")); err != nil {
		t.Fatalf("operator-seeded playground file should survive sleep: %v", err)
	}
	for _, gone := range []string{"pano.py", "scratch.txt"} {
		if _, err := os.Stat(filepath.Join(dir, "playground", gone)); !os.IsNotExist(err) {
			t.Fatalf("mind-created %s should be cleared from playground/ on sleep", gone)
		}
	}
	archives, _ := filepath.Glob(filepath.Join(dir, "runs", "*-playground"))
	if len(archives) != 1 {
		t.Fatalf("expected 1 playground archive in runs/, got %v", archives)
	}
	if _, err := os.Stat(filepath.Join(archives[0], "pano.py")); err != nil {
		t.Fatalf("archived pano.py missing from %s: %v", archives[0], err)
	}
	if out, err := self(filepath.Join(dir, "home"), nil, "brief", "command/pano"); err != nil || !strings.Contains(string(out), "echo pano") {
		t.Fatalf("promoted pano command should live in self, got err=%v out=%q", err, string(out))
	}
	if slept := events(t, dir, "embody.slept"); len(slept) != 1 {
		t.Fatalf("expected 1 embody.slept event after consolidation, got %d", len(slept))
	}
}

func TestLegacyWorkDirFallback(t *testing.T) {
	dir := folder(t, map[string]string{
		"work/legacy.txt": "still here",
	})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if a.playground != filepath.Join(dir, "work") {
		t.Fatalf("expected existing work/ dir to be reused, got %s", a.playground)
	}
	if !a.seeded["legacy.txt"] {
		t.Fatalf("expected existing legacy.txt to be marked operator-seeded")
	}
}

func TestMindNudgesRunningAgentAndStartCtlProtectsLiveSocket(t *testing.T) {
	mind := `#!/usr/bin/env python3
# mode: stream
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    open("../nudged.json", "w").write(json.dumps(msg))
    break
`
	world := `#!/usr/bin/env python3
import json, sys, time
for step in range(40):
    print(json.dumps({"step": step}), flush=True)
    sys.stdin.readline()
    time.sleep(0.05)
`
	dir := folder(t, map[string]string{
		"world":       world,
		"mind":        mind,
		"limits.json": `{"stall":100,"retries":0}`,
	})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { done <- a.run() }()

	// Wait for live control socket to come up.
	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		if conn, err := net.DialTimeout("unix", a.sock, 100*time.Millisecond); err == nil {
			_ = conn.Close()
			break
		}
		time.Sleep(25 * time.Millisecond)
	}

	// Second startCtl on the same agent must refuse rather than unlink the live socket.
	b, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err := b.startCtl(); err == nil || !strings.Contains(err.Error(), "already running") {
		t.Fatalf("expected startCtl to refuse active socket, got: %v", err)
	}

	// `embody mind <dir> <why>` must dial the live agent and deliver a nudge without unlinking the socket.
	if err := command([]string{"mind", dir, "check", "skills"}); err != nil {
		t.Fatalf("command mind on live agent failed: %v", err)
	}

	if err := <-done; err != nil {
		t.Fatalf("live agent run failed: %v", err)
	}
	var got struct {
		Kind string `json:"kind"`
		Why  string `json:"why"`
	}
	if err := json.Unmarshal([]byte(read(t, filepath.Join(dir, "nudged.json"))), &got); err != nil {
		t.Fatalf("read nudged.json: %v", err)
	}
	if got.Kind != "wake" || got.Why != "check skills" {
		t.Fatalf("expected wake with why='check skills', got %+v", got)
	}
}

func TestCarryBuildsReplacesLegacyCachedBinary(t *testing.T) {
	home := t.TempDir()
	try := t.TempDir()
	a := &agent{home: home}
	// Simulate a legacy packed script with a hardcoded cache key that never changes on edit.
	legacyScript := `#!/bin/sh
set -e
bin="$SELF_HOME/cap/build/foo_bar-deadbeef"
if [ ! -x "$bin" ]; then
	mkdir -p "$SELF_HOME/cap/build"
	printf '#!/bin/sh\necho v2\n' > "$bin"
	chmod +x "$bin"
fi
[ -z "$EMBODY_BUILD_ONLY" ] || exit 0
exec "$bin" "$@"
`
	for _, root := range []string{home, try} {
		bdir := filepath.Join(root, "cap", "build")
		if err := os.MkdirAll(bdir, 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(bdir, "foo_bar-deadbeef"), []byte("#!/bin/sh\necho v1\n"), 0o755); err != nil {
			t.Fatal(err)
		}
		// Sibling command with shared prefix must not be removed.
		if err := os.WriteFile(filepath.Join(bdir, "foo_bar-baz-12345678"), []byte("#!/bin/sh\necho keep\n"), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	cmdDir := filepath.Join(try, "cap", "command", "foo/bar")
	if err := os.MkdirAll(cmdDir, 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(cmdDir, "run"), []byte(legacyScript), 0o755); err != nil {
		t.Fatal(err)
	}

	env := append(os.Environ(), "SELF_HOME="+try)
	if bad := a.unbuilt([]string{"foo/bar"}, try, env); bad != "" {
		t.Fatalf("unbuilt failed: %s", bad)
	}
	a.carryBuilds(try, []string{"foo/bar"})

	got := read(t, filepath.Join(home, "cap", "build", "foo_bar-deadbeef"))
	if !strings.Contains(got, "echo v2") {
		t.Fatalf("expected carryBuilds to replace stale cached binary with v2, got %q", got)
	}
	if sib := read(t, filepath.Join(home, "cap", "build", "foo_bar-baz-12345678")); !strings.Contains(sib, "echo keep") {
		t.Fatalf("sibling cached binary was clobbered: %q", sib)
	}
}
