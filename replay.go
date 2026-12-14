package main

import (
	"bytes"
	"cmp"
	"encoding/json"
	"fmt"
	"maps"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"time"

	"github.com/wouterbeets/embody/resident"
)

// prepareCheckTry copies s.try into a scratch directory and stages any edits
// from s.body into it, leaving live home/, s.try, and s.body untouched.
func (a *agent) prepareCheckTry(s *session) (string, func(), error) {
	s.mu.Lock()
	tryDir, bodyDir := s.try, s.body
	s.mu.Unlock()
	tmp, err := os.MkdirTemp(a.runs, "check-*")
	if err != nil {
		return "", nil, fmt.Errorf("make check scratch dir: %w", err)
	}
	cleanup := func() { os.RemoveAll(tmp) }
	entries, _ := os.ReadDir(tryDir)
	for _, entry := range entries {
		if out, err := exec.Command("cp", "-a", filepath.Join(tryDir, entry.Name()), tmp).CombinedOutput(); err != nil {
			cleanup()
			return "", nil, fmt.Errorf("copy try for check: %s", resident.Tail(out, 300))
		}
	}
	if err := stageWorkspace(bodyDir, tmp, nil); err != nil {
		cleanup()
		return "", nil, err
	}
	return tmp, cleanup, nil
}

func (a *agent) checkSession() ctlResponse {
	var s *session
	var liveState []byte
	if !a.do(func() {
		s = a.mind
		if len(a.lastPostState) > 0 {
			liveState = bytes.Clone(a.lastPostState)
		} else {
			liveState = bytes.Clone(a.lastState)
		}
	}) {
		return shuttingDown
	}
	if s == nil {
		return ctlResponse{Message: "no mind is awake"}
	}
	tmp, cleanup, err := a.prepareCheckTry(s)
	if err != nil {
		return ctlResponse{Message: "check failed: " + err.Error()}
	}
	defer cleanup()
	s.mu.Lock()
	off, before, env := s.offset, s.graphBefore, slices.Clone(s.env)
	s.mu.Unlock()
	env = replaceEnv(env, "SELF_HOME", tmp)
	raw, _ := os.ReadFile(filepath.Join(tmp, "events.jsonl"))
	c := parseCandidate(raw[min(int64(len(raw)), off):])
	if c.empty() {
		return ctlResponse{OK: true, Message: "check ok: nothing staged in body/ or try/"}
	}
	if bad := a.vet(c, tmp, env, before); bad != "" {
		return ctlResponse{Names: c.names, Message: "check failed: " + bad}
	}
	warnings := checkGuardSchema(tmp, c.commands, liveState)
	msg := "check ok: " + strings.Join(c.names, ", ")
	if len(warnings) > 0 {
		msg += "\nwarnings:\n  - " + strings.Join(warnings, "\n  - ")
	}
	return ctlResponse{OK: true, Names: c.names, Message: msg}
}

func replaceEnv(env []string, key, val string) []string {
	prefix := key + "="
	out := make([]string, 0, len(env)+1)
	for _, e := range env {
		if !strings.HasPrefix(e, prefix) {
			out = append(out, e)
		}
	}
	return append(out, prefix+val)
}

func checkGuardSchema(try string, commands []string, liveState []byte) []string {
	var st map[string]any
	if len(liveState) == 0 || len(commands) == 0 || json.Unmarshal(liveState, &st) != nil {
		return nil
	}
	g, _, err := readGraph(try)
	if err != nil {
		return nil
	}
	slots := ownedSlots(g)
	var warns []string
	for _, name := range commands {
		warns = append(warns, missingGuardFields(g[name], slots, st)...)
	}
	return warns
}

func ownedSlots(g map[string]*edge) map[string]bool {
	slots := map[string]bool{}
	for _, e := range g {
		if e.owns != "" {
			slots[e.owns] = true
		}
	}
	return slots
}

