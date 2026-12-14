package main

import (
	"bufio"
	"bytes"
	"cmp"
	"crypto/sha256"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"maps"
	"math"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/wouterbeets/embody/resident"
)

//go:embed graph.sh
var graphView string

//go:embed ledger.sh
var ledgerView string

//go:embed init.jsonl
var initial []byte

// logEvent is a line of a self log, or of a seed for one.
type logEvent struct {
	Name    string    `json:"name"`
	At      time.Time `json:"occurred_at"`
	Payload struct {
		Type    string `json:"type"`
		Name    string `json:"name"`
		Script  string `json:"script"`
		Counted bool   `json:"counted"`
	} `json:"payload"`
}

// seeds names what an event gives a body, so that a seed is not laid over
// what the body already has.
func (e logEvent) seeds() string {
	switch e.Name {
	case "command.declared", "view.declared":
		return strings.TrimSuffix(e.Name, ".declared") + "/" + e.Payload.Name
	case "script.authored":
		return e.Payload.Type + "/" + e.Payload.Name
	case "brief.prepend":
		return e.Name
	}
	return ""
}

// eachEvent calls f with every event in home's log whose line mentions the
// given text, oldest first. A home with no log yet has no events.
func eachEvent(home, mention string, f func(logEvent)) error {
	file, err := os.Open(filepath.Join(home, "events.jsonl"))
	if errors.Is(err, fs.ErrNotExist) {
		return nil
	}
	if err != nil {
		return fmt.Errorf("open the log: %w", err)
	}
	defer file.Close()
	lines := bufio.NewScanner(file)
	lines.Buffer(make([]byte, 1<<20), 1<<30)
	for lines.Scan() {
		var e logEvent
		if bytes.Contains(lines.Bytes(), []byte(mention)) && json.Unmarshal(lines.Bytes(), &e) == nil {
			f(e)
		}
	}
	if err := lines.Err(); err != nil {
		return fmt.Errorf("read the log: %w", err)
	}
	return nil
}

// ensureInit seeds a body once, from the agent's init.jsonl or embody's own,
// leaving out whatever the body already declares.
func ensureInit(dir, home string) error {
	seeded, have := false, map[string]bool{}
	err := eachEvent(home, `"name":"embody.initialised"`, func(e logEvent) {
		if e.Name == "embody.initialised" {
			seeded = true
		}
	})
	if err == nil && !seeded {
		err = eachEvent(home, "", func(e logEvent) {
			if e.Name != "script.authored" { // a script in the log declares nothing by itself
				have[e.seeds()] = true
			}
		})
	}
	if err != nil || seeded {
		return err
	}
	delete(have, "")
	seed, source := initial, "embody"
	if own, err := os.ReadFile(filepath.Join(dir, "init.jsonl")); err == nil {
		seed, source = own, "init.jsonl"
	}
	var keep []byte
	for _, line := range bytes.Split(seed, []byte("\n")) {
		var e logEvent
		if json.Unmarshal(line, &e) == nil && !have[e.seeds()] {
			keep = append(append(keep, bytes.TrimSpace(line)...), '\n')
		}
	}
	keep = append(keep, event("embody.initialised", map[string]any{"from": source})...)
	if _, err := self(home, keep, "hear"); err != nil {
		return fmt.Errorf("seed the body from %s: %w", source, err)
	}
	return nil
}

// ensureDefaults seeds the body and, for an agent that still keeps a goal.md,
// turns it into intent/goal when the body has no open intent.
func ensureDefaults(dir, home string) error {
	if err := ensureInit(dir, home); err != nil {
		return fmt.Errorf("seed the body: %w", err)
	}
	if goal, err := os.ReadFile(filepath.Join(dir, "goal.md")); err == nil {
		return importGoal(home, strings.TrimSpace(string(goal)))
	}
	return nil
}

