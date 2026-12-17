package main

import (
	"encoding/json"
	"path/filepath"
	"strings"
	"testing"
)

func TestDispatchedActionReceipt(t *testing.T) {
	mind := "#!/bin/sh\ncat >/dev/null\n" + once(
		install("learner", `#!/usr/bin/env python3
# when: always
# owns: tune
# resident: jsonl
import json, sys
out = open("receipts.jsonl", "a")
for line in sys.stdin:
    s = json.loads(line)
    out.write(json.dumps({"t": s["t"], "embody": s.get("embody")}) + "\n")
    out.flush()
    print(json.dumps({"want": 0.9, "acts": [{"u": 99}]}), flush=True)
`, "--resident", "jsonl")+install("actor", `#!/usr/bin/env python3
# when: always
# owns: world
# after: tune
# resident: jsonl
import json, sys
for line in sys.stdin:
    s = json.loads(line)
    if s["t"] % 2 == 0:
        print(json.dumps({"want": 0.9, "acts": [{"u": 1}]}), flush=True)
    else:
        print(json.dumps({"want": 0.0}), flush=True)
`, "--resident", "jsonl")+install("damp", `#!/usr/bin/env python3
# when: always
# owns: world
# resident: jsonl
import json, sys
for line in sys.stdin:
    print(json.dumps({"want": 0.2, "acts": [{"u": -1}]}), flush=True)
`, "--resident", "jsonl"))
	world := `#!/usr/bin/env python3
import json, sys
for t in range(8):
    print(json.dumps({"t": t}), flush=True)
    sys.stdin.readline()
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)

	type receiptRow struct {
		T      int `json:"t"`
		Embody *struct {
			Chosen     string `json:"chosen"`
			Mine       bool   `json:"mine"`
			Dispatched *struct {
				Step int              `json:"step"`
				Pick string           `json:"pick"`
				Acts []map[string]any `json:"acts"`
			} `json:"dispatched"`
		} `json:"embody"`
	}
	var rows []receiptRow
	for _, line := range strings.Split(strings.TrimSpace(read(t, filepath.Join(dir, "playground", "receipts.jsonl"))), "\n") {
		if line == "" {
			continue
		}
		var r receiptRow
		if err := json.Unmarshal([]byte(line), &r); err != nil {
			t.Fatalf("decode receipt: %v", err)
		}
		rows = append(rows, r)
	}
	if len(rows) < 5 {
		t.Fatalf("expected >=5 receipts from learner, got %d", len(rows))
	}
	for _, r := range rows[1:] {
		if r.Embody == nil || r.Embody.Dispatched == nil {
			t.Fatalf("t=%d: missing embody.dispatched receipt: %+v", r.T, r.Embody)
		}
		// Learner always won its own slot (tune), yet dispatched must report the world winner!
		if !r.Embody.Mine || r.Embody.Chosen != "learner" {
			t.Fatalf("t=%d: expected learner to own tune slot, got %+v", r.T, r.Embody)
		}
		prevT := r.T - 1
		wantPick, wantU := "damp", -1.0
		if prevT%2 == 0 {
			wantPick, wantU = "actor", 1.0
		}
		ex := r.Embody.Dispatched
		if ex.Pick != wantPick || len(ex.Acts) != 1 || ex.Acts[0]["u"] != wantU {
			t.Fatalf("t=%d (prevT=%d): want dispatched pick=%s u=%v, got %+v", r.T, prevT, wantPick, wantU, ex)
		}
	}
}
