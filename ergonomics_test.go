package main

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/wouterbeets/embody/resident"
)

func TestRawStateIsOneWorldRecord(t *testing.T) {
	a := agent{lastState: []byte("{\n  \"x\": 9007199254740993\n}\n"), lastPostState: []byte(`{"slot":1}`)}
	if got := a.inspectState("raw", 0); !got.OK || got.Message != `{"x":9007199254740993}` {
		t.Fatal(got)
	}
	if got := a.inspectState("", 0); !got.OK || got.Message != "{\n  \"slot\": 1\n}" {
		t.Fatal(got)
	}
}

func TestProbeBoundsAndDeadline(t *testing.T) {
	for _, tc := range []struct {
		req   ctlRequest
		ticks int
		wall  time.Duration
	}{
		{ctlRequest{}, 1, 10 * time.Second},
		{ctlRequest{For: 1000}, 1000, 10 * time.Second},
		{ctlRequest{For: 5001}, 5000, 10 * time.Second},
		{ctlRequest{Duration: 2 * time.Second}, 5000, 2 * time.Second},
		{ctlRequest{Duration: time.Hour}, 5000, 10 * time.Second},
	} {
		if n, d := tc.req.probeBounds(); n != tc.ticks || d != tc.wall {
			t.Fatalf("%+v: %d %v", tc.req, n, d)
		}
	}
	p := &liveProbe{total: 5000, left: 5000, deadline: time.Now().Add(time.Second), done: make(chan probeResult, 1)}
	a := agent{probe: p}
	for range 1000 {
		if _, ok := a.stepProbe(nil, []byte(`{}`)); !ok {
			t.Fatal("probe cut short")
		}
	}
	p.deadline = time.Now()
	if _, ok := a.stepProbe(nil, []byte(`{}`)); ok || a.probe != nil || len(p.done) != 1 || (<-p.done).Ticks != 1000 {
		t.Fatal("probe did not return control at deadline")
	}
}

func TestProbeDeadlineWithoutWorldTicks(t *testing.T) {
	a := betAgent(t)
	go func() {
		for {
			select {
			case f := <-a.inbox:
				f()
			case <-a.done:
				return
			}
		}
	}()
	defer close(a.done)
	got := a.runProbe(ctlRequest{Act: `{}`, Duration: time.Millisecond})
	if got.OK || !strings.Contains(got.Message, "timed out") || a.probe != nil {
		t.Fatal(got)
	}
}

func TestGuardAndFallbackValidation(t *testing.T) {
	for _, tc := range []struct {
		name   string
		script string
		want   string
	}{
		{"spaced_op", "#!/bin/sh\n# when: speed < 2\necho '{}'\n", "do not put spaces around operators"},
		{"non_numeric", "#!/bin/sh\n# when: speed<fast\necho '{}'\n", "not a number"},
		{"at0_in_when", "#!/bin/sh\n# when: x>@0+1\necho '{}'\n", "@0 is only valid in expect or hold"},
		{"bad_within", "#!/bin/sh\n# when: always\n# expect: ok\n# within: soon\necho '{}'\n", "positive step count"},
		{"bad_fallback", "#!/bin/sh\n# when: always\n# fallback: missing_cmd\necho '{}'\n", `unknown command "missing_cmd"`},
		{"self_fallback", "#!/bin/sh\n# when: always\n# fallback: self_fallback\necho '{}'\n", "cannot name itself"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			dir := folder(t, map[string]string{
				"world": `#!/bin/sh
echo '{"x":1,"speed":1}'
read _
`,
				"mind": "#!/bin/sh\ncat >/dev/null\n" + install(tc.name, tc.script),
				"limits.json": `{"stall":1,"retries":0}`,
			})
			runAgent(t, dir)
			refused := events(t, dir, "embody.refused")
			if len(refused) == 0 || !strings.Contains(refused[0]["why"].(string), tc.want) {
				t.Fatalf("expected refusal containing %q, got %v", tc.want, refused)
			}
		})
	}
}

func TestGraphViewDeduplicatesResident(t *testing.T) {
	dir := folder(t, map[string]string{})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	script := "#!/bin/sh\n# when: always\n# resident: jsonl\nwhile read _; do echo '{}'; done\n"
	if _, err := self(a.home, []byte(script), "make", "command", "res", "res", "--resident", "jsonl"); err != nil {
		t.Fatal(err)
	}
	out, err := self(a.home, nil, "view", "graph")
	if err != nil {
		t.Fatal(err)
	}
	if n := strings.Count(string(out), "res\tresident\tjsonl"); n != 1 {
		t.Fatalf("expected 1 resident row, got %d:\n%s", n, out)
	}
}