func importGoal(home, text string) error {
	if intents, err := self(home, nil, "brief", "intent/"); err != nil || !strings.Contains(string(intents), "No open intents") {
		return nil
	}
	summary, _, _ := strings.Cut(text, "\n")
	summary = strings.TrimLeft(strings.TrimSpace(summary), "# ")
	if len(summary) > 120 {
		summary = summary[:117] + "..."
	}
	ev := event("intent.declared", map[string]any{"name": "goal", "summary": summary, "description": text})
	if _, err := self(home, ev, "hear"); err != nil {
		return fmt.Errorf("import goal.md as intent/goal: %w", err)
	}
	return nil
}

// An edge is a command of the body as the loop sees it: what its header says
// about when it applies, what it bets, and where it sits.
type edge struct {
	name         string
	reflex       bool
	when         []guard
	expect       []string
	within       string
	hold         []string
	holdFor      string
	owns         string
	after        []string
	every        span
	sense        bool
	senses       []guard
	resident     resident.Protocol
	fallback     string
	on           string
	rev          string
	want         float64
	expectations []*expectation
	isTree       bool
	tree         treeNode
	treeErr      string
	pos          []float64
	treeSlot     string // inherited output slot of an unqualified tree leaf
	async        bool
	runPath      string
}

func (e *edge) slot() string { return cmp.Or(e.owns, e.treeSlot, "world") }

func isWorldSlot(slot string) bool {
	return slot == "world" || strings.HasPrefix(slot, "world.")
}

// onMenu reports whether the loop asks e for proposals: it is a reflex, not a
// sense, and not the handler of a world event.
func (e *edge) onMenu() bool { return e.reflex && !e.sense && e.on == "" }

// headerFields is what each header line of a script says about its edge.
var headerFields = map[string]func(e *edge, v string){
	"when": func(e *edge, v string) {
		e.reflex, e.when = true, append(e.when, parseGuards(false, strings.Fields(v)...)...)
	},
	"expect": func(e *edge, v string) { e.reflex, e.expect = true, append(e.expect, strings.Fields(v)...) },
	"within": func(e *edge, v string) { e.within = v },
	"hold":   func(e *edge, v string) { e.reflex, e.hold = true, append(e.hold, strings.Fields(v)...) },
	"for":    func(e *edge, v string) { e.holdFor = v },
	"owns":   func(e *edge, v string) { e.reflex, e.owns = true, v },
	"after":  func(e *edge, v string) { e.after = append(e.after, strings.Fields(v)...) },
	"every": func(e *edge, v string) {
		sp, _ := parseSpan(v) // one line may give states and another time: either makes the slot due
		e.every = span{cmp.Or(sp.steps, e.every.steps), cmp.Or(sp.dur, e.every.dur)}
	},
	"fallback": func(e *edge, v string) { e.reflex, e.fallback = true, v },
	"sense": func(e *edge, v string) {
		e.sense, e.senses = true, append(e.senses, parseGuards(false, strings.Fields(v)...)...)
	},
	"on":       func(e *edge, v string) { e.on = v },
	"resident": func(e *edge, v string) { e.resident = resident.Protocol(v) },
	"want": func(e *edge, v string) {
		e.reflex = true
		if w, err := strconv.ParseFloat(v, 64); err == nil && w >= 0 && w <= 1 {
			e.want = w
		}
	},
	"tree": func(e *edge, _ string) {
		e.reflex, e.isTree = true, true
	},
	"pos": func(e *edge, v string) {
		var coords []float64
		for _, tok := range strings.Fields(v) {
			if f, err := strconv.ParseFloat(tok, 64); err == nil && !math.IsNaN(f) && !math.IsInf(f, 0) {
				coords = append(coords, f)
			}
		}
		if len(coords) > 0 {
			e.pos = coords
		}
	},
	"async": func(e *edge, _ string) {
		e.reflex, e.async = true, true
	},
}

