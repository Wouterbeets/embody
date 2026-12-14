package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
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