func TestWorkspaceCheckReplayStatusStateBetsTraceAndProbe(t *testing.T) {
	if _, err := exec.LookPath("cc"); err != nil {
		t.Skip("no C compiler")
	}
	world := `#!/usr/bin/env python3
import json, sys, time
x = 10
got = []
for t in range(120):
    print(json.dumps({"t": t, "x": x, "ok": 1}), flush=True)
    line = sys.stdin.readline()
    if not line:
        break
    acts = json.loads(line)["acts"]
    got.append(acts)
    for act in acts:
        if act.get("a") == "boost":
            x += 5
        elif "u" in act:
            x += int(act["u"])
    if os.path.exists("stop_world"):
        break
    time.sleep(0.03)
open("got", "w").write(json.dumps(got))
`
	world = strings.Replace(world, "import json, sys, time", "import json, os, sys, time", 1)

	mind := `#!/usr/bin/env python3
# mode: stream
import json, os, subprocess, sys
from pathlib import Path

def run(args, check=True):
    r = subprocess.run(["embody", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"embody {args} failed ({r.returncode}): {r.stdout} {r.stderr}")
    return r

out = {}
first = sys.stdin.readline()
out["prompt_has_workspace"] = "EMBODY_BODY" in first
body = Path(os.environ["EMBODY_BODY"])
out["c_unpacked"] = (body / "commands" / "ctrl" / "ctrl.c").exists() and (body / "commands" / "ctrl" / "HEADERS").exists()
out["prot_readonly"] = (os.stat(body / "commands" / "guard_prot").st_mode & 0o222) == 0

# Live introspection commands
out["status"] = run(["status"]).stdout
out["status_json"] = json.loads(run(["status", "--json"]).stdout)
out["state_schema"] = run(["state", "--schema"]).stdout
out["bets"] = run(["bets"]).stdout
out["trace"] = run(["trace", "--last", "3"]).stdout

# Bounded live probe
out["probe"] = run(["probe", "--act", '{"a":"boost"}', "--for", "5", "--until", "x>@0+4"]).stdout
assert "until=HIT" in run(["probe", "--act", '{"a":"boost"}', "--for", "2s", "--until", "x>@0+4"]).stdout

# Edit packed C source in body/ + add a reflex with a bad spaced guard
c_path = body / "commands" / "ctrl" / "ctrl.c"
c_path.write_text(c_path.read_text().replace("out[0] = 1.0;", "out[0] = 2.0;"))
# Rebuild with the bundled header, including during check/replay/apply.
c_path.with_name("embody_resident.h").unlink()
bad_path = body / "commands" / "bad_guard"
bad_path.write_text("#!/bin/sh\n# when: x > 0\necho '{\"acts\":[{\"a\":\"noop\"}]}'\n")

out["diff_before"] = run(["diff"]).stdout
chk_bad = run(["check"], check=False)
out["check_bad_rc"] = chk_bad.returncode
out["check_bad_err"] = chk_bad.stdout + chk_bad.stderr

# Refused apply must NOT wipe body/
app_bad = run(["apply"], check=False)
out["apply_bad_rc"] = app_bad.returncode
out["body_kept_after_refusal"] = "out[0] = 2.0;" in c_path.read_text()

# Fix bad_guard to test replay (including ALREADY_HELD warning and guard mismatch)
bad_path.write_text("#!/bin/sh\n# when: ok=1\n# want: 0.9\n# expect: ok=1\n# within: 2\necho '{\"acts\":[{\"a\":\"noop\"}]}'\n")
(body / "commands" / "never_match").write_text("#!/bin/sh\n# when: missing_field=99\necho '{\"acts\":[{\"a\":\"z\"}]}'\n")
out["check_ok"] = run(["check"]).stdout
out["replay"] = run(["replay", "--last", "1"]).stdout

# Remove scratch bad_guard/never_match so only ctrl C edit deploys cleanly
bad_path.unlink()
(body / "commands" / "never_match").unlink()
out["apply_ok"] = run(["apply"]).stdout

# Verify reset discards uncommitted edits
c_path.write_text("// broken\n")
out["reset"] = run(["reset"]).stdout
out["after_reset_has_2"] = "out[0] = 2.0;" in c_path.read_text()

Path(os.environ["EMBODY_DIR"], "report.json").write_text(json.dumps(out, indent=2))
Path(os.environ["EMBODY_DIR"], "stop_world").write_text("1")
run(["sleep", "verified ergonomics"])
`
	dir := folder(t, map[string]string{
		"world":       world,
		"mind":        mind,
		"limits.json": `{"warm_mind":true,"stall":2,"wake_every":4,"protected":["guard_prot"]}`,
	})
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	// Install a sense, a protected command, and a packed C command.
	installCmd(t, a.home, "eye", "#!/bin/sh\n# sense: always\ncat >/dev/null\necho '{\"seen_eye\":1}'\n")
	installCmd(t, a.home, "guard_prot", "#!/bin/sh\n# when: never\n# want: 0.1\ncat >/dev/null\n")
	srcDir := t.TempDir()
	os.WriteFile(filepath.Join(srcDir, resident.HeaderName), []byte(resident.Header), 0o644)
	cSrc := `#define EMBODY_NO_MAIN
#include "embody_resident.h"
static const char *const my_in[] = {"x"};
static const char *const my_out[] = {"u"};
static void my_step(const double *in, double *out) { (void)in; out[0] = 1.0; }
EMBODY_MAIN(my_in, my_out, my_step)
`
	mainC := filepath.Join(srcDir, "ctrl.c")
	os.WriteFile(mainC, []byte(cSrc), 0o644)
	files, err := resident.Gather(mainC)
	if err != nil {
		t.Fatal(err)
	}
	packed, err := resident.SourceScript("ctrl", files, resident.DefaultBuild(mainC))
	if err != nil {
		t.Fatal(err)
	}
	first, rest, _ := strings.Cut(packed, "\n")
	packed = first + "\n# when: always\n# expect: ok=1\n# within: 5\n# resident: shm\n" + rest
	if _, err := self(a.home, []byte(packed), "make", "command", "ctrl", "c ctrl", "--resident", "shm"); err != nil {
		t.Fatal(err)
	}

	// Build embody binary into a temp PATH dir so the mind script calls the new binary.
	binDir := t.TempDir()
	bin := filepath.Join(binDir, "embody")
	if out, err := exec.Command("go", "build", "-o", bin, ".").CombinedOutput(); err != nil {
		t.Fatalf("build embody: %v\n%s", err, out)
	}
	if out, err := exec.Command(bin, "help", "probe").CombinedOutput(); err != nil || !strings.Contains(string(out), "5000 ticks or 10s") {
		t.Fatalf("probe help missing live bounds: %v\n%s", err, out)
	}
	t.Setenv("PATH", binDir+":"+os.Getenv("PATH"))

	// Run the agent with the freshly built embody binary.
	cmd := exec.Command(bin, "run", dir)
	cmd.Env = os.Environ()
	outBytes, err := cmd.CombinedOutput()
	if err != nil {
		t.Fatalf("embody run failed: %v\n%s", err, outBytes)
	}

	var rep map[string]any
	if err := json.Unmarshal([]byte(read(t, filepath.Join(dir, "report.json"))), &rep); err != nil {
		t.Fatalf("read report.json: %v", err)
	}
	assertTrue := func(k string) {
		t.Helper()
		if v, _ := rep[k].(bool); !v {
			t.Fatalf("expected %s=true, report=%v", k, rep)
		}
	}
	assertSub := func(k, sub string) {
		t.Helper()
		if s, _ := rep[k].(string); !strings.Contains(s, sub) {
			t.Fatalf("expected %s to contain %q, got:\n%s", k, sub, s)
		}
	}

	assertTrue("prompt_has_workspace")
	assertTrue("c_unpacked")
	assertTrue("prot_readonly")
	assertTrue("body_kept_after_refusal")
	assertTrue("after_reset_has_2")

	assertSub("status", "ctrl")
	assertSub("status", "protected")
	assertSub("state_schema", "sense:eye")
	assertSub("state_schema", "seen_eye")
	assertSub("bets", "ALREADY_HELD")
	assertSub("trace", "pick=ctrl")
	assertSub("probe", "until=HIT")
	assertSub("probe", "x:")
	assertSub("diff_before", "modified command/ctrl")
	assertSub("diff_before", "added    command/bad_guard")
	if int(rep["check_bad_rc"].(float64)) == 0 {
		t.Fatalf("expected check to fail on spaced guard, got rc=0")
	}
	assertSub("check_bad_err", "do not put spaces around operators")
	if int(rep["apply_bad_rc"].(float64)) == 0 {
		t.Fatalf("expected apply to fail on spaced guard, got rc=0")
	}
	assertSub("check_ok", "check ok")
	assertSub("check_ok", "missing_field")
	assertSub("replay", "ALREADY HOLDS")
	assertSub("replay", "missing_field=99 (field absent)")
	assertSub("replay", "seen_eye")
	assertSub("apply_ok", "installed: command/ctrl")
	assertSub("reset", "reset body/ and try/")

	// Verify live hot-swap actually ran the edited u=2 C reflex!
	got := acted(t, dir)
	sawTwo := false
	for _, stepActs := range got {
		for _, act := range stepActs {
			if u, ok := act["u"].(float64); ok && u == 2 {
				sawTwo = true
			}
		}
	}
	if !sawTwo {
		t.Fatalf("expected edited C reflex (u=2) to run live after workspace apply; got=%v", got)
	}
	_ = time.Second
}