func missingGuardFields(e *edge, slots map[string]bool, st map[string]any) []string {
	if e == nil {
		return nil
	}
	var warns []string
	for _, grd := range e.when {
		if a, ok := grd.test.(among); ok && !a.not {
			for _, v := range a.values {
				if strings.HasPrefix(v, "=") {
					warns = append(warns, fmt.Sprintf("%s: # when: %q uses '==' (embody guards use single '=', so this matches literal %q)", e.name, grd.text, v))
					break
				}
			}
		}
		k, ok := grd.field()
		if !ok || slots[grd.root()] {
			continue
		}
		if _, has := lookup(st, k); !has {
			warns = append(warns, fmt.Sprintf("%s: # when: references %q which is absent from the latest live state", e.name, k))
		}
	}
	return warns
}

func (a *agent) diffSession() ctlResponse {
	var s *session
	if !a.do(func() { s = a.mind }) {
		return shuttingDown
	}
	if s == nil {
		return ctlResponse{Message: "no mind is awake"}
	}
	s.mu.Lock()
	bodyDir, tryDir, off := s.body, s.try, s.offset
	s.mu.Unlock()
	changes, err := diffWorkspace(bodyDir)
	if err != nil {
		return ctlResponse{Message: "diff failed: " + err.Error()}
	}
	raw, _ := os.ReadFile(filepath.Join(tryDir, "events.jsonl"))
	c := parseCandidate(raw[min(int64(len(raw)), off):])
	if len(changes) == 0 && c.empty() {
		return ctlResponse{OK: true, Message: "no uncommitted changes in body/ or try/"}
	}
	var b strings.Builder
	if len(changes) > 0 {
		b.WriteString("workspace (body/):\n")
		for _, ch := range changes {
			fmt.Fprintf(&b, "  %-8s %s/%s\n", ch.Kind, ch.Type, ch.Name)
		}
	}
	if len(c.names) > 0 {
		fmt.Fprintf(&b, "staged in try/: %s\n", strings.Join(c.names, ", "))
	} else if len(c.lines) > 0 {
		fmt.Fprintf(&b, "staged in try/: %d event(s)\n", bytes.Count(c.lines, []byte("\n")))
	}
	return ctlResponse{OK: true, Message: strings.TrimRight(b.String(), "\n")}
}

func (a *agent) resetSession() ctlResponse {
	var s *session
	if !a.do(func() { s = a.mind }) {
		return shuttingDown
	}
	if s == nil {
		return ctlResponse{Message: "no mind is awake"}
	}
	a.installMu.Lock()
	defer a.installMu.Unlock()
	off, graphHash, err := a.syncTry(s.try)
	if err != nil {
		return ctlResponse{Message: "reset try failed: " + err.Error()}
	}
	if err := syncWorkspace(a.home, s.body, a.limits.Protected); err != nil {
		return ctlResponse{Message: "reset body failed: " + err.Error()}
	}
	s.mu.Lock()
	s.offset, s.graphBefore, s.staged = off, graphHash, map[string]string{}
	s.mu.Unlock()
	return ctlResponse{OK: true, Message: "reset body/ and try/ to live home/"}
}

type replayTick struct {
	Step   int                 `json:"step"`
	Senses map[string][]string `json:"senses,omitempty"`
	Slots  []replaySlot        `json:"slots"`
}

type replaySlot struct {
	Slot        string           `json:"slot"`
	Explanation string           `json:"explanation,omitempty"`
	Winner      string           `json:"winner,omitempty"`
	Unsure      bool             `json:"unsure,omitempty"`
	Published   map[string]any   `json:"published,omitempty"`
	Reflexes    []replayProposal `json:"reflexes"`
}

