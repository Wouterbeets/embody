package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	_ "embed"
	"encoding/json"
	"fmt"
	"io"
	"maps"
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

//go:embed ledger.sh
var ledgerView string

//go:embed init.jsonl
var initial []byte

func ensureInit(dir, home string) error {
	raw, _ := os.ReadFile(filepath.Join(home, "events.jsonl"))
	if bytes.Contains(raw, []byte(`"name":"embody.initialised"`)) {
		return nil
	}
	seed, source := initial, "embody"
	if own, err := os.ReadFile(filepath.Join(dir, "init.jsonl")); err == nil {
		seed, source = own, "init.jsonl"
	}
	have := map[string]bool{}
	for _, line := range bytes.Split(raw, []byte("\n")) {
		var e struct {
			Name    string
			Payload struct{ Name string }
		}
		if json.Unmarshal(line, &e) == nil {
			switch e.Name {
			case "command.declared", "view.declared":
				have[strings.TrimSuffix(e.Name, ".declared")+"/"+e.Payload.Name] = true
			case "brief.prepend":
				have["brief.prepend"] = true
			}
		}
	}
	var keep []byte
	for _, line := range bytes.Split(seed, []byte("\n")) {
		var e struct {
			Name    string
			Payload struct{ Name, Type string }
		}
		if json.Unmarshal(line, &e) != nil {
			continue
		}
		key := ""
		switch e.Name {
		case "command.declared", "view.declared":
			key = strings.TrimSuffix(e.Name, ".declared") + "/" + e.Payload.Name
		case "script.authored":
			key = e.Payload.Type + "/" + e.Payload.Name
		case "brief.prepend":
			key = "brief.prepend"
		}
		if key == "" || !have[key] {
			keep = append(append(keep, bytes.TrimSpace(line)...), '\n')
		}
	}
	keep = append(keep, event("embody.initialised", map[string]any{"from": source})...)
	if _, err := self(home, keep, "hear"); err != nil {
		return fmt.Errorf("seed the body from %s: %w", source, err)
	}
	return nil
}

