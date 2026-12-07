package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"maps"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
)

type candidate struct {
	lines       []byte
	names       []string
	commands    []string
	declaredCmd map[string]bool
	retired     map[string]bool
	resProto    map[string]string
	bad         string
}

type thought struct {
	why, bad string
	c        candidate
}

type wakeNotice struct {
	source, cause, why string
	state              []byte
}

var impasses = []string{"empty", "failed", "surprised", "unsure"}

func caused(cause string, p map[string]any) map[string]any {
	if slices.Contains(impasses, cause) {
		p["cause"], p["impasse"] = "impasse", cause
	} else {
		p["cause"] = cause
	}
	return p
}

type session struct {
	mu          sync.Mutex
	cmd         *exec.Cmd
	ctx         context.Context
	sendCh      chan []byte
	closed      bool
	slept       bool
	reaped      bool
	source, why string
	cause       string
	state       []byte
	refused     string
	attempt     int
	try         string
	offset      int64
	graphBefore string
	env         []string
	lastSent    map[string]time.Time
	lastWhy     map[string]string
	log         string
	clocked     time.Time
}

func (s *session) quietSince() (time.Time, bool) {
	s.mu.Lock()
	path := s.log
	s.mu.Unlock()
	if path == "" {
		return time.Time{}, false
	}
	fi, err := os.Stat(path)
	if err != nil {
		return time.Time{}, false
	}
	return fi.ModTime(), true
}

var (
	warmSleepGrace = 60 * time.Second
	warmTermGrace  = 5 * time.Second
)

func duration(s string, fallback time.Duration) time.Duration {
	if d, err := time.ParseDuration(s); err == nil && d > 0 {
		return d
	}
	return fallback
}

func sleepCtx(ctx context.Context, d time.Duration) bool {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return false
	case <-t.C:
		return true
	}
}

func headerSays(path, want string) bool {
	raw, _ := os.ReadFile(path)
	for _, line := range strings.Split(string(raw[:min(len(raw), 2048)]), "\n") {
		if line != "" && !strings.HasPrefix(line, "#") {
			break
		}
		if strings.TrimSpace(line) == want {
			return true
		}
	}
	return false
}

func mindWantsStream(path string) bool { return headerSays(path, "# mode: stream") }

func (a *agent) mindful() bool {
	return exists(filepath.Join(a.dir, "mind")) && !exists(filepath.Join(a.dir, "off-mind")) && !exists(filepath.Join(a.dir, "off"))
}

func (a *agent) retries() int {
	if a.limits.Retries != nil {
		return *a.limits.Retries
	}
	return 1
}

func (a *agent) announce(cause, why string, state []byte, refused string) bool {
	a.flush()
	today, _ := filepath.Glob(filepath.Join(a.runs, time.Now().UTC().Format("20060102")+"T*.mind"))
	if a.limits.MindPerDay > 0 && len(today) >= a.limits.MindPerDay {
		a.record("embody.refused", map[string]any{"why": fmt.Sprintf("the mind was already woken %d times today", len(today))})
		return false
	}
	a.record("embody.woke", caused(cause, map[string]any{"why": why, "state": json.RawMessage(state), "refused": refused}))
	a.lastWake = a.step
	a.lastWakeAt = time.Now()
	return true
}

func (a *agent) callFrom(source, cause, why string, state []byte, urgent bool) {
	if !a.mindful() {
		return
	}
	if a.mind == nil {
		a.startMind(source, cause, why, state, "", 0)
	} else if !a.inject(source, cause, why, state, urgent) {
		a.queue(source, cause, why, state)
	}
}

func (a *agent) wake(source, cause, why string, state []byte) bool {
	n := a.installs
	a.callFrom(source, cause, why, state, true)
	for a.mind != nil {
		(<-a.inbox)()
	}
	return a.installs > n
}

func (a *agent) queue(source, cause, why string, state []byte) {
	st := slices.Clone(state)
	for i, n := range a.later {
		if (source != "" && n.source == source) || (source == "" && n.why == why) {
			a.later[i] = wakeNotice{source, cause, why, st}
			return
		}
	}
	a.later = append(a.later, wakeNotice{source, cause, why, st})
	a.record("embody.alert", caused(cause, map[string]any{"source": source, "why": why, "state": json.RawMessage(state), "step": a.step}))
}

