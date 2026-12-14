package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"github.com/wouterbeets/embody/resident"
)

func TestOfflineAuthoring(t *testing.T) {
	if _, err := exec.LookPath("cc"); err != nil {
		t.Skip("no C compiler")
	}
	dir := t.TempDir()
	bin := filepath.Join(dir, "embody")
	if out, err := exec.Command(goBin, "build", "-o", bin, ".").CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, out)
	}
	run := func(success bool, args ...string) string {
		t.Helper()
		cmd := exec.Command(bin, args...)
		cmd.Dir = dir
		out, err := cmd.CombinedOutput()
		if (err == nil) != success {
			t.Fatalf("%q: %v: %s", args, err, out)
		}
		return strings.TrimSpace(string(out))
	}
	run(false, "scaffold", "../outside", "--in", "x", "--out", "u")
	run(false, "scaffold", "balance", "--in", "x,x", "--out", "u")
	run(false, "scaffold", "balance", "--in", "x", "--out", "bad\"")
	run(true, "scaffold", "balance", "--in", "q.0,rate", "--out", "torque")
	path := filepath.Join(dir, "balance.c")
	src := strings.Replace(read(t, path), "out[0] = 0.0;", "out[0] = -2 * in[0] - in[1];", 1)
	if err := os.WriteFile(path, []byte(src), 0644); err != nil {
		t.Fatal(err)
	}
	run(false, "scaffold", "balance", "--in", "x", "--out", "u")
	if got := run(true, "smoke", "balance.c", "--state", `{"q":[2],"rate":1}`); got != `{"acts":[{"torque":-5}]}` {
		t.Fatal(got)
	}
	if got := run(true, "smoke", "balance.c", "--state", `{}`); got != `{"acts":[{}],"want":0}` {
		t.Fatal(got)
	}
	run(false, "smoke", "balance.c", "--state", "null")
	run(true, "pack", "balance", "balance.c", "--output", "balance.sh")
	run(false, "pack", "balance", "balance.c", "--output", "balance.sh")
	if info, err := os.Stat(filepath.Join(dir, "balance.sh")); err != nil || info.Mode()&0100 == 0 {
		t.Fatal("missing executable")
	}
	script := run(true, "pack", "balance", "balance.c", "--when", "status=ok", "--want", "0.8")
	if !strings.Contains(script, "# resident: shm") || !strings.Contains(script, strings.TrimSpace(resident.Header)) {
		t.Fatal("missing SHM protocol or embedded header")
	}
	if _, err := os.Stat(filepath.Join(dir, resident.HeaderName)); !os.IsNotExist(err) {
		t.Fatal("unexpected header on disk")
	}
	if err := os.WriteFile(path, []byte("broken C"), 0644); err != nil {
		t.Fatal(err)
	}
	run(false, "smoke", "balance.c", "--state", "{}")
}