func ensureDefaults(dir, home string) error {
	if err := ensureInit(dir, home); err != nil {
		return fmt.Errorf("seed the body: %w", err)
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

var header = regexp.MustCompile(`^# (when|expect|within|hold|for|owns|after|every|fallback|sense|on|resident|want): \S`)
var headerish = regexp.MustCompile(`^#\s*(when|expect|within|hold|for|owns|after|every|fallback|sense|on|resident|want)\s*:`)

type edge struct {
	name         string
	reflex       bool
	when         []string
	expect       []string
	within       string
	hold         []string
	holdFor      string
	owns         string
	after        []string
	everySteps   int
	everyDur     time.Duration
	sense        bool
	senses       []string
	resident     string
	fallback     string
	on           string
	rev          string
	want         float64
	expectations []*expectation
}

func (e *edge) slot() string {
	if e.owns != "" {
		return e.owns
	}
	return "world"
}

func (a *agent) path(name string) string {
	return filepath.Join(a.home, "cap", "command", name, "run")
}

func ensureViews(home string) error {
	for _, v := range []struct{ name, script, summary, consumes string }{
		{"graph", graphView, "every reflex and sense, when it applies and what it expects", "command.declared,script.installed,capability.retired"},
		{"ledger", ledgerView, "how often each reflex's bets held in the world: name, kept, missed, unbet (acts that ruled nothing out), precision, rev, wanted (it proposed), chosen (its proposal ran), void (its bets dropped when it was outscored)", "embody.scored"},
	} {
		if have, _ := os.ReadFile(filepath.Join(home, "cap", "view", v.name, "run")); string(have) == v.script {
			continue
		}
		if _, err := self(home, []byte(v.script), "make", "view", v.name, v.summary, "--brief", "--consumes", v.consumes); err != nil {
			return fmt.Errorf("make the %s view: %w", v.name, err)
		}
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
			e = &edge{name: f[0], want: 1}
			g[f[0]] = e
		}
		switch f[1] {
		case "when":
			e.reflex, e.when = true, append(e.when, strings.Fields(f[2])...)
		case "expect":
			e.reflex, e.expect = true, append(e.expect, strings.Fields(f[2])...)
		case "within":
			e.within = strings.TrimSpace(f[2])
		case "hold":
			e.reflex, e.hold = true, append(e.hold, strings.Fields(f[2])...)
		case "for":
			e.holdFor = strings.TrimSpace(f[2])
		case "owns":
			e.reflex, e.owns = true, strings.TrimSpace(f[2])
		case "after":
			e.after = append(e.after, strings.Fields(f[2])...)
		case "every":
			v := strings.TrimSpace(f[2])
			if n, err := strconv.Atoi(v); err == nil && n > 0 {
				e.everySteps = n
			} else if d, err := time.ParseDuration(v); err == nil && d > 0 {
				e.everyDur = d
			}
		case "sense":
			e.sense, e.senses = true, append(e.senses, strings.Fields(f[2])...)
		case "resident":
			e.resident = strings.TrimSpace(f[2])
		case "fallback":
			e.reflex, e.fallback = true, strings.TrimSpace(f[2])
		case "on":
			e.on = strings.TrimSpace(f[2])
		case "want":
			e.reflex = true
			if w, err := strconv.ParseFloat(strings.TrimSpace(f[2]), 64); err == nil && w >= 0 && w <= 1 {
				e.want = w
			}
		}
	}
	for _, e := range g {
		e.expectations = headerExpectations(e)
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

func loadGraph(home string) (map[string]*edge, error) {
	g, _, err := readGraph(home)
	if err != nil {
		return nil, fmt.Errorf("load the graph: %w", err)
	}
	for name, e := range g {
		script, err := os.ReadFile(filepath.Join(home, "cap", "command", name, "run"))
		if err != nil {
			delete(g, name)
			continue
		}
		e.rev = fmt.Sprintf("%x", sha256.Sum256(script))[:16]
	}
	return g, nil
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

func guardRoot(g string) string {
	g = strings.TrimPrefix(g, "!")
	if i := strings.IndexAny(g, "<>="); i > 0 {
		g = strings.TrimSuffix(g[:i], "!")
	}
	if dot := strings.IndexByte(g, '.'); dot > 0 {
		return g[:dot]
	}
	return g
}

func slotOrder(g map[string]*edge) []string {
	order, _ := orderSlots(g)
	return order
}

func orderSlots(g map[string]*edge) (order, cycle []string) {
	deps := map[string]map[string]bool{}
	for _, e := range g {
		if e.reflex && !e.sense && e.on == "" && e.slot() != "world" {
			deps[e.slot()] = map[string]bool{}
		}
	}
	for _, e := range g {
		s := e.slot()
		if !e.reflex || e.sense || e.on != "" || s == "world" {
			continue
		}
		for _, d := range e.after {
			if d != s && deps[d] != nil {
				deps[s][d] = true
			}
		}
		for _, w := range e.when {
			if r := guardRoot(w); r != s && deps[r] != nil {
				deps[s][r] = true
			}
		}
	}
	all := slices.Sorted(maps.Keys(deps))
	placed := map[string]bool{}
	ready := func(s string) bool {
		for d := range deps[s] {
			if !placed[d] {
				return false
			}
		}
		return true
	}
	for len(order) < len(all) {
		next := ""
		for _, s := range all {
			if !placed[s] && ready(s) {
				next = s
				break
			}
		}
		if next == "" {
			for _, s := range all {
				if !placed[s] && next == "" {
					next = s
				}
				if !placed[s] && !slices.Contains(cycle, s) {
					cycle = append(cycle, s)
				}
			}
		}
		order = append(order, next)
		placed[next] = true
	}
	return append(order, "world"), cycle
}

func (a *agent) menu(state map[string]any) []string {
	return a.menuForSlot("world", state)
}

func (a *agent) menuForSlot(slot string, state map[string]any) []string {
	seen := map[string]bool{}
	for name, e := range a.graph {
		if !e.reflex || e.sense || e.on != "" || e.slot() != slot || !holds(e.when, state) {
			continue
		}
		if a.withdrawn[name] {
			if fb := a.graph[e.fallback]; fb != nil && !a.withdrawn[e.fallback] {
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