func (a *agent) popLater() (cause, why string, state []byte) {
	var whys []string
	for _, n := range a.later {
		if n.why != "" && !slices.Contains(whys, n.why) {
			whys = append(whys, n.why)
		}
		if len(n.state) > 0 {
			state = n.state
		}
		if cause == "" || (slices.Contains(impasses, n.cause) && !slices.Contains(impasses, cause)) {
			cause = n.cause
		}
	}
	a.later = nil
	return cause, strings.Join(whys, "\n"), state
}

func (a *agent) inject(source, cause, why string, state []byte, urgent bool) bool {
	s := a.mind
	s.mu.Lock()
	if s.closed {
		s.mu.Unlock()
		return false
	}
	same, recent := s.lastWhy[source] == why, time.Since(s.lastSent[source]) < 5*time.Second
	if (!urgent && (same || recent)) || (urgent && same && recent) {
		s.mu.Unlock()
		return true
	}
	s.lastWhy[source], s.lastSent[source] = why, time.Now()
	s.mu.Unlock()
	a.record("embody.alert", caused(cause, map[string]any{"source": source, "why": why, "state": json.RawMessage(state), "step": a.step}))
	s.send("surprise", source, cause, why, state, fmt.Sprintf("## Live update from your body\n\n%s\n\nCurrent state:\n\n%s\n", why, state))
	return true
}

func (s *session) send(kind, source, cause, why string, state []byte, prompt string) {
	msg, _ := json.Marshal(caused(cause, map[string]any{"kind": kind, "source": source, "why": why, "state": json.RawMessage(state), "prompt": prompt}))
	s.mu.Lock()
	defer s.mu.Unlock()
	if !s.closed {
		select {
		case s.sendCh <- append(msg, '\n'):
		default:
		}
	}
}

func (s *session) closeStdin() {
	s.mu.Lock()
	defer s.mu.Unlock()
	if !s.closed && s.sendCh != nil {
		close(s.sendCh)
	}
	s.closed = true
}

func (a *agent) startMind(source, cause, why string, state []byte, refused string, attempt int) {
	if !a.announce(cause, why, state, refused) {
		return
	}
	if len(state) == 0 {
		state = []byte("{}")
	}
	s := &session{source: source, cause: cause, why: why, state: slices.Clone(state), refused: refused, attempt: attempt,
		try: filepath.Join(a.dir, "try"), closed: !a.limits.WarmMind,
		lastSent: map[string]time.Time{source: time.Now()}, lastWhy: map[string]string{source: why}}
	if a.limits.WarmMind {
		s.sendCh = make(chan []byte, 64)
	}
	a.mind = s
	go a.live(s)
}

func (a *agent) live(s *session) {
	err := a.spawnMind(s)
	s.mu.Lock()
	reaped := s.reaped
	s.mu.Unlock()
	var t *thought
	var g map[string]*edge
	if err == nil || reaped {
		err = nil
		t, g = a.install(s)
	}
	a.do(func() { a.ended(s, t, g, err) })
}