func TestNeverGuardKeyword(t *testing.T) {
	gs := parseGuards(false, "never")
	if len(gs) != 1 {
		t.Fatalf("expected 1 guard, got %d", len(gs))
	}
	if _, ok := gs[0].field(); ok {
		t.Fatalf("never guard must not report a state field")
	}
	if gs[0].holds(map[string]any{"never": true}, nil) {
		t.Fatalf("never guard must not hold even when state has a truthy 'never' field")
	}
	if got := gs[0].explain(map[string]any{}, nil); got != "never" {
		t.Fatalf("explain(never) = %q, want %q", got, "never")
	}
	e := &edge{name: "rest_hold", when: gs}
	if warns := missingGuardFields(e, nil, map[string]any{"x": 1}); len(warns) != 0 {
		t.Fatalf("unexpected missingGuardFields warnings for # when: never: %v", warns)
	}
}

func TestDoubleEqualsGuardWarning(t *testing.T) {
	e := &edge{name: "rise.py", when: parseGuards(false, "task.sprint.state==running")}
	warns := missingGuardFields(e, nil, map[string]any{"task": map[string]any{"sprint": map[string]any{"state": "idle"}}})
	if len(warns) != 1 || !strings.Contains(warns[0], "uses '=='") {
		t.Fatalf("expected double-equals warning, got %v", warns)
	}
	e2 := &edge{name: "rise.py", when: parseGuards(false, "task.sprint.state=running")}
	if warns := missingGuardFields(e2, nil, map[string]any{"task": map[string]any{"sprint": map[string]any{"state": "idle"}}}); len(warns) != 0 {
		t.Fatalf("unexpected warning for single '=' guard: %v", warns)
	}
}

