package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	_ "embed"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"sort"
	"strconv"
	"strings"
	"time"
)

//go:embed graph.sh
var graphView string

const defaultCraft = `#!/bin/sh
cat <<'EOF'
When your body does not yet meet its open intents, treat the workshop as a scientific lab:
1. Probe safely: deploy a short, bounded live probe guarded by predict + # fallback:, log traces to the workshop, and emit "wake_mind" when done.
2. Model from data: extract exact signs, dynamics, and failure modes from recorded traces, and save verified facts in self.
3. Verify offline: test candidate reflexes against recorded traces or a local simulator before touching the live body.
4. Apply, refine, and sleep: ship with embody apply, watch live performance, and call embody sleep once the body meets its intents cleanly.
EOF
`

func ensureDefaults(dir, home string) error {
	rawEvents, _ := os.ReadFile(filepath.Join(home, "events.jsonl"))
	if !bytes.Contains(rawEvents, []byte(`"name":"craft"`)) {
		if _, err := self(home, []byte(defaultCraft), "make", "view", "craft",
			"how this agent probes, models, and evolves its body (yours to refine)", "--brief"); err != nil {
			return fmt.Errorf("seed craft view: %w", err)
		}
	}
	if goal, err := os.ReadFile(filepath.Join(dir, "goal.md")); err == nil {
		if out, err := self(home, nil, "brief", "intent/"); err == nil && strings.Contains(string(out), "No open intents") {
			text := strings.TrimSpace(string(goal))
			summary := text
			if i := strings.IndexByte(summary, '\n'); i >= 0 {
				summary = strings.TrimSpace(summary[:i])
			}
			summary = strings.TrimLeft(summary, "# ")
			if len(summary) > 120 {
				summary = summary[:117] + "..."
			}
			ev := event("intent.declared", map[string]any{
				"name":        "goal",
				"summary":     summary,
				"description": text,
			})
			if _, err := self(home, ev, "hear"); err != nil {
				return fmt.Errorf("import goal.md as intent/goal: %w", err)
			}
		}
	}
	return nil
}

var header = regexp.MustCompile(`^# (when|expect|within|fallback|deopt|sense|on|resident): \S`)
var headerish = regexp.MustCompile(`^#\s*(when|expect|within|fallback|deopt|sense|on|resident)\s*:`)

type edge struct {
	name     string
	reflex   bool
	when     []string
	expect   []string
	within   string
	sense    bool
	senses   []string
	resident string
	fallback string
	on       string
	deopt    int
	rev      string
}

func (a *agent) path(name string) string {
	return filepath.Join(a.home, "cap", "command", name, "run")
}

func ensureGraphView(home string) error {
	have, _ := os.ReadFile(filepath.Join(home, "cap", "view", "graph", "run"))
	if string(have) == graphView {
		return nil
	}
	_, err := self(home, []byte(graphView), "make", "view", "graph",
		"every reflex and sense, when it applies and what it expects",
		"--brief", "--consumes", "command.declared,script.installed,capability.retired")
	if err != nil {
		return fmt.Errorf("make the graph view: %w", err)
	}
	if usage, _ := self(home, nil, "make"); !strings.Contains(string(usage), "--resident") {
		return fmt.Errorf("the self on PATH is too old for embody: it has no resident commands. Build self from its main branch (github.com/wouterbeets/self) and put it first on PATH")
	}
	return nil
}

func readGraph(home string) (map[string]*edge, string, error) {
	out, err := self(home, nil, "view", "graph")
	if err != nil {
		return nil, "", fmt.Errorf("read the graph: %w", err)
	}
	g := map[string]*edge{}
	for _, line := range strings.Split(string(out), "\n") {
		f := strings.SplitN(line, "\t", 3)
		if len(f) != 3 {
			continue
		}
		e := g[f[0]]
		if e == nil {
			e = &edge{name: f[0]}
			g[f[0]] = e
		}
		switch f[1] {
		case "when":
			e.reflex, e.when = true, append(e.when, strings.Fields(f[2])...)
		case "expect":
			e.expect = append(e.expect, strings.Fields(f[2])...)
		case "within":
			e.within = strings.TrimSpace(f[2])
		case "sense":
			e.sense, e.senses = true, append(e.senses, strings.Fields(f[2])...)
		case "resident":
			e.resident = strings.TrimSpace(f[2])
		case "fallback":
			e.fallback = strings.TrimSpace(f[2])
		case "on":
			e.on = strings.TrimSpace(f[2])
		case "deopt":
			e.deopt, _ = strconv.Atoi(strings.TrimSpace(f[2]))
		}
	}
	return g, fmt.Sprintf("%x", sha256.Sum256(out)), nil
}

func installedScripts(home string) (map[string][]string, error) {
	f, err := os.Open(filepath.Join(home, "events.jsonl"))
	if err != nil {
		return nil, fmt.Errorf("open the log: %w", err)
	}
	defer f.Close()
	scripts := map[string][]string{}
	r := bufio.NewReaderSize(f, 1<<20)
	for {
		line, err := r.ReadBytes('\n')
		if len(line) > 0 {
			var e struct {
				Name    string `json:"name"`
				Payload struct {
					Type   string `json:"type"`
					Name   string `json:"name"`
					Script string `json:"script"`
				} `json:"payload"`
			}
			if json.Unmarshal(line, &e) == nil && e.Payload.Type == "command" {
				switch e.Name {
				case "script.installed":
					scripts[e.Payload.Name] = append(scripts[e.Payload.Name], e.Payload.Script)
				case "capability.retired":
					delete(scripts, e.Payload.Name)
				}
			}
		}
		if err == io.EOF {
			return scripts, nil
		}
		if err != nil {
			return nil, fmt.Errorf("read the log: %w", err)
		}
	}
}