type replayProposal struct {
	Name        string            `json:"name"`
	Matched     bool              `json:"matched"`
	FailedGuard []string          `json:"failed_guards,omitempty"`
	Want        float64           `json:"want,omitempty"`
	Trust       float64           `json:"trust,omitempty"`
	Worth       float64           `json:"worth,omitempty"`
	Acts        []json.RawMessage `json:"acts,omitempty"`
	Expects     []string          `json:"expects,omitempty"`
	AlreadyHeld []string          `json:"already_held_warnings,omitempty"`
	Wake        string            `json:"wake_mind,omitempty"`
	Error       string            `json:"error,omitempty"`
	Us          float64           `json:"us,omitempty"`
}

func (a *agent) replaySession(req ctlRequest) ctlResponse {
	states, s, liveScores, ok := a.gatherReplayInputs(req)
	if !ok {
		return shuttingDown
	}
	if len(states) == 0 {
		return ctlResponse{Message: "no states available to replay (pass --file or wait for a tick)"}
	}
	evalHome, cleanup, err := a.replayHome(s)
	if err != nil {
		return ctlResponse{Message: "replay prepare: " + err.Error()}
	}
	defer cleanup()
	evalA, err := a.newReplayAgent(evalHome, liveScores)
	if err != nil {
		return ctlResponse{Message: "replay load: " + err.Error()}
	}
	defer evalA.pool.Close()
	ticks := make([]replayTick, 0, len(states))
	for i, raw := range states {
		ticks = append(ticks, evalReplayTick(evalA, i+1, raw, req.Reflex))
	}
	if req.JSON {
		b, _ := json.MarshalIndent(ticks, "", "  ")
		return ctlResponse{OK: true, Message: string(b)}
	}
	return ctlResponse{OK: true, Message: formatReplay(ticks)}
}

type savedScore struct {
	rev   string
	score score
}

func (a *agent) gatherReplayInputs(req ctlRequest) ([][]byte, *session, map[string]savedScore, bool) {
	var states [][]byte
	var s *session
	scores := map[string]savedScore{}
	ok := a.do(func() {
		s = a.mind
		for name, e := range a.graph {
			scores[name] = savedScore{rev: e.rev, score: a.reflex(name).score}
		}
		states = a.selectReplayStates(req, s)
	})
	return states, s, scores, ok
}

func (a *agent) selectReplayStates(req ctlRequest, s *session) [][]byte {
	if len(req.States) > 0 {
		out := make([][]byte, 0, len(req.States))
		for _, st := range req.States {
			out = append(out, []byte(st))
		}
		return out
	}
	if req.At == "wake" && s != nil && len(s.state) > 0 {
		return [][]byte{bytes.Clone(s.state)}
	}
	n := min(max(cmp.Or(req.Last, 1), 1), 50)
	var out [][]byte
	for _, f := range a.recentFrames(n) {
		if len(f.RawState) > 0 {
			out = append(out, bytes.Clone(f.RawState))
		} else if len(f.State) > 0 {
			out = append(out, bytes.Clone(f.State))
		}
	}
	if len(out) == 0 && len(a.lastState) > 0 {
		out = append(out, bytes.Clone(a.lastState))
	}
	return out
}

func (a *agent) replayHome(s *session) (string, func(), error) {
	if s == nil {
		return a.home, func() {}, nil
	}
	return a.prepareCheckTry(s)
}

func (a *agent) newReplayAgent(home string, liveScores map[string]savedScore) (*agent, error) {
	g, err := loadGraph(home)
	if err != nil {
		return nil, err
	}
	ev := &agent{
		dir: a.dir, home: home, playground: a.playground, runs: a.runs, limits: a.limits,
		free: a.free, graph: g, slots: slotOrder(g),
		pool:       resident.NewPool(a.playground, []string{"SELF_HOME=" + home}),
		reflexes:   map[string]*reflexState{},
		slotStates: map[string]*slotState{},
		control:    map[slotSubject]string{},
		misses:     newSurprise(),
		owed:       map[owedKey]*bet{},
		due:        map[int][]bet{},
		tissue:     newTissue(fieldConfig{}, g),
	}
	for name, e := range g {
		if prev, ok := liveScores[name]; ok && prev.rev == e.rev {
			ev.reflex(name).score = prev.score
		}
	}
	return ev, nil
}