var (
	headerNames = strings.Join(slices.Sorted(maps.Keys(headerFields)), "|")
	header      = regexp.MustCompile(`^# (` + headerNames + `): \S`)
	headerish   = regexp.MustCompile(`^#\s*(` + headerNames + `)\s*:`)
)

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
		return errors.New("the self on PATH is too old for embody: it has no resident commands. Build self from its main branch (github.com/wouterbeets/self) and put it first on PATH")
	}
	return nil
}

// readGraph reads the body's commands from its graph view, with a hash that
// changes when the body does.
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
		if g[f[0]] == nil {
			g[f[0]] = &edge{name: f[0], want: 1}
		}
		if set := headerFields[f[1]]; set != nil {
			set(g[f[0]], strings.TrimSpace(f[2]))
		}
	}
	for _, e := range g {
		e.expectations = headerExpectations(e)
	}
	attachTrees(home, g)
	inheritTreeSlots(g)
	return g, fmt.Sprintf("%x", sha256.Sum256(out)), nil
}

// attachTrees parses every # tree: command's script and registers any pure
// skill leaves it references so they can run under the tree without headers.
func attachTrees(home string, g map[string]*edge) {
	for _, name := range slices.Sorted(maps.Keys(g)) {
		e := g[name]
		if !e.isTree {
			continue
		}
		script, err := os.ReadFile(filepath.Join(home, "cap", "command", name, "run"))
		if err != nil {
			e.treeErr = err.Error()
			continue
		}
		body, ok := extractTreeBody(string(script))
		if !ok {
			e.treeErr = "missing # tree: body"
			continue
		}
		n, perr := parseTree(body)
		if perr != nil {
			e.treeErr = perr.Error()
			continue
		}
		e.tree = n
	}
	for _, e := range g {
		if e.tree == nil {
			continue
		}
		for _, ref := range treeRefs(e.tree) {
			if g[ref] != nil {
				continue
			}
			if _, err := os.Stat(filepath.Join(home, "cap", "command", ref, "run")); err == nil {
				g[ref] = &edge{name: ref, want: 1}
			}
		}
	}
}

// loadGraph is the graph of the commands that are installed, each with the
// revision of its script.
func loadGraph(home string) (map[string]*edge, error) {
	g, _, err := readGraph(home)
	if err != nil {
		return nil, fmt.Errorf("load the graph: %w", err)
	}
	for name, e := range g {
		runPath := filepath.Join(home, "cap", "command", name, "run")
		script, err := os.ReadFile(runPath)
		if err != nil {
			delete(g, name)
			continue
		}
		e.runPath = runPath
		e.rev = fmt.Sprintf("%x", sha256.Sum256(script))[:16]
	}
	return g, nil
}

func slotOrder(g map[string]*edge) []string {
	order, _ := orderSlots(g)
	return order
}

// orderSlots puts each slot after the slots its reflexes wait on, by # after:
// or by reading them in # when:, and world slots last. Slots that wait on each
// other are placed anyway, and returned as the cycle.
func orderSlots(g map[string]*edge) ([]string, []string) {
	deps := map[string][]string{}
	worldSlots := map[string]bool{}
	for _, e := range g {
		if !e.onMenu() {
			continue
		}
		s := e.slot()
		if isWorldSlot(s) {
			worldSlots[s] = true
			continue
		}
		deps[s] = append(deps[s], e.after...)
		for _, w := range e.when {
			deps[s] = append(deps[s], w.root())
		}
		if e.tree != nil {
			deps[s] = append(deps[s], treeGuardRoots(e.tree)...)
		}
	}
	placed := map[string]bool{}
	waits := func(s string) bool {
		return slices.ContainsFunc(deps[s], func(d string) bool {
			_, isSlot := deps[d]
			return isSlot && d != s && !placed[d]
		})
	}
	var order, cycle []string
	for open := slices.Sorted(maps.Keys(deps)); len(open) > 0; {
		i := slices.IndexFunc(open, func(s string) bool { return !waits(s) })
		if i < 0 {
			i = 0
			cycle = append(cycle, slices.DeleteFunc(slices.Clone(open), func(s string) bool { return slices.Contains(cycle, s) })...)
		}
		order = append(order, open[i])
		placed[open[i]] = true
		open = slices.Delete(open, i, i+1)
	}
	if len(worldSlots) == 0 {
		return append(order, "world"), cycle
	}
	return append(order, slices.Sorted(maps.Keys(worldSlots))...), cycle
}