func (a *agent) spawnMind(s *session) error {
	off, graphHash, err := a.syncTry(s.try)
	if err != nil {
		return fmt.Errorf("could not copy the body: %w", err)
	}
	prompt := a.buildPrompt(s.try, s.cause, s.why, s.state, s.refused)
	stamp := filepath.Join(a.runs, time.Now().UTC().Format("20060102T150405.000"))
	os.WriteFile(stamp+".prompt", []byte(prompt), 0o644)
	log, err := os.Create(stamp + ".mind")
	if err != nil {
		return fmt.Errorf("open the mind's log: %w", err)
	}
	defer log.Close()
	env := append(os.Environ(), "SELF_HOME="+s.try, "EMBODY_LIVE="+a.home, "EMBODY_DIR="+a.dir, "EMBODY_SOCK="+a.sock)
	if exe, err := os.Executable(); err == nil {
		env = append(env, "PATH="+filepath.Dir(exe)+":"+os.Getenv("PATH"))
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	cmd := exec.Command(filepath.Join(a.dir, "mind"))
	cmd.Dir, cmd.Env, cmd.Stdout, cmd.Stderr = a.work, env, log, log
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	stdin, err := cmd.StdinPipe()
	if err != nil {
		return fmt.Errorf("the mind's stdin: %w", err)
	}
	if err := cmd.Start(); err != nil {
		return fmt.Errorf("start the mind: %w", err)
	}
	s.mu.Lock()
	s.cmd, s.ctx, s.offset, s.graphBefore, s.env, s.log = cmd, ctx, off, graphHash, env, log.Name()
	s.mu.Unlock()
	go s.feed(stdin, prompt)
	go a.deadline(s, duration(a.limits.MindTimeout, 30*time.Minute))
	if err := cmd.Wait(); err != nil {
		return fmt.Errorf("%w; see %s", err, log.Name())
	}
	return nil
}

func (s *session) feed(stdin io.WriteCloser, prompt string) {
	defer stdin.Close()
	if s.sendCh == nil {
		io.WriteString(stdin, prompt)
		return
	}
	msg, _ := json.Marshal(caused(s.cause, map[string]any{"kind": "wake", "source": s.source, "why": s.why, "state": json.RawMessage(s.state), "prompt": prompt}))
	if _, err := stdin.Write(append(msg, '\n')); err != nil {
		return
	}
	for b := range s.sendCh {
		if _, err := stdin.Write(b); err != nil {
			return
		}
	}
}

func (a *agent) deadline(s *session, timeout time.Duration) {
	grace := time.Duration(0)
	if s.sendCh != nil {
		grace = 30 * time.Second
		if timeout >= 2*time.Minute {
			if !sleepCtx(s.ctx, timeout-time.Minute) {
				return
			}
			s.send("surprise", "embody", "clock", "session time limit approaching (60s left): run embody apply for any staged changes, save key facts, and call embody sleep", nil, "")
			timeout = time.Minute
		}
	}
	if sleepCtx(s.ctx, timeout) {
		s.closeStdin()
		a.reap(s, grace)
	}
}

func (a *agent) reap(s *session, grace time.Duration) {
	s.mu.Lock()
	cmd, ctx := s.cmd, s.ctx
	s.mu.Unlock()
	if cmd == nil || !sleepCtx(ctx, grace) {
		return
	}
	s.mu.Lock()
	s.reaped = s.slept
	s.mu.Unlock()
	syscall.Kill(-cmd.Process.Pid, syscall.SIGTERM)
	if sleepCtx(ctx, warmTermGrace) {
		syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
	}
}

func (a *agent) ended(s *session, t *thought, g map[string]*edge, err error) {
	s.closeStdin()
	a.mind = nil
	a.lastWake, a.lastWakeAt = a.step, time.Now()
	if err != nil {
		a.record("embody.refused", map[string]any{"why": "the mind ended badly: " + err.Error()})
	}
	if g != nil {
		a.swap(t.c.commands, g)
	}
	if a.stopping && a.limits.WarmMind {
		return
	}
	if t != nil && g == nil && t.bad != "" && s.attempt < a.retries() {
		a.startMind(s.source, s.cause, s.why, s.state, t.bad, s.attempt+1)
	} else if cause, why, st := a.popLater(); why != "" {
		a.startMind("", cause, why, st, "", 0)
	}
}

func (a *agent) shutdown() {
	a.stopping = true
	var reaping *session
	for a.mind != nil {
		if s := a.mind; s.sendCh != nil && s != reaping {
			reaping = s
			s.closeStdin()
			go a.reap(s, 7*time.Second)
		}
		(<-a.inbox)()
	}
}

func (a *agent) swap(names []string, g map[string]*edge) {
	a.graph = g
	a.slots = slotOrder(g)
	a.installs++
	a.lastWake, a.lastWakeAt = a.step, time.Now()
	a.mindSignal = 0
	for _, name := range names {
		delete(a.withdrawn, name)
		delete(a.withdrawnUntil, name)
		delete(a.withdrawnStep, name)
		delete(a.strikes, name)
		delete(a.held, name)
		delete(a.asked, name)
		delete(a.scores, name)
		a.pool.Drop(name)
		maps.DeleteFunc(a.owed, func(key string, _ *belief) bool { return strings.HasPrefix(key, name+"\x00") })
		maps.DeleteFunc(a.misses, func(key string, _ float64) bool { return strings.HasPrefix(key, name+"\x00") })
		if e := g[name]; e != nil {
			s := e.slot()
			delete(a.lastFrame, s)
			delete(a.lastSlotStep, s)
			delete(a.lastSlotTime, s)
			delete(a.fallbackOn, s)
		}
	}
	if len(names) == 0 {
		return
	}
	delete(a.asked, "")
	kept := a.later[:0]
	for _, n := range a.later {
		if !slices.Contains([]string{"_timer", "_empty", "_sense"}, n.source) && !slices.Contains(names, n.source) {
			kept = append(kept, n)
		}
	}
	a.later = kept
}

func (a *agent) install(s *session) (*thought, map[string]*edge) {
	a.installMu.Lock()
	defer a.installMu.Unlock()
	s.mu.Lock()
	try, off, before, env := s.try, s.offset, s.graphBefore, slices.Clone(s.env)
	s.mu.Unlock()
	raw, _ := os.ReadFile(filepath.Join(try, "events.jsonl"))
	if int64(len(raw)) <= off {
		return nil, nil
	}
	t := &thought{why: s.why, c: parseCandidate(raw[off:])}
	if len(t.c.lines) == 0 {
		return nil, nil
	}
	if t.bad = a.vet(t.c, try, env, before); t.bad == "" {
		if _, err := self(a.home, t.c.lines, "hear"); err != nil {
			t.bad = err.Error()
		}
	}
	if t.bad != "" {
		self(a.home, event("embody.refused", map[string]any{"why": t.bad, "names": t.c.names}), "hear")
		return t, nil
	}
	if builds, _ := filepath.Glob(filepath.Join(try, "cap", "build", "*")); len(builds) > 0 {
		os.MkdirAll(filepath.Join(a.home, "cap", "build"), 0o755)
		exec.Command("cp", append(append([]string{"-an"}, builds...), filepath.Join(a.home, "cap", "build"))...).Run()
	}
	g, err := loadGraph(a.home)
	if err != nil {
		t.bad = err.Error()
		return t, nil
	}
	self(a.home, event("embody.installed", map[string]any{"names": t.c.names, "why": t.why}), "hear")
	return t, g
}

func (a *agent) vet(c candidate, try string, env []string, before string) string {
	if c.bad != "" {
		return c.bad
	}
	live, now, err := readGraph(a.home)
	if err != nil {
		return err.Error()
	}
	if now != before {
		return "the body changed while the mind was working"
	}
	for _, name := range c.commands {
		if prev := live[name]; prev != nil && prev.resident != "" && c.declaredCmd[name] && !c.retired[name] && c.resProto[name] == "" {
			return fmt.Sprintf("%s was resident (%s); pass --resident %s or add '# resident: %s' in the script header (or retire it first to switch to one-shot)", name, prev.resident, prev.resident, prev.resident)
		}
	}
	for _, name := range c.commands {
		path := filepath.Join(try, "cap", "command", name, "run")
		if script, _ := os.ReadFile(path); bytes.Contains(script, []byte("EMBODY_BUILD_ONLY")) {
			if out, err := a.spawn([]string{path}, append(env, "EMBODY_BUILD_ONLY=1"), 15*time.Minute, nil); err != nil {
				return fmt.Sprintf("%s does not build: %s", name, tail(out, 800))
			}
		}
	}
	candGraph, _, err := readGraph(try)
	if err != nil {
		return err.Error()
	}
	if _, cycle := orderSlots(candGraph); len(cycle) > 0 {
		return fmt.Sprintf("the slots %s wait on each other through # after: or # when:, so none of them can run first", strings.Join(cycle, ", "))
	}
	if a.limits.RequireBets {
		fallbacks := map[string]bool{}
		for _, e := range candGraph {
			if e.fallback != "" {
				fallbacks[e.fallback] = true
			}
		}
		for _, name := range c.commands {
			if c.retired[name] || fallbacks[name] {
				continue
			}
			e := candGraph[name]
			if e == nil || !e.reflex || e.sense || e.on != "" || slices.ContainsFunc(e.when, func(g guard) bool { return g.text == "never" }) {
				continue
			}
			if len(e.expectations) > 0 {
				continue
			}
			script, _ := os.ReadFile(filepath.Join(try, "cap", "command", name, "run"))
			hasDynamic := false
			if bytes.Contains(script, []byte("EMBODY_BUILD_ONLY")) {
				hasDynamic = bytes.Contains(script, []byte(`"predict.expect.`))
			} else {
				hasDynamic = bytes.Contains(script, []byte(`"expect"`)) || bytes.Contains(script, []byte(`"predict"`)) || bytes.Contains(script, []byte(`'expect'`)) || bytes.Contains(script, []byte(`'predict'`))
			}
			if !hasDynamic {
				return fmt.Sprintf("%s has no bet/expectation (require_bets is enabled): add '# expect: <guards>' + '# within: <dur|steps>' (supports '@0' relative progress, e.g. 'task.dist_m<@0-0.2') or '# hold: <guards>' + '# for: <dur|steps>', or emit predict.expect.* outputs (fallbacks targeted by '# fallback: %s' are exempt)", name, name)
			}
		}
	}
	return a.gates(try, c.commands, env)
}

func (a *agent) syncTry(try string) (int64, string, error) {
	os.RemoveAll(try)
	if err := os.MkdirAll(try, 0o755); err != nil {
		return 0, "", fmt.Errorf("make try: %w", err)
	}
	entries, _ := os.ReadDir(a.home)
	for _, entry := range entries {
		if slices.Contains(a.limits.TrySkip, entry.Name()) {
			continue
		}
		if out, err := exec.Command("cp", "-a", filepath.Join(a.home, entry.Name()), try).CombinedOutput(); err != nil {
			return 0, "", fmt.Errorf("copy the body: %s", tail(out, 300))
		}
	}
	log := filepath.Join(try, "events.jsonl")
	raw, _ := os.ReadFile(log)
	size := int64(bytes.LastIndexByte(raw, '\n') + 1)
	os.Truncate(log, size)
	_, graphHash, _ := readGraph(a.home)
	return size, graphHash, nil
}

var impasseLine = map[string]string{
	"empty":     "An impasse: no reflex wants this state.",
	"failed":    "An impasse: what applied failed.",
	"surprised": "An impasse: what applied lost its bets.",
	"unsure":    "An impasse: the body could not choose: the decider did not recognise the state, or the two best proposals were within the margin.",
}

func (a *agent) buildPrompt(try, cause, why string, state []byte, refused string) string {
	var prompt strings.Builder
	prompt.WriteString("## Why you were woken\n\n")
	if line := impasseLine[cause]; line != "" {
		prompt.WriteString(line + "\n\n")
	}
	fmt.Fprintf(&prompt, "%s\n\nThe state at that moment:\n\n%s\n\n", why, state)
	if refused != "" {
		fmt.Fprintf(&prompt, "## Your last change was refused\n\n%s\n\nNothing from it was installed. Your files in your workshop are still here.\n\n", refused)
	}
	if arrival, err := self(try, nil); err == nil {
		prompt.Write(append(bytes.TrimSpace(arrival), "\n\n"...))
	}
	if list, err := self(try, nil, "brief", "intent/"); err == nil {
		for _, line := range strings.Split(string(list), "\n") {
			if line = strings.TrimSpace(line); strings.HasPrefix(line, "- intent/") {
				fields := strings.Fields(line[2:])
				if detail, err := self(try, nil, "brief", fields[0]); err == nil {
					prompt.Write(append(bytes.TrimSpace(detail), "\n\n"...))
				}
			}
		}
	}
	return prompt.String()
}

func tail(b []byte, n int) string {
	if len(b) > n {
		b = b[len(b)-n:]
	}
	return string(b)
}

func (a *agent) spawn(argv []string, env []string, timeout time.Duration, log *os.File) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	c := exec.CommandContext(ctx, argv[0], argv[1:]...)
	c.Dir = a.work
	c.Env = env
	c.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	c.Cancel = func() error { return syscall.Kill(-c.Process.Pid, syscall.SIGKILL) }
	c.WaitDelay = 5 * time.Second
	var out bytes.Buffer
	c.Stdout, c.Stderr = &out, &out
	if log != nil {
		c.Stdout, c.Stderr = io.MultiWriter(&out, log), io.MultiWriter(&out, log)
	}
	err := c.Run()
	if ctx.Err() != nil {
		return out.Bytes(), fmt.Errorf("%s was stopped after %v", filepath.Base(argv[0]), timeout)
	}
	if err != nil {
		return out.Bytes(), fmt.Errorf("run %s: %w", filepath.Base(argv[0]), err)
	}
	return out.Bytes(), nil
}