func evalReplayTick(ev *agent, idx int, rawLine []byte, filter string) replayTick {
	rt := replayTick{Step: idx, Senses: map[string][]string{}}
	var state map[string]any
	if json.Unmarshal(rawLine, &state) != nil {
		return rt
	}
	ev.step++
	line := evalReplaySenses(ev, state, rawLine, rt.Senses)
	for _, slot := range ev.slots {
		rs, nextLine := evalReplaySlot(ev, slot, state, line, filter)
		line = nextLine
		rt.Slots = append(rt.Slots, rs)
	}
	return rt
}

func evalReplaySenses(ev *agent, state map[string]any, line []byte, out map[string][]string) []byte {
	changed := false
	ev.sensed = map[string]bool{}
	for _, name := range slices.Sorted(maps.Keys(ev.graph)) {
		e := ev.graph[name]
		if !e.sense || !holdsAll(e.senses, state, nil) {
			continue
		}
		seen, err := ev.look(e, state, line)
		if err != nil {
			out[name] = []string{"ERROR: " + err.Error()}
			continue
		}
		var added []string
		for k, v := range seen {
			if _, world := state[k]; !world || ev.sensed[k] {
				state[k], ev.sensed[k] = v, true
				added = append(added, k)
			}
		}
		slices.Sort(added)
		out[name] = added
		changed = true
	}
	if changed {
		line, _ = json.Marshal(state)
	}
	return line
}

func evalReplaySlot(ev *agent, slot string, state map[string]any, line []byte, filter string) (replaySlot, []byte) {
	rs := replaySlot{Slot: slot}
	var props []*proposal
	for _, name := range slices.Sorted(maps.Keys(ev.graph)) {
		e := ev.graph[name]
		if !e.onMenu() || e.slot() != slot || (filter != "" && name != filter) {
			continue
		}
		var ep []*proposal
		var rp []replayProposal
		rp, ep, line = evalReplayEdge(ev, e, state, line)
		rs.Reflexes = append(rs.Reflexes, rp...)
		props = append(props, ep...)
	}
	if len(props) > 0 {
		chosen, unsure := ev.choose(slot, props, state, line)
		rs.Winner, rs.Unsure = chosen.e.name, unsure
		key := slotSubject{slot, subjectOf(state)}
		rs.Explanation = explainChoice(chosen, props, ev.control[key], ev.limits.HoldMargin)
		ev.control[key] = rs.Winner
		if !isWorldSlot(slot) {
			line = ev.publish(slot, chosen, state, line)
			rs.Published = ev.slot(slot).frame
		}
	}
	return rs, line
}

func explainChoice(pick *proposal, props []*proposal, held string, margin float64) string {
	score := func(p *proposal) string {
		return fmt.Sprintf("%s %.4g × %.4g = %.4g", p.e.name, p.want, p.trust, p.worth())
	}
	first, other := topTwo(props)
	if first != pick {
		other = first
	}
	text := "want × trust: winner " + score(pick)
	if other != nil {
		text += "; runner-up " + score(other)
	}
	text += fmt.Sprintf("; hold_margin=%g", margin)
	if held != "" && held == pick.e.name && first != pick {
		text += " (incumbent retained within margin)"
	}
	return text
}

func evalReplayEdge(ev *agent, e *edge, state map[string]any, line []byte) ([]replayProposal, []*proposal, []byte) {
	if fails := failedGuards(e.when, state); len(fails) > 0 {
		return []replayProposal{{Name: e.name, Matched: false, FailedGuard: fails}}, nil, line
	}
	t0 := time.Now()
	p, err := ev.propose(e, state, line)
	us := float64(time.Since(t0).Nanoseconds()) / 1000.0
	if err != nil {
		return []replayProposal{{Name: e.name, Matched: true, Error: err.Error(), Us: us}}, nil, line
	}
	rp := []replayProposal{summarizeReplayProp(ev, p, state, us)}
	if p.want > 0 {
		return rp, []*proposal{p}, line
	}
	return rp, nil, line
}

