package main

import (
	"path/filepath"
	"strconv"
	"strings"
	"testing"
)

func ledger(t *testing.T, dir string) map[string][]string {
	t.Helper()
	out, err := self(filepath.Join(dir, "home"), nil, "view", "ledger")
	if err != nil {
		t.Fatal(err)
	}
	rows := map[string][]string{}
	for _, line := range strings.Split(strings.TrimSpace(string(out)), "\n") {
		f := strings.Split(line, "\t")
		if len(f) != 8 {
			t.Fatalf("a ledger row has %d columns, want 8: %q", len(f), line)
		}
		rows[f[0]] = f
	}
	return rows
}

func num(t *testing.T, s string) float64 {
	t.Helper()
	n, err := strconv.ParseFloat(s, 64)
	if err != nil {
		t.Fatal(err)
	}
	return n
}

const twoSourcesWorld = `#!/usr/bin/env python3
import json, sys
for t in range(12):
    print(json.dumps({"t": t, "src": "ab"[t % 2]}), flush=True)
    sys.stdin.readline()
`

func twoSourcesMind(calmHeader, watchHeader string) string {
	return `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
self make command calm "do nothing" <<'EOF'
#!/bin/sh
# when: always
` + calmHeader + `cat >/dev/null
EOF
self make command watch "watch source a" <<'EOF'
#!/bin/sh
# when: src=a
` + watchHeader + `cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"look"}}'
EOF
`
}

func TestTheLedgerShowsAReflexThatWasWantedButNeverChosen(t *testing.T) {
	dir := folder(t, map[string]string{"world": twoSourcesWorld, "mind": twoSourcesMind("", ""), "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	rows := ledger(t, dir)
	calm, watch := rows["calm"], rows["watch"]
	if watch == nil || num(t, watch[6]) < 4 || watch[7] != "0" {
		t.Fatalf("watch should read wanted N, chosen 0: %v", rows)
	}
	if calm == nil || calm[6] != calm[7] || num(t, calm[6]) < 2*num(t, watch[6])-1 {
		t.Fatalf("calm should be wanted on every state and chosen on each: %v", rows)
	}
	var scored bool
	for _, s := range events(t, dir, "embody.scored") {
		if s["reflex"] == "watch" && s["chosen"] == 0.0 && s["wanted"].(float64) > 0 {
			scored = true
		}
	}
	if !scored {
		t.Fatalf("embody.scored does not carry wanted and chosen: %v", events(t, dir, "embody.scored"))
	}
}

func TestAnExpectationThatAlreadyHeldEarnsNothing(t *testing.T) {
	mind := `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
self make command push "light it" <<'EOF'
#!/bin/sh
# when: !lit
# expect: lit
cat >/dev/null
echo '{"name":"embody.act","payload":{"a":"push"}}'
EOF
self make command stay "keep it lit" <<'EOF'
#!/bin/sh
# when: lit
# expect: lit
cat >/dev/null
EOF
`
	world := `#!/usr/bin/env python3
import json, sys
for t in range(25):
    print(json.dumps({"t": t, "lit": t % 4 != 0}), flush=True)
    sys.stdin.readline()
`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	rows := ledger(t, dir)
	push, stay := rows["push"], rows["stay"]
	if push == nil || num(t, push[1]) == 0 || num(t, push[4]) <= 0.9 {
		t.Fatalf("a bet on a change should earn: %v", rows)
	}
	if stay == nil || stay[1] != "0" || stay[2] != "0" || stay[4] != "0.9" || num(t, stay[3]) == 0 {
		t.Fatalf("a bet that already held should leave precision at 0.9 and count as unbet: %v", rows)
	}
	var surprised bool
	for _, s := range events(t, dir, "embody.surprised") {
		surprised = surprised || s["reflex"] == "stay"
	}
	if !surprised {
		t.Fatal("a missed bet that already held should still surprise")
	}
}