func TestResolveCtlSockFromSelfHomeAndCwd(t *testing.T) {
	dir := t.TempDir()
	runs := filepath.Join(dir, "runs")
	if err := os.MkdirAll(runs, 0o755); err != nil {
		t.Fatal(err)
	}
	want := sockPath(runs)
	if err := os.WriteFile(want, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = os.Remove(want) })

	// 1. Inside `self view`, EMBODY_SOCK and EMBODY_DIR are stripped, leaving SELF_HOME.
	t.Setenv("EMBODY_SOCK", "")
	t.Setenv("EMBODY_DIR", "")
	t.Setenv("SELF_HOME", filepath.Join(dir, "try"))
	if got := resolveCtlSock(); got != want {
		t.Fatalf("resolveCtlSock via SELF_HOME = %q, want %q", got, want)
	}

	// 2. From a subdirectory of the agent folder with no env vars set.
	t.Setenv("SELF_HOME", "")
	sub := filepath.Join(dir, "body", "commands")
	if err := os.MkdirAll(sub, 0o755); err != nil {
		t.Fatal(err)
	}
	wd, err := os.Getwd()
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Chdir(sub); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = os.Chdir(wd) })
	if got := resolveCtlSock(); got != want {
		t.Fatalf("resolveCtlSock via cwd walk = %q, want %q", got, want)
	}
}