func failedGuards(gs []guard, state map[string]any) []string {
	var fails []string
	for _, g := range gs {
		if !g.holds(state, nil) {
			fails = append(fails, g.explain(state, nil))
		}
	}
	return fails
}

func summarizeReplayProp(ev *agent, p *proposal, state map[string]any, us float64) replayProposal {
	trust := ev.trustOf(p)
	rp := replayProposal{
		Name: p.e.name, Matched: true, Want: p.want,
		Trust: math.Round(trust*1000) / 1000,
		Worth: math.Round(p.want*trust*1000) / 1000,
		Acts:  p.acts, Wake: p.wake, Us: math.Round(us*10) / 10,
	}
	for _, x := range p.expects {
		claim := x.String() + x.span()
		if x.ID != "" {
			claim = fmt.Sprintf("[id=%s skill=%s] %s", x.ID, cmp.Or(x.Skill, p.e.name), claim)
		} else if p.e.fallback != "" && (x.within.steps > 1 || x.within.dur > 0 || x.At > 1) {
			claim += " (one-act retry; for continuous control see embody help skills)"
		}
		rp.Expects = append(rp.Expects, claim)
		snap := x.snapshot(state)
		holds, _ := x.settle(state, snap)
		if (x.At > 0 || !x.Hold) && holds && (x.By == 0 || x.evident(state)) {
			rp.AlreadyHeld = append(rp.AlreadyHeld, x.String()+" (ALREADY HOLDS -> will settle unbet!)")
		}
	}
	return rp
}

func formatReplay(ticks []replayTick) string {
	var b strings.Builder
	for _, tk := range ticks {
		fmt.Fprintf(&b, "=== replay tick %d ===\n", tk.Step)
		if len(tk.Senses) > 0 {
			b.WriteString("  senses:\n")
			for _, name := range slices.Sorted(maps.Keys(tk.Senses)) {
				fmt.Fprintf(&b, "    %s -> [%s]\n", name, strings.Join(tk.Senses[name], ", "))
			}
		}
		for _, sl := range tk.Slots {
			unsure := ""
			if sl.Unsure {
				unsure = " [UNSURE/TIE]"
			}
			fmt.Fprintf(&b, "  slot %s: winner=%s%s\n", sl.Slot, cmp.Or(sl.Winner, "(none)"), unsure)
			if sl.Explanation != "" {
				fmt.Fprintf(&b, "    %s\n", sl.Explanation)
			}
			for _, r := range sl.Reflexes {
				formatReplayProposal(&b, r)
			}
		}
	}
	return strings.TrimRight(b.String(), "\n")
}

func formatReplayProposal(b *strings.Builder, r replayProposal) {
	if !r.Matched {
		fmt.Fprintf(b, "    %-18s SKIP  guards failed: %s\n", r.Name, strings.Join(r.FailedGuard, "; "))
		return
	}
	if r.Error != "" {
		fmt.Fprintf(b, "    %-18s ERR   %s\n", r.Name, r.Error)
		return
	}
	acts := "[]"
	if len(r.Acts) > 0 {
		raw, _ := json.Marshal(r.Acts)
		acts = string(raw)
		if len(acts) > 90 {
			acts = acts[:90] + "…"
		}
	}
	fmt.Fprintf(b, "    %-18s want=%.2f trust=%.3f worth=%.3f (%.0fus) acts=%s\n",
		r.Name, r.Want, r.Trust, r.Worth, r.Us, acts)
	for _, ex := range r.Expects {
		fmt.Fprintf(b, "      expect: %s\n", ex)
	}
	for _, w := range r.AlreadyHeld {
		fmt.Fprintf(b, "      WARN: %s\n", w)
	}
}