func parseCandidate(added []byte) candidate {
	c := candidate{declaredCmd: map[string]bool{}, retired: map[string]bool{}, resProto: map[string]string{}}
	for _, raw := range bytes.Split(added, []byte("\n")) {
		var e struct {
			Name    string          `json:"name"`
			Payload json.RawMessage `json:"payload"`
		}
		if json.Unmarshal(raw, &e) != nil || e.Name == "" || e.Name == "script.rejected" || strings.HasPrefix(e.Name, "embody.") || strings.HasPrefix(e.Name, "world.") {
			continue
		}
		var p struct {
			Type     string `json:"type"`
			Name     string `json:"name"`
			Resident string `json:"resident"`
			Script   string `json:"script"`
		}
		json.Unmarshal(e.Payload, &p)
		if (e.Name == "view.declared" || p.Type == "view") && (p.Name == "graph" || p.Name == "ledger") {
			c.bad = fmt.Sprintf("view/%s is embody's: what the body bet and what the world did is not yours to rewrite", p.Name)
		}
		switch e.Name {
		case "command.declared":
			c.declaredCmd[p.Name] = true
			c.resProto[p.Name] = p.Resident
		case "capability.retired":
			if p.Type == "command" {
				c.retired[p.Name] = true
			}
		case "script.installed":
			for _, l := range strings.Split(p.Script[:min(len(p.Script), 4000)], "\n") {
				if l != "" && !strings.HasPrefix(l, "#") {
					break
				}
				if headerish.MatchString(l) && !header.MatchString(l) {
					c.bad = fmt.Sprintf("%s: cannot read the header line %q; write it as \"# when: <guards>\"", p.Name, l)
				}
				if w, ok := strings.CutPrefix(l, "# want: "); ok {
					if n, err := strconv.ParseFloat(strings.TrimSpace(w), 64); err != nil || n < 0 || n > 1 {
						c.bad = fmt.Sprintf("%s: # want: %s is not a number from 0 to 1", p.Name, strings.TrimSpace(w))
					}
				}
				if proto, ok := strings.CutPrefix(l, "# resident: "); ok && p.Type == "command" {
					if proto = strings.TrimSpace(proto); proto != "jsonl" && proto != "shm" {
						c.bad = fmt.Sprintf("%s: unknown resident protocol %q; expected jsonl or shm", p.Name, proto)
					}
					c.resProto[p.Name] = proto
				}
			}
			e.Name = "script.authored"
			e.Payload, _ = json.Marshal(map[string]string{"type": p.Type, "name": p.Name, "script": p.Script})
			c.names = append(c.names, p.Type+"/"+p.Name)
			if p.Type == "command" {
				c.commands = append(c.commands, p.Name)
			}
		}
		line, _ := json.Marshal(e)
		c.lines = append(c.lines, append(line, '\n')...)
	}
	return c
}