// graphCache holds precomputed per-slot menus, senses, event handlers, and
// fallback targets derived from agent.graph so the hot tick loop avoids
// rescanning the graph or walking trees on every state.
type graphCache struct {
	ptr             uintptr
	size            int
	senses          []*edge
	slotEdges       map[string][]*edge
	fallbackTargets map[string]bool
	eventHandlers   map[string][]*edge
	hasTrees        bool
}

func (a *agent) cache() *graphCache {
	ptr := reflect.ValueOf(a.graph).Pointer()
	if a.gcache != nil && a.gcache.ptr == ptr && a.gcache.size == len(a.graph) {
		return a.gcache
	}
	a.gcache = buildGraphCache(a.graph, ptr)
	return a.gcache
}

func buildGraphCache(g map[string]*edge, ptr uintptr) *graphCache {
	c := &graphCache{
		ptr:             ptr,
		size:            len(g),
		slotEdges:       map[string][]*edge{},
		fallbackTargets: map[string]bool{},
		eventHandlers:   map[string][]*edge{},
		hasTrees:        hasTree(g),
	}
	piped := map[string]bool{}
	if c.hasTrees {
		piped = treePipeSenses(g)
	}
	names := slices.Sorted(maps.Keys(g))
	ownedBySlot := map[string]map[string]bool{}
	for _, name := range names {
		e := g[name]
		if e.fallback != "" {
			c.fallbackTargets[e.fallback] = true
		}
		if e.sense && !piped[name] {
			c.senses = append(c.senses, e)
		}
		if e.on != "" {
			c.eventHandlers[e.on] = append(c.eventHandlers[e.on], e)
		}
		if !e.onMenu() {
			continue
		}
		slot := e.slot()
		if c.hasTrees {
			owned, ok := ownedBySlot[slot]
			if !ok {
				owned = treeOwned(g, slot)
				ownedBySlot[slot] = owned
			}
			if owned[name] {
				continue
			}
		}
		c.slotEdges[slot] = append(c.slotEdges[slot], e)
	}
	if c.hasTrees {
		for _, name := range names {
			if treeIsFallbackTarget(g, name) {
				c.fallbackTargets[name] = true
			}
		}
	}
	return c
}

// menuForSlot is the reflexes of a slot whose guards hold, each withdrawn one
// replaced by its fallback, in name order.
func (a *agent) menuForSlot(slot string, state map[string]any) []string {
	return a.menuForSlotFrame(slot, &frame{m: state})
}

func (a *agent) menuForSlotFrame(slot string, f *frame) []string {
	edges := a.cache().slotEdges[slot]
	if len(edges) == 0 {
		return nil
	}
	admitted := a.admittedBuf[:0]
	replaced := false
	for _, e := range edges {
		if !holdsAllFrame(e.when, f, nil) {
			continue
		}
		if !a.off(e.name) {
			admitted = append(admitted, e.name)
		} else if fb := a.standIn(e.name); fb != nil {
			admitted = append(admitted, fb.name)
			replaced = true
		}
	}
	if replaced {
		slices.Sort(admitted)
		admitted = slices.Compact(admitted)
	}
	a.admittedBuf = admitted
	return admitted
}

// sentSince is when each counted act was sent since the given time, for the
// daily limit.
func sentSince(home string, since time.Time) ([]time.Time, error) {
	var sent []time.Time
	err := eachEvent(home, `"embody.sent"`, func(e logEvent) {
		if e.Name == "embody.sent" && e.Payload.Counted && e.At.After(since) {
			sent = append(sent, e.At)
		}
	})
	return sent, err
}
