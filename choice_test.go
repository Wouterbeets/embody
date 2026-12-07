package main

import (
	"encoding/json"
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
		if len(f) != 9 {
			t.Fatalf("a ledger row has %d columns, want 9: %q", len(f), line)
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

func TestAHighWantSpecialistBeatsALowWantCatchAll(t *testing.T) {
	dir := folder(t, map[string]string{"world": twoSourcesWorld, "mind": twoSourcesMind("# want: 0.1\n", "# want: 0.9\n"), "limits.json": `{"stall":1}`})
	runAgent(t, dir)
	rows := ledger(t, dir)
	calm, watch := rows["calm"], rows["watch"]
	if watch == nil || num(t, watch[6]) < 4 || watch[6] != watch[7] {
		t.Fatalf("watch should be chosen on every state it is wanted on: %v", rows)
	}
	if calm == nil || num(t, calm[7]) != num(t, calm[6])-num(t, watch[6]) {
		t.Fatalf("calm should run only where watch does not apply: %v", rows)
	}
}

func TestAWantOutsideZeroToOneIsRefused(t *testing.T) {
	mind := "#!/bin/sh\ncat >/dev/null\nprintf '#!/bin/sh\\n# when: always\\n# want: 2\\ncat >/dev/null\\n' | self make command eager 'want too much'\n"
	world := "#!/bin/sh\nfor t in 1 2; do echo '{\"t\":1}'; read -r reply; done\n"
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": `{"stall":1,"retries":0}`})
	runAgent(t, dir)
	if refused := events(t, dir, "embody.refused"); len(refused) == 0 || !strings.Contains(refused[0]["why"].(string), "from 0 to 1") {
		t.Fatalf("a want of 2 was not refused: %v", refused)
	}
}

func switches(t *testing.T, margin string) int {
	t.Helper()
	mind := `#!/bin/sh
cat >/dev/null
[ -e "$EMBODY_DIR/woken" ] && exit 0
touch "$EMBODY_DIR/woken"
for name in left right; do
self make command $name "bet on a win" <<'EOF'
#!/bin/sh
# when: always
# expect: win
cat >/dev/null
EOF
done
`
	world := `#!/usr/bin/env python3
import json, sys
for t in range(60):
    print(json.dumps({"t": t, "win": False}), flush=True)
    sys.stdin.readline()
`
	limits := `{"stall":1,"surprise":1000` + margin + `}`
	dir := folder(t, map[string]string{"world": world, "mind": mind, "limits.json": limits})
	runAgent(t, dir)
	n, last := 0, ""
	for _, line := range strings.Split(read(t, filepath.Join(dir, "runs", "trace.jsonl")), "\n") {
		var step struct {
			Reflex string `json:"reflex"`
		}
		if json.Unmarshal([]byte(line), &step) != nil || step.Reflex == "" {
			continue
		}
		if last != "" && step.Reflex != last {
			n++
		}
		last = step.Reflex
	}
	return n
}

func TestTheReflexInControlKeepsItUnlessBeatenByAMargin(t *testing.T) {
	held, free := switches(t, ""), switches(t, `,"hold_margin":0`)
	t.Logf("switches with the default margin %d, without one %d", held, free)
	if held > 10 || free < 3*held {
		t.Fatalf("control switched %d times with the default margin and %d times without one", held, free)
	}
}