func (a *agent) gates(try string, commands []string, env []string) string {
	entries, _ := os.ReadDir(filepath.Join(a.dir, "gate"))
	if len(commands) == 0 {
		commands = []string{""}
	}
	for _, entry := range entries {
		for _, name := range commands {
			genv := env
			if name != "" {
				genv = append(slices.Clone(env), "EMBODY_REFLEX="+name,
					"EMBODY_CANDIDATE="+filepath.Join(try, "cap", "command", name, "run"), "EMBODY_PREV="+a.path(name))
			}
			log, _ := os.Create(filepath.Join(a.runs, time.Now().UTC().Format("20060102T150405.000")+"."+entry.Name()+".gate"))
			out, err := a.spawn([]string{filepath.Join(a.dir, "gate", entry.Name())}, genv, duration(a.limits.GateTimeout, 30*time.Minute), log)
			log.Close()
			if err != nil {
				return fmt.Sprintf("gate %s refused %s: %s", entry.Name(), name, tail(out, 1200))
			}
		}
	}
	return ""
}

func (a *agent) revert(name string) error {
	var versions []string
	err := eachEvent(a.home, `"command"`, func(e logEvent) {
		switch {
		case e.Payload.Type != "command" || e.Payload.Name != name:
		case e.Name == "script.installed":
			versions = append(versions, e.Payload.Script)
		case e.Name == "capability.retired":
			versions = nil
		}
	})
	if err != nil {
		return fmt.Errorf("find earlier versions of %s: %w", name, err)
	}
	for i := len(versions) - 2; i >= 0; i-- {
		if versions[i] != versions[len(versions)-1] {
			if _, err := self(a.home, event("script.authored", map[string]any{"type": "command", "name": name, "script": versions[i]}), "hear"); err != nil {
				return fmt.Errorf("reinstall %s: %w", name, err)
			}
			a.record("embody.reverted", map[string]any{"name": name})
			return nil
		}
	}
	return fmt.Errorf("%s has no earlier version", name)
}
