package resident

import (
	"encoding/json"
	"errors"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const ctrlSource = `#include "gains.h"

static const char *const embody_in[] = {"x", "q.1", "fallen"};
static const char *const embody_out[] = {"u", "predict.expect.x", "predict.tol.x", "predict.horizon"};

static void embody_step(const double *in, double *out) {
	out[0] = GAIN * in[0] + in[1] + (in[2] > 0.5 ? 100 : 0);
	out[1] = in[0] + 1;
	out[2] = 0.5;
	out[3] = 4;
}

#include "embody_resident.h"
`

func needCC(t *testing.T) {
	t.Helper()
	if _, err := exec.LookPath("cc"); err != nil {
		t.Skip("no C compiler")
	}
}

// shell is a resident that runs body once it is asked to serve rather than to build.
func shell(t *testing.T, body string) string {
	t.Helper()
	return writeScript(t, t.TempDir(), "#!/bin/sh\n[ -z \"$EMBODY_BUILD_ONLY\" ] || exit 0\n"+body+"\n")
}

func writeScript(t *testing.T, dir, script string) string {
	t.Helper()
	path := filepath.Join(dir, "run")
	if err := os.WriteFile(path, []byte(script), 0o755); err != nil {
		t.Fatal(err)
	}
	return path
}

func sourceCommand(t *testing.T) (string, string) {
	t.Helper()
	needCC(t)
	try := t.TempDir()
	if err := os.WriteFile(filepath.Join(try, HeaderName), []byte(Header), 0o644); err != nil {
		t.Fatal(err)
	}
	os.WriteFile(filepath.Join(try, "gains.h"), []byte("#define GAIN 2.0\n"), 0o644)
	main := filepath.Join(try, "ctrl.c")
	os.WriteFile(main, []byte(ctrlSource), 0o644)
	files, err := Gather(main)
	if err != nil {
		t.Fatal(err)
	}
	var rels []string
	for _, f := range files {
		rels = append(rels, f.Rel)
	}
	if strings.Join(rels, ",") != "ctrl.c,gains.h,embody_resident.h" {
		t.Fatalf("gathered %v, want the main source and its two local headers", rels)
	}
	script, err := SourceScript("pend/ctrl", files, DefaultBuild(main))
	if err != nil {
		t.Fatal(err)
	}
	return t.TempDir(), writeScript(t, t.TempDir(), script)
}

func TestSourceCommandServesJSONLAndShm(t *testing.T) {
	home, path := sourceCommand(t)
	pool := NewPool("", []string{"SELF_HOME=" + home})
	defer pool.Close()
	state := map[string]any{"x": 1.5, "q": []any{0.0, 0.25}, "fallen": false, "label": "a \"quoted\" {string}"}
	line, _ := json.Marshal(state)

	for _, proto := range []string{"jsonl", "shm"} {
		r, us, err := pool.Act("ctrl", Target{Path: path, Protocol: Protocol(proto)}, state, line)
		acts, pred := r.Acts, r.Predict
		if err != nil {
			t.Fatalf("%s: %v", proto, err)
		}
		var act map[string]float64
		if len(acts) != 1 || json.Unmarshal(acts[0], &act) != nil || act["u"] != 3.25 || len(act) != 1 {
			t.Fatalf("%s: acts %s, want {u: 3.25}", proto, acts)
		}
		if pred == nil || pred.Expect["x"] != 2.5 || pred.Tol["x"] != 0.5 || pred.Horizon != 4 {
			t.Fatalf("%s: prediction %+v", proto, pred)
		}
		t.Logf("%s first exchange %.1f us", proto, us)
	}

	built, _ := filepath.Glob(filepath.Join(home, "cap", "build", "pend_ctrl-*"))
	if len(built) != 1 {
		t.Fatalf("want one cached build, got %v", built)
	}
	before, _ := os.Stat(built[0])
	pool.Drop("ctrl")
	if _, _, err := pool.Act("ctrl", Target{Path: path, Protocol: "shm"}, state, line); err != nil {
		t.Fatal(err)
	}
	after, _ := os.Stat(built[0])
	if !after.ModTime().Equal(before.ModTime()) {
		t.Fatal("a restart rebuilt instead of reusing the cache")
	}

	state["fallen"] = true
	r, _, err := pool.Act("ctrl", Target{Path: path, Protocol: "shm"}, state, nil)
	if err != nil || !strings.Contains(string(r.Acts[0]), "103.25") {
		t.Fatalf("shm did not see the new state: %s %v", r.Acts, err)
	}

	var shm, pipe time.Duration
	for range 2000 {
		t0 := time.Now()
		pool.Act("ctrl", Target{Path: path, Protocol: "shm"}, state, line)
		shm += time.Since(t0)
		t0 = time.Now()
		pool.Act("pipe", Target{Path: path, Protocol: "jsonl"}, state, line)
		pipe += time.Since(t0)
	}
	t.Logf("mean round trip: shm %v, jsonl %v", shm/2000, pipe/2000)
}

func TestShmSensorMergesFlatFields(t *testing.T) {
	needCC(t)
	try := t.TempDir()
	os.WriteFile(filepath.Join(try, HeaderName), []byte(Header), 0o644)
	main := filepath.Join(try, "sense.c")
	os.WriteFile(main, []byte(`static const char *const embody_in[] = {"a.b"};
static const char *const embody_out[] = {"twice", "missing"};
static void embody_step(const double *in, double *out) { out[0] = 2 * in[0]; }
#include "embody_resident.h"
`), 0o644)
	files, err := Gather(main)
	if err != nil {
		t.Fatal(err)
	}
	script, err := SourceScript("sense", files, DefaultBuild(main))
	if err != nil {
		t.Fatal(err)
	}
	path := writeScript(t, t.TempDir(), script)
	pool := NewPool("", []string{"SELF_HOME=" + t.TempDir()})
	defer pool.Close()
	state := map[string]any{"a": map[string]any{"b": 4.0}}
	line, _ := json.Marshal(state)
	for _, proto := range []string{"jsonl", "shm"} {
		got, err := pool.Sense("sense-"+proto, Target{Path: path, Protocol: Protocol(proto)}, state, line)
		if err != nil {
			t.Fatalf("%s: %v", proto, err)
		}
		if got["twice"] != 8.0 || (proto == "shm" && len(got) != 1) {
			t.Fatalf("%s: sensed %v", proto, got)
		}
	}
}

func TestPipeKeepsAPythonReflexWarm(t *testing.T) {
	pool := NewPool("", nil)
	defer pool.Close()
	cmd := `python3 -u -c 'import sys,json
for line in sys.stdin:
    s = json.loads(line)
    print(json.dumps({"u_wheel": s["t"] * 2.0, "predict": {"expect": {"dx": 1.0}, "tol": {"dx": 0.2}}}), flush=True)
'`
	r, _, err := pool.Act("ctrl", Target{Path: shell(t, "exec "+cmd)}, nil, []byte(`{"t": 3, "dx": 0.9}`))
	acts, pred, wake := r.Acts, r.Predict, r.Wake
	if err != nil || len(acts) != 1 || string(acts[0]) != `{"u_wheel":6.0}` || wake != "" {
		t.Fatalf("Act: %s wake=%q %v", acts, wake, err)
	}
	wCmd := `python3 -u -c 'import sys,json
for line in sys.stdin:
    print(json.dumps({"u": 1.0, "wake_mind": "probe done"}), flush=True)
'`
	w, _, err := pool.Act("probe", Target{Path: shell(t, "exec "+wCmd)}, nil, []byte(`{"t": 1}`))
	wActs, wMsg := w.Acts, w.Wake
	if err != nil || len(wActs) != 1 || string(wActs[0]) != `{"u":1.0}` || wMsg != "probe done" {
		t.Fatalf("resident wake_mind: acts=%s wake=%q err=%v", wActs, wMsg, err)
	}
	if pred == nil || pred.Expect["dx"] != 1.0 || pred.Tol["dx"] != 0.2 {
		t.Fatalf("the reply's prediction was not read: %+v", pred)
	}
	pool.Timeout = 200 * time.Millisecond
	if _, _, err := pool.Act("slow", Target{Path: shell(t, "exec sleep 5")}, nil, []byte(`{}`)); err == nil || !strings.Contains(err.Error(), "timeout") {
		t.Fatalf("a silent reflex should time out: %v", err)
	}
	if _, _, err := pool.Act("crash", Target{Path: shell(t, "exit 3"), Protocol: "shm"}, nil, nil); err == nil || !strings.Contains(err.Error(), "EMBODY_SHM") {
		t.Fatalf("a reflex that never maps shared memory should fail clearly: %v", err)
	}
}

func TestTicksWithoutAPredictionCarryNone(t *testing.T) {
	needCC(t)
	try := t.TempDir()
	os.WriteFile(filepath.Join(try, HeaderName), []byte(Header), 0o644)
	main := filepath.Join(try, "every5.c")
	os.WriteFile(main, []byte(`static const char *const embody_in[] = {"t"};
static const char *const embody_out[] = {"u", "aux", "predict.expect.vx", "predict.tol.vx", "predict.horizon"};
static void embody_step(const double *in, double *out) {
	out[0] = 0.5;
	if ((int)in[0] % 5)
		return;
	out[2] = 1;
	out[3] = 0.1;
	out[4] = 10;
}
#include "embody_resident.h"
`), 0o644)
	files, _ := Gather(main)
	script, err := SourceScript("every5", files, DefaultBuild(main))
	if err != nil {
		t.Fatal(err)
	}
	path := writeScript(t, t.TempDir(), script)
	pool := NewPool("", []string{"SELF_HOME=" + t.TempDir()})
	defer pool.Close()
	for _, proto := range []string{"jsonl", "shm"} {
		for tick, wantPred := range map[float64]bool{1: false, 5: true} {
			state := map[string]any{"t": tick}
			line, _ := json.Marshal(state)
			r, _, err := pool.Act(proto, Target{Path: path, Protocol: Protocol(proto)}, state, line)
			acts, pred := r.Acts, r.Predict
			if err != nil {
				t.Fatal(err)
			}
			if string(acts[0]) != `{"u":0.5}` {
				t.Fatalf("%s tick %v: unset outputs must be left out, got %s", proto, tick, acts[0])
			}
			if (pred != nil) != wantPred || (wantPred && (pred.Expect["vx"] != 1 || pred.Horizon != 10)) {
				t.Fatalf("%s tick %v: prediction %+v, want one: %v", proto, tick, pred, wantPred)
			}
		}
	}
}

func TestAWrappedActIsRefused(t *testing.T) {
	for line, wrapped := range map[string]bool{
		`{"name":"embody.act","payload":{"acts":[{"a":"block","ip":"1.2.3.4"}]}}`: true,
		`{"name":"embody.act","payload":{"a":"block","ip":"1.2.3.4"}}`:            false,
		`{"acts":[{"a":"block","ip":"1.2.3.4"}]}`:                                 false,
	} {
		r, err := ParseLine("gate", []byte(line))
		acts := r.Acts
		if wrapped != errors.Is(err, ErrWrapped) {
			t.Fatalf("%s: err %v", line, err)
		}
		if !wrapped && (len(acts) != 1 || !strings.Contains(string(acts[0]), `"a":"block"`)) {
			t.Fatalf("%s: acts %s", line, acts)
		}
	}
}

func TestAReplyCarriesAWantAndAnExpectation(t *testing.T) {
	r, err := ParseLine("walk", []byte(`{"want": 0.8, "acts": [{"a": "step"}], "expect": {"guards": ["x>3"], "within": 2}, "wake_mind": "look"}`))
	if err != nil || !r.HasWant || r.Want != 0.8 || len(r.Acts) != 1 || string(r.Acts[0]) != `{"a": "step"}` || !strings.Contains(string(r.Expect), "x>3") || r.Wake != "look" {
		t.Fatalf("reply %+v, err %v", r, err)
	}
	if r, err := ParseLine("walk", []byte(`{"acts": []}`)); err != nil || r.HasWant || r.Expect != nil {
		t.Fatalf("a reply without a want has none: %+v %v", r, err)
	}
	if _, err := ParseLine("walk", []byte(`{"want": "high"}`)); err == nil {
		t.Fatal("a want that is not a number should be refused")
	}
	rec, err := record{[]string{"want", "u"}, []float64{0.3, 1}}.proposal("walk")
	if err != nil || !rec.HasWant || rec.Want != 0.3 || string(rec.Acts[0]) != `{"u":1}` {
		t.Fatalf("an shm output named want is the want, not an act: %+v %v", rec, err)
	}
}

func TestShmUnsetTolIsOmittedAndIntNumberWorks(t *testing.T) {
	rec, err := record{
		names: []string{"u", "predict.expect.x", "predict.tol.x"},
		vals:  []float64{1, 2.5, math.NaN()},
	}.proposal("walk")
	if err != nil || rec.Predict == nil {
		t.Fatalf("proposal failed: %+v %v", rec, err)
	}
	if _, has := rec.Predict.Tol["x"]; has {
		t.Fatalf("unset NaN tolerance must be omitted, got %+v", rec.Predict.Tol)
	}
	if _, err := json.Marshal(rec.Predict.Tol); err != nil {
		t.Fatalf("predict.Tol with unset shm tol must marshal to JSON: %v", err)
	}
	if n, ok := Number(7); !ok || n != 7 {
		t.Fatalf("Number(int) = %v, %v", n, ok)
	}
	if n, ok := Number(int64(9)); !ok || n != 9 {
		t.Fatalf("Number(int64) = %v, %v", n, ok)
	}
	r, err := ParseLine("walk", []byte(`{"acts":[{"u":1}],"predict":{"x":2,"horizon":5,"within":3}}`))
	if err != nil || r.Predict == nil || r.Predict.Horizon != 5 {
		t.Fatalf("flat predict with both horizon and within: %+v %v", r, err)
	}
	if _, leaked := r.Predict.Expect["within"]; leaked {
		t.Fatalf("within leaked into Predict.Expect: %+v", r.Predict.Expect)
	}
}

func TestEditedPackedScriptRebuildsAutomatically(t *testing.T) {
	needCC(t)
	try := t.TempDir()
	os.WriteFile(filepath.Join(try, HeaderName), []byte(Header), 0o644)
	main := filepath.Join(try, "sense.c")
	os.WriteFile(main, []byte(`static const char *const embody_in[] = {"x"};
static const char *const embody_out[] = {"y"};
static void embody_step(const double *in, double *out) { out[0] = 2 * in[0]; }
#include "embody_resident.h"
`), 0o644)
	files, err := Gather(main)
	if err != nil {
		t.Fatal(err)
	}
	script, err := SourceScript("sense", files, DefaultBuild(main))
	if err != nil {
		t.Fatal(err)
	}
	home := t.TempDir()
	scriptDir := t.TempDir()
	path := writeScript(t, scriptDir, script)
	pool := NewPool("", []string{"SELF_HOME=" + home})
	defer pool.Close()
	state := map[string]any{"x": 3.0}
	line, _ := json.Marshal(state)
	got, err := pool.Sense("sense", Target{Path: path, Rev: "v1", Protocol: JSONL}, state, line)
	if err != nil || got["y"] != 6.0 {
		t.Fatalf("v1: got %v err %v, want y=6", got, err)
	}
	// Edit the embedded C source directly inside the packed script without re-running SourceScript.
	edited := strings.Replace(script, "2 * in[0]", "10 * in[0]", 1)
	if edited == script {
		t.Fatal("failed to edit embedded C source")
	}
	writeScript(t, scriptDir, edited)
	got, err = pool.Sense("sense", Target{Path: path, Rev: "v2", Protocol: JSONL}, state, line)
	if err != nil || got["y"] != 30.0 {
		t.Fatalf("v2 after in-place C edit: got %v err %v, want y=30", got, err)
	}
}

func TestUnpackRoundTrip(t *testing.T) {
	needCC(t)
	tmp := t.TempDir()
	os.WriteFile(filepath.Join(tmp, HeaderName), []byte(Header), 0o644)
	os.WriteFile(filepath.Join(tmp, "gains.h"), []byte("#define GAIN 2.0\n"), 0o644)
	main := filepath.Join(tmp, "ctrl.c")
	os.WriteFile(main, []byte(ctrlSource), 0o644)
	files, err := Gather(main)
	if err != nil {
		t.Fatal(err)
	}
	script, err := SourceScript("ctrl", files, DefaultBuild(main))
	if err != nil {
		t.Fatal(err)
	}
	first, rest, _ := strings.Cut(script, "\n")
	wrapped := first + "\n# when: always\n# resident: shm\n" + rest
	if !IsPacked(wrapped) {
		t.Fatal("expected IsPacked to return true")
	}
	p, err := Unpack(wrapped)
	if err != nil {
		t.Fatalf("Unpack failed: %v", err)
	}
	if p.Main != "ctrl.c" || p.Build != DefaultBuild(main) {
		t.Fatalf("unpacked main=%q build=%q", p.Main, p.Build)
	}
	if len(p.Headers) != 2 || p.Headers[0] != "# when: always" || p.Headers[1] != "# resident: shm" {
		t.Fatalf("unexpected headers: %v", p.Headers)
	}
	if len(p.Files) != 3 || p.Files[0].Rel != "ctrl.c" || p.Files[1].Rel != "gains.h" {
		t.Fatalf("unexpected files: %v", p.Files)
	}
	if strings.TrimSpace(p.Files[1].Text) != "#define GAIN 2.0" {
		t.Fatalf("gains.h mismatch: %q", p.Files[1].Text)
	}
}

func TestTopIncludeWithEmbodyMain(t *testing.T) {
	needCC(t)
	tmp := t.TempDir()
	os.WriteFile(filepath.Join(tmp, HeaderName), []byte(Header), 0o644)
	src := `#define EMBODY_NO_MAIN
#include "embody_resident.h"

static const char *const my_in[] = {"x"};
static const char *const my_out[] = {"u"};

static void my_step(const double *in, double *out) {
	out[0] = in[0] * 3.0;
}

EMBODY_MAIN(my_in, my_out, my_step)
`
	main := filepath.Join(tmp, "top.c")
	os.WriteFile(main, []byte(src), 0o644)
	files, err := Gather(main)
	if err != nil {
		t.Fatal(err)
	}
	script, err := SourceScript("top", files, DefaultBuild(main))
	if err != nil {
		t.Fatal(err)
	}
	home := t.TempDir()
	path := writeScript(t, t.TempDir(), script)
	pool := NewPool("", []string{"SELF_HOME=" + home})
	defer pool.Close()
	state := map[string]any{"x": 4.0}
	line, _ := json.Marshal(state)
	for _, proto := range []Protocol{JSONL, SHM} {
		r, _, err := pool.Act("top", Target{Path: path, Protocol: proto}, state, line)
		if err != nil {
			t.Fatalf("%s: %v", proto, err)
		}
		var act map[string]float64
		if len(r.Acts) != 1 || json.Unmarshal(r.Acts[0], &act) != nil || act["u"] != 12.0 {
			t.Fatalf("%s: got %s, want {u:12}", proto, r.Acts)
		}
	}
}

func TestGatherResidentHeader(t *testing.T) {
	dir := t.TempDir()
	if err := os.Mkdir(filepath.Join(dir, "lib"), 0755); err != nil {
		t.Fatal(err)
	}
	write := func(name, src string) {
		t.Helper()
		if err := os.WriteFile(filepath.Join(dir, name), []byte(src), 0644); err != nil {
			t.Fatal(err)
		}
	}
	write("main.c", "#include \"lib/ctrl.h\"\n")
	write("lib/ctrl.h", strings.Repeat("#include \"embody_resident.h\"\n", 2))
	for _, want := range []string{Header, "// local version\n"} {
		if want != Header {
			write("lib/"+HeaderName, want)
		}
		files, err := Gather(filepath.Join(dir, "main.c"))
		if err != nil {
			t.Fatal(err)
		}
		if len(files) != 3 || files[2].Rel != "lib/"+HeaderName || files[2].Text != want {
			t.Fatal("expected exactly one matching header beside ctrl.h")
		}
	}
}

func TestResidentCrashIncludesStderrTail(t *testing.T) {
	dir := t.TempDir()
	script := filepath.Join(dir, "crash.sh")
	if err := os.WriteFile(script, []byte("#!/bin/sh\necho \"KeyError: 'cam_p'\" >&2\nexit 1\n"), 0755); err != nil {
		t.Fatal(err)
	}
	pool := NewPool(dir, nil)
	defer pool.Close()
	_, _, err := pool.Act("crash", Target{Path: script, Protocol: JSONL}, map[string]any{"t": 1}, []byte(`{"t":1}`))
	if err == nil || !strings.Contains(err.Error(), "KeyError: 'cam_p'") {
		t.Fatalf("expected stderr tail in resident crash error, got: %v", err)
	}
}