func (a *agent) load() error {
	g, _, err := readGraph(a.home)
	if err != nil {
		return fmt.Errorf("load the graph: %w", err)
	}
	scripts, err := installedScripts(a.home)
	if err != nil {
		return fmt.Errorf("load the installed scripts: %w", err)
	}
	for name, e := range g {
		onDisk, err := os.ReadFile(a.path(name))
		versions := scripts[name]
		if err != nil || len(versions) == 0 || string(onDisk) != versions[len(versions)-1] {
			delete(g, name)
			if !a.tampered[name] {
				a.tampered[name] = true
				a.record("embody.tampered", map[string]any{"name": name, "why": "the installed file is not the script the log installed"})
			}
			continue
		}
		e.rev = fmt.Sprintf("%x", sha256.Sum256(onDisk))[:16]
	}
	a.graph = g
	return nil
}

func lookup(state map[string]any, key string) (any, bool) {
	var v any = state
	for _, part := range strings.Split(key, ".") {
		switch m := v.(type) {
		case map[string]any:
			var ok bool
			if v, ok = m[part]; !ok {
				return nil, false
			}
		case []any:
			i, err := strconv.Atoi(part)
			if err != nil || i < 0 || i >= len(m) {
				return nil, false
			}
			v = m[i]
		default:
			return nil, false
		}
	}
	return v, true
}

func truthy(v any) bool {
	switch v := v.(type) {
	case nil:
		return false
	case bool:
		return v
	case float64:
		return v != 0
	case string:
		return v != ""
	case []any:
		return len(v) > 0
	case map[string]any:
		return len(v) > 0
	}
	return true
}

func number(v any) (float64, bool) {
	switch v := v.(type) {
	case float64:
		return v, true
	case bool:
		if v {
			return 1, true
		}
		return 0, true
	}
	return 0, false
}

func holdsOne(g string, state map[string]any) bool {
	if g == "always" {
		return true
	}
	if i := strings.IndexAny(g, "<>="); i > 0 {
		key, op, rest := g[:i], g[i:i+1], g[i+1:]
		if op != "=" && strings.HasPrefix(rest, "=") {
			op, rest = op+"=", rest[1:]
		}
		var not bool
		if op == "=" {
			key, not = strings.CutSuffix(key, "!")
		}
		v, found := lookup(state, key)
		if !found {
			return false
		}
		if op == "=" {
			if f, ok := v.(float64); ok {
				v = strconv.FormatFloat(f, 'f', -1, 64)
			}
			return slices.Contains(strings.Split(rest, "|"), fmt.Sprint(v)) != not
		}
		have, isNum := number(v)
		want, err := strconv.ParseFloat(rest, 64)
		if !isNum || err != nil {
			return false
		}
		switch op {
		case "<":
			return have < want
		case "<=":
			return have <= want
		case ">":
			return have > want
		}
		return have >= want
	}
	key, neg := strings.CutPrefix(g, "!")
	v, found := lookup(state, key)
	return found && truthy(v) != neg
}

func holds(when []string, state map[string]any) bool {
	for _, g := range when {
		if !holdsOne(g, state) {
			return false
		}
	}
	return true
}

func (a *agent) menu(state map[string]any) []string {
	seen := map[string]bool{}
	for name, e := range a.graph {
		if !e.reflex || e.on != "" || !holds(e.when, state) {
			continue
		}
		if a.deopted[name] {
			if fb := a.graph[e.fallback]; fb != nil && !a.deopted[e.fallback] {
				seen[e.fallback] = true
			}
			continue
		}
		seen[name] = true
	}
	names := make([]string, 0, len(seen))
	for name := range seen {
		names = append(names, name)
	}
	sort.Strings(names)
	return names
}

func sentSince(home string, since time.Time) ([]time.Time, error) {
	f, err := os.Open(filepath.Join(home, "events.jsonl"))
	if os.IsNotExist(err) {
		return nil, nil
	}
	if err != nil {
		return nil, fmt.Errorf("open the log: %w", err)
	}
	defer f.Close()
	var sent []time.Time
	r := bufio.NewReaderSize(f, 1<<20)
	for {
		line, err := r.ReadBytes('\n')
		if bytes.Contains(line, []byte(`"embody.sent"`)) {
			var e struct {
				Name    string                 `json:"name"`
				At      time.Time              `json:"occurred_at"`
				Payload struct{ Counted bool } `json:"payload"`
			}
			if json.Unmarshal(line, &e) == nil && e.Name == "embody.sent" && e.Payload.Counted && e.At.After(since) {
				sent = append(sent, e.At)
			}
		}
		if err == io.EOF {
			return sent, nil
		}
		if err != nil {
			return nil, fmt.Errorf("read the log: %w", err)
		}
	}
}
