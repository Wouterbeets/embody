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

	"github.com/wouterbeets/embody/resident"
)

// A cause is why the mind is woken: an impasse of the body, or something asking.
type cause string

const (
	causeEmpty     cause = "empty"
	causeFailed    cause = "failed"
	causeSurprised cause = "surprised"
	causeUnsure    cause = "unsure"
	causeAsked     cause = "asked"
	causeClock     cause = "clock"
	causeNudge     cause = "nudge"
)

// impasses are the causes that mean the body is stuck, each with the line
// that opens the mind's prompt.
var impasses = map[cause]string{
	causeEmpty:     "An impasse: no reflex wants this state.",
	causeFailed:    "An impasse: what applied failed.",
	causeSurprised: "An impasse: what applied lost its bets.",
	causeUnsure:    "An impasse: the body could not choose: the decider did not recognise the state, or the two best proposals were within the margin.",
}

func (c cause) impasse() bool { return impasses[c] != "" }

// into adds the cause to an event's payload: an impasse under its own name.
func (c cause) into(p map[string]any) map[string]any {
	p["cause"] = c
	if c.impasse() {
		p["cause"], p["impasse"] = "impasse", c
	}
	return p
}

// A notice is a reason to wake the mind or, when it is awake, to tell it something.
type notice struct {
	source string
	cause  cause
	why    string
	state  []byte
	// evidence is what the mind needs to judge the notice, such as a lost
	// bet's case; it goes to the mind but not into the log's why.
	evidence string
}

// message is the notice as a line for a warm mind.
func (n notice) message(kind, prompt string) []byte {
	msg, _ := json.Marshal(n.cause.into(map[string]any{"kind": kind, "source": n.source, "why": n.why, "state": json.RawMessage(n.state), "prompt": prompt}))
	return append(msg, '\n')
}

func (a *agent) alert(n notice) {
	a.record("embody.alert", n.cause.into(map[string]any{"source": n.source, "why": n.why, "state": json.RawMessage(n.state), "step": a.step}))
}

// candidate is what a mind staged in try: the events to install, what they
// declare, and what is wrong with them, if anything.
type candidate struct {
	accounts    []delivery
	lines       []byte
	said        []byte
	names       []string
	commands    []string
	declaredCmd map[string]bool
	retired     map[string]bool
	resProto    map[string]string
	bad         string
}

type said struct {
	why string
	at  time.Time
}

// session is one waking of the mind.
type session struct {
	notice
	mu          sync.Mutex
	cmd         *exec.Cmd
	ctx         context.Context
	sendCh      chan []byte
	closed      bool
	sleepNudged bool
	slept       bool
	reaped      bool
	refused     string
	attempt     int
	try         string
	body        string
	staged      map[string]string
	offset      int64
	graphBefore string
	env         []string
	said        map[string]said // what each source last told it, and when
	log         string
	clocked     time.Time
}

func (s *session) quietSince() (time.Time, bool) {
	s.mu.Lock()
	path := s.log
	s.mu.Unlock()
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

// sleepCtx waits d, and reports false when ctx ended first.
func sleepCtx(ctx context.Context, d time.Duration) bool {
	select {
	case <-ctx.Done():
		return false
	case <-time.After(d):
		return true
	}
}

// headerLines are the lines a script opens with, comments and blanks, within its first limit bytes.
func headerLines(script string, limit int) []string {
	lines := strings.Split(script[:min(len(script), limit)], "\n")
	if code := slices.IndexFunc(lines, func(l string) bool { return l != "" && !strings.HasPrefix(l, "#") }); code >= 0 {
		return lines[:code]
	}
	return lines
}

func headerSays(path, want string) bool {
	raw, _ := os.ReadFile(path)
	return slices.ContainsFunc(headerLines(string(raw), 2048), func(l string) bool { return strings.TrimSpace(l) == want })
}

func (a *agent) mindful() bool {
	return exists(filepath.Join(a.dir, "mind")) && !exists(filepath.Join(a.dir, "off-mind")) && !exists(filepath.Join(a.dir, "off"))
}

// looked notes that the mind has just seen the world, for the clocks that wake it.
func (a *agent) looked() { a.lastWake, a.lastWakeAt = a.step, time.Now() }

// announce logs a waking, unless the mind has been woken too often today.
func (a *agent) announce(n notice, refused string) bool {
	a.flush()
	today, _ := filepath.Glob(filepath.Join(a.runs, time.Now().UTC().Format("20060102")+"T*.mind"))
	if a.limits.MindPerDay > 0 && len(today) >= a.limits.MindPerDay {
		a.record("embody.refused", map[string]any{"why": fmt.Sprintf("the mind was already woken %d times today", len(today))})
		return false
	}
	a.record("embody.woke", n.cause.into(map[string]any{"why": n.why, "state": json.RawMessage(n.state), "refused": refused}))
	a.looked()
	return true
}

// callFrom brings a notice to the mind: it wakes it, tells it if it is awake
// and listening, or keeps the notice for when it has finished.
func (a *agent) callFrom(n notice, urgent bool) {
	if e := a.experiment; e != nil {
		if !urgent && e.routine(n) {
			return
		}
		n.why += "\n" + a.closeExperiment("interrupted")
	}
	switch {
	case !a.mindful():
	case a.mind == nil:
		a.startMind(n, "", 0)
	case !a.inject(n, urgent):
		a.queue(n)
	}
}

// wake brings a notice to the mind and waits until no mind is awake; it
// reports whether anything was installed meanwhile.
func (a *agent) wake(n notice) bool {
	before := a.installs
	a.callFrom(n, true)
	for a.mind != nil {
		(<-a.inbox)()
	}
	return a.installs > before
}

func (a *agent) queue(n notice) {
	n.state = slices.Clone(n.state)
	i := slices.IndexFunc(a.later, func(l notice) bool {
		return n.source != "" && l.source == n.source || n.source == "" && l.why == n.why
	})
	if i >= 0 {
		a.later[i] = n
		return
	}
	a.later = append(a.later, n)
	a.alert(n)
}

// paragraph is text followed by a blank line, or nothing.
func paragraph(text string) string {
	if text = strings.TrimSpace(text); text == "" {
		return ""
	}
	return text + "\n\n"
}

// popLater merges the notices that waited into one: every reason, the latest
// state, and an impasse before any other cause.
func (a *agent) popLater() notice {
	var n notice
	var whys, evidence []string
	for _, l := range a.later {
		if l.why != "" && !slices.Contains(whys, l.why) {
			whys = append(whys, l.why)
		}
		if l.evidence != "" {
			evidence = append(evidence, l.evidence)
		}
		if len(l.state) > 0 {
			n.state = l.state
		}
		if n.cause == "" || l.cause.impasse() && !n.cause.impasse() {
			n.cause = l.cause
		}
	}
	a.later, n.why, n.evidence = nil, strings.Join(whys, "\n"), strings.Join(evidence, "\n")
	return n
}

// hears reports whether the session still listens, and whether it should be
// told n now: not what it heard from this source last, nor anything within
// five seconds of that, unless n is urgent and differs in either.
func (s *session) hears(n notice, urgent bool) (bool, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	last := s.said[n.source]
	same, recent := last.why == n.why, time.Since(last.at) < 5*time.Second
	if s.closed || !urgent && (same || recent) || urgent && same && recent {
		return !s.closed, false
	}
	s.said[n.source] = said{n.why, time.Now()}
	return true, true
}

// inject tells a mind that is awake; it reports false when the mind no longer listens.
func (a *agent) inject(n notice, urgent bool) bool {
	listens, news := a.mind.hears(n, urgent)
	if news {
		a.alert(n)
		a.mind.send(n.message("surprise", fmt.Sprintf("## Live update from your body\n\n%s\n\n%sCurrent state:\n\n%s\n", n.why, paragraph(n.evidence), n.state)))
	}
	return listens
}

func (s *session) send(msg []byte) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.closed {
		return
	}
	select {
	case s.sendCh <- msg:
	default:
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

func (a *agent) startMind(n notice, refused string, attempt int) {
	if !a.announce(n, refused) {
		return
	}
	if len(n.state) == 0 {
		n.state = []byte("{}")
	}
	n.state = slices.Clone(n.state)
	s := &session{notice: n, refused: refused, attempt: attempt, try: filepath.Join(a.dir, "try"), body: a.body, staged: map[string]string{}, closed: !a.limits.WarmMind,
		said: map[string]said{n.source: {n.why, time.Now()}}}
	if a.limits.WarmMind {
		s.sendCh = make(chan []byte, 64)
	}
	a.mind = s
	go a.live(s)
}

// live runs a mind to its end, installs what it staged, and hands the result to the loop.
func (a *agent) live(s *session) {
	err := a.spawnMind(s)
	s.mu.Lock()
	reaped := s.reaped
	s.mu.Unlock()
	var c *candidate
	var g map[string]*edge
	if err == nil || reaped {
		err = nil
		c, g = a.install(s)
	}
	a.do(func() { a.ended(s, c, g, err) })
}

func (a *agent) spawnMind(s *session) error {
	off, graphHash, err := a.syncTry(s.try)
	if err != nil {
		return fmt.Errorf("could not copy the body: %w", err)
	}
	if err := syncWorkspace(a.home, s.body, a.limits.Protected); err != nil {
		return fmt.Errorf("materialize workspace: %w", err)
	}
	prompt := a.buildPrompt(s)
	stamp := filepath.Join(a.runs, time.Now().UTC().Format("20060102T150405.000"))
	_ = os.WriteFile(stamp+".prompt", []byte(prompt), 0o644) // a copy for people: the mind gets the prompt on stdin
	log, err := os.Create(stamp + ".mind")
	if err != nil {
		return fmt.Errorf("open the mind's log: %w", err)
	}
	defer log.Close()
	env := append(os.Environ(), "SELF_HOME="+s.try, "SELF_RETAIN_WIRE=1", "EMBODY_LIVE="+a.home, "EMBODY_BODY="+s.body, "EMBODY_DIR="+a.dir, "EMBODY_SOCK="+a.sock)
	if exe, err := os.Executable(); err == nil {
		env = append(env, "PATH="+filepath.Dir(exe)+":"+os.Getenv("PATH"))
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	cmd := exec.Command(filepath.Join(a.dir, "mind"))
	cmd.Dir, cmd.Env, cmd.Stdout, cmd.Stderr = a.playground, env, log, log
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

// feed gives the mind its prompt: a cold mind as plain text, a warm one as a
// message, followed by whatever the body tells it while it is awake.
func (s *session) feed(stdin io.WriteCloser, prompt string) {
	defer stdin.Close()
	first := []byte(prompt)
	if s.sendCh != nil {
		first = s.message("wake", prompt)
	}
	if _, err := stdin.Write(first); err != nil || s.sendCh == nil {
		return
	}
	for b := range s.sendCh {
		if _, err := stdin.Write(b); err != nil {
			return
		}
	}
}

// deadline ends a mind that outstays its timeout; a warm mind is warned a minute before.
func (a *agent) deadline(s *session, timeout time.Duration) {
	grace := time.Duration(0)
	if s.sendCh != nil {
		grace = 30 * time.Second
	}
	if s.sendCh != nil && timeout >= 2*time.Minute {
		if !sleepCtx(s.ctx, timeout-time.Minute) {
			return
		}
		s.send(notice{"embody", causeClock, "session time limit approaching (60s left): run embody apply for any staged changes, save key facts, and call embody sleep", nil, ""}.message("surprise", ""))
		timeout = time.Minute
	}
	if sleepCtx(s.ctx, timeout) {
		s.closeStdin()
		a.reap(s, grace)
	}
}

// reap stops a mind that has not left within its grace: its whole process
// group is asked to end, then killed.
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
	_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGTERM) // the group may be gone already
	if sleepCtx(ctx, warmTermGrace) {
		_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
	}
}

// ended is the loop taking a finished mind's result: the new body if one was
// installed, another try if it was refused, or the next notice that waited.
func (a *agent) ended(s *session, c *candidate, g map[string]*edge, err error) {
	s.closeStdin()
	s.mu.Lock()
	slept := s.slept
	s.mu.Unlock()
	if slept {
		a.clearPlayground()
	}
	a.looked()
	if err != nil {
		a.record("embody.refused", map[string]any{"why": "the mind ended badly: " + err.Error()})
	}
	if g != nil {
		a.swap(c.commands, g)
	}
	a.mind = nil // notices during swap must queue until this session ends
	if a.stopping && a.limits.WarmMind {
		return
	}
	if c != nil && g == nil && c.bad != "" && s.attempt < a.limits.Retries {
		a.startMind(s.notice, c.bad, s.attempt+1)
	} else if n := a.popLater(); n.why != "" {
		a.startMind(n, "", 0)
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

// swap puts a new body in place. What the loop remembered of the commands
// that changed starts afresh, with the notices that the change may have answered.
func (a *agent) swap(names []string, g map[string]*edge) {
	if e := a.experiment; e != nil && len(names) > 0 {
		a.callFrom(notice{"_experiment", causeAsked, a.closeExperiment("revision changed"), a.lastState, ""}, true)
	}
	for _, name := range names {
		a.cancelAttempts(name)
	}
	a.keepSkills()
	a.graph, a.slots = g, slotOrder(g)
	if a.tissue.active() && len(names) > 0 {
		for _, name := range names {
			delete(a.tissue.cells, name)
		}
		a.tissue.clearRing()
	}
	a.tissue.syncGraph(g)
	a.installs++
	a.looked()
	a.mindSignal = 0
	for _, s := range a.slotStates {
		s.signal, s.signalAt = 0, time.Time{}
	}
	for _, name := range names {
		r := a.reflex(name)
		*r = reflexState{told: r.told}
		a.pool.Drop(name)
		maps.DeleteFunc(a.owed, func(k owedKey, _ *bet) bool { return k.reflex == name })
		for step, bets := range a.due {
			a.due[step] = slices.DeleteFunc(bets, func(b bet) bool { return b.reflex == name })
		}
		for subject, bets := range a.parked {
			left := slices.DeleteFunc(bets, func(b bet) bool { return b.reflex == name })
			if len(left) == 0 {
				delete(a.parked, subject)
			} else {
				a.parked[subject] = left
			}
		}
		a.misses.forget(name)
		if e := g[name]; e != nil {
			*a.slot(e.slot()) = slotState{}
		}
	}
	if len(names) == 0 {
		return
	}
	a.worldAsked = ""
	a.later = slices.DeleteFunc(a.later, func(n notice) bool {
		return slices.Contains(append([]string{"_timer", "_empty", "_sense"}, names...), n.source)
	})
}

// install takes what a mind staged in try into the live body, if it passes
// every check. It returns nothing when nothing was staged, and no graph when
// the change was refused.
func (a *agent) install(s *session) (*candidate, map[string]*edge) {
	a.installMu.Lock()
	defer a.installMu.Unlock()
	s.mu.Lock()
	try, bodyDir, off, before, env := s.try, s.body, s.offset, s.graphBefore, slices.Clone(s.env)
	stagedMap := s.staged
	s.mu.Unlock()
	if err := stageWorkspace(bodyDir, try, stagedMap); err != nil {
		c := &candidate{bad: err.Error()}
		a.hear(event("embody.refused", map[string]any{"why": c.bad}))
		return c, nil
	}
	raw, _ := os.ReadFile(filepath.Join(try, "events.jsonl"))
	c := parseCandidate(raw[min(int64(len(raw)), off):])
	if c.empty() {
		return nil, nil
	}
	vetted := false
	if c.bad = a.vet(c, try, env, before); c.bad == "" {
		vetted = true
		if err := c.apply(a.home); err != nil {
			c.bad = err.Error()
		}
	}
	if c.bad != "" {
		if !vetted && len(c.said) > 0 {
			a.hear(c.said)
		}
		a.hear(event("embody.refused", map[string]any{"why": c.bad, "names": c.names}))
		return c, nil
	}
	a.carryBuilds(try, c.commands)
	g, err := loadGraph(a.home)
	if err != nil {
		c.bad = err.Error()
		return c, nil
	}
	a.hear(event("embody.installed", map[string]any{"names": c.names, "why": s.why}))
	return c, g
}

func isLegacyPacked(script []byte) bool {
	return bytes.Contains(script, []byte("EMBODY_BUILD_ONLY")) && !bytes.Contains(script, []byte(`cat "$0"`))
}

func isHexKey(s string) bool {
	if s == "" {
		return false
	}
	for i := range len(s) {
		c := s[i]
		if (c < '0' || c > '9') && (c < 'a' || c > 'f') {
			return false
		}
	}
	return true
}

// clearLegacyBuilds unlinks cached binaries for legacy packed scripts (those
// with a hardcoded pack-time hash literal rather than `cat "$0"`), matching
// only exact `<cacheName>-<hex>` entries so sibling names like `foo-bar` are
// untouched. Unlinking before `cp -an` also avoids ETXTBSY on running binaries.
func clearLegacyBuilds(home, scriptRoot string, commands []string) {
	for _, name := range commands {
		script, _ := os.ReadFile(filepath.Join(scriptRoot, "cap", "command", name, "run"))
		if !isLegacyPacked(script) {
			continue
		}
		prefix := resident.CacheName(name) + "-"
		matches, _ := filepath.Glob(filepath.Join(home, "cap", "build", prefix+"*"))
		for _, m := range matches {
			if isHexKey(strings.TrimPrefix(filepath.Base(m), prefix)) {
				_ = os.Remove(m)
			}
		}
	}
}

// carryBuilds copies what the candidate's commands built in try into the
// live body, so that they do not build again on their first state.
func (a *agent) carryBuilds(try string, commands []string) {
	clearLegacyBuilds(a.home, try, commands)
	builds, _ := filepath.Glob(filepath.Join(try, "cap", "build", "*"))
	dst := filepath.Join(a.home, "cap", "build")
	if len(builds) == 0 || os.MkdirAll(dst, 0o755) != nil {
		return
	}
	_ = exec.Command("cp", append(append([]string{"-an"}, builds...), dst)...).Run() // what is not carried is built again
}

// vet checks a candidate before it is installed, and says what is wrong with it.
func (a *agent) vet(c *candidate, try string, env []string, before string) string {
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
	if bad := a.touchesProtected(c); bad != "" {
		return bad
	}
	if bad := c.losesResidency(live); bad != "" {
		return bad
	}
	if bad := a.unbuilt(c.commands, try, env); bad != "" {
		return bad
	}
	staged, _, err := readGraph(try)
	if err != nil {
		return err.Error()
	}
	if bad := validateAsync(staged); bad != "" {
		return bad
	}
	if bad := validateFallbacks(staged, try); bad != "" {
		return bad
	}
	if _, cycle := orderSlots(staged); len(cycle) > 0 {
		return fmt.Sprintf("the slots %s wait on each other through # after: or # when:, so none of them can run first", strings.Join(cycle, ", "))
	}
	return a.gates(try, c.commands, env)
}

func validateFallbacks(g map[string]*edge, try string) string {
	for _, name := range slices.Sorted(maps.Keys(g)) {
		fb := g[name].fallback
		if fb == "" {
			continue
		}
		if fb == name {
			return fmt.Sprintf("%s: # fallback: cannot name itself", name)
		}
		if g[fb] == nil && !exists(filepath.Join(try, "cap", "command", fb, "run")) {
			return fmt.Sprintf("%s: # fallback: references unknown command %q", name, fb)
		}
	}
	return ""
}

func (a *agent) touchesProtected(c *candidate) string {
	for _, name := range a.limits.Protected {
		if slices.Contains(c.commands, name) || c.declaredCmd[name] || c.retired[name] || slices.Contains(c.names, "command/"+name) {
			return fmt.Sprintf("command/%s is protected by the operator and cannot be changed or retired by the mind", name)
		}
	}
	return ""
}

func validateAsync(g map[string]*edge) string {
	for _, name := range slices.Sorted(maps.Keys(g)) {
		if e := g[name]; e.async && isWorldSlot(e.slot()) {
			return fmt.Sprintf("%s: # async: is only allowed on non-world slots (add # owns: <slot>)", name)
		}
	}
	return ""
}

// losesResidency names a command that was resident and is declared again without saying how it runs now.
func (c *candidate) losesResidency(live map[string]*edge) string {
	for _, name := range c.commands {
		if prev := live[name]; prev != nil && prev.resident != resident.OneShot && c.declaredCmd[name] && !c.retired[name] && c.resProto[name] == "" {
			return fmt.Sprintf("%s was resident (%s); pass --resident %s or add '# resident: %s' in the script header (or retire it first to switch to one-shot)", name, prev.resident, prev.resident, prev.resident)
		}
	}
	return ""
}

// unbuilt builds each staged command that carries its source, and names one that does not build.
func (a *agent) unbuilt(commands []string, try string, env []string) string {
	for _, name := range commands {
		path := filepath.Join(try, "cap", "command", name, "run")
		if script, _ := os.ReadFile(path); !bytes.Contains(script, []byte("EMBODY_BUILD_ONLY")) {
			continue
		}
		clearLegacyBuilds(try, try, []string{name})
		if out, err := a.spawn([]string{path}, append(env, "EMBODY_BUILD_ONLY=1"), 15*time.Minute, nil); err != nil {
			tail := resident.Tail(out, 800)
			if strings.Contains(tail, "embody_in") || strings.Contains(tail, "embody_out") || strings.Contains(tail, "embody_step") {
				tail += "\nhint: put #include \"embody_resident.h\" after embody_in/embody_out/embody_step, or #define EMBODY_NO_MAIN before including it and end with EMBODY_MAIN(in, out, step)"
			}
			return fmt.Sprintf("%s does not build: %s", name, tail)
		}
	}
	return ""
}

// syncTry makes try a fresh copy of the live body, and returns where its log
// ends and the hash of the graph it was copied at.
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
			return 0, "", fmt.Errorf("copy the body: %s", resident.Tail(out, 300))
		}
	}
	log := filepath.Join(try, "events.jsonl")
	raw, _ := os.ReadFile(log)
	size := int64(bytes.LastIndexByte(raw, '\n') + 1)
	_ = os.Truncate(log, size) // cuts a line the copy caught half written; there is no log when try_skip names it
	_, graphHash, _ := readGraph(a.home)
	return size, graphHash, nil
}

func (a *agent) writeSessionContext(prompt *strings.Builder, s *session) {
	fmt.Fprintf(prompt, "## Workspace & live tools\n\n")
	fmt.Fprintf(prompt, "- Editable body checkout (`$EMBODY_BODY`): `%s` (`commands/`, `views/`; C commands are unpacked with `HEADERS`)\n", s.body)
	if len(a.limits.Protected) > 0 {
		fmt.Fprintf(prompt, "- Protected (operator-owned, read-only): %s\n", strings.Join(a.limits.Protected, ", "))
	}
	var lims []string
	if a.limits.PerStep > 0 {
		lims = append(lims, fmt.Sprintf("per_step=%d", a.limits.PerStep))
	}
	if a.limits.PerDay > 0 {
		lims = append(lims, fmt.Sprintf("per_day=%d", a.limits.PerDay))
	}
	if a.limits.RequireBets {
		lims = append(lims, "require_bets=true")
	}
	if a.limits.BetPolicy != betsEnforce {
		lims = append(lims, "bet_policy="+a.limits.BetPolicy)
	}
	if len(lims) > 0 {
		fmt.Fprintf(prompt, "- Active limits: %s\n", strings.Join(lims, ", "))
	}
	if s.cause == causeSurprised {
		prompt.WriteString("- Continuous control: include `\"expect\":{\"id\":\"lift:1\",\"skill\":\"lift\",\"guards\":\"z>@0+0.1\",\"within\":500}` with your acts. Repeat the ID each tick; advance only on matching `embody.last_bet.id` + `kept`. New ID each try. Named retries can run to deadline; unnamed retries get ONE act. `at` samples once; `hold` + `for` checks continuously.\n")
	}
	prompt.WriteString("- `self` for body guidance · `self brief` for capabilities · `self brief intent/` for all goals · `self brief intent/<name>` for detail · `embody help skills` for continuous control.\n")
	prompt.WriteString("- Commands: `embody status` · `embody state [--schema|--diff]` · `embody bets` · `embody trace` · `embody diff` · `embody check` · `embody replay [--at wake|--last N]` · `embody probe --act '<json>' [--for N]` · `embody apply` · `embody reset` · `embody sleep` · `embody help [topic]`\n\n")
}

// buildPrompt is what a mind reads when it wakes: why, the state, what was
// refused last time, and the body's own account of itself and its intents.
func (a *agent) buildPrompt(s *session) string {
	var prompt strings.Builder
	prompt.WriteString("## Why you were woken\n\n")
	if line := impasses[s.cause]; line != "" {
		prompt.WriteString(line + "\n\n")
	}
	fmt.Fprintf(&prompt, "%s\n\n%sThe state at that moment:\n\n%s\n\n", s.why, paragraph(s.evidence), s.state)
	if s.refused != "" {
		fmt.Fprintf(&prompt, "## Your last change was refused\n\n%s\n\nNothing from it was installed. Your files in your workshop are still here.\n\n", s.refused)
	}
	a.writeSessionContext(&prompt, s)
	index, _ := self(s.try, nil, "brief", "intent/")
	goals := wakeGoals(string(index), s.why)
	if name, _, ok := strings.Cut(strings.TrimPrefix(goals, "- "), " — "); ok && strings.Count(goals, "\n") == 1 && !strings.HasPrefix(name, "intent/learn/") {
		if detail, err := self(s.try, nil, "brief", name); err == nil {
			goals = strings.ToValidUTF8(string(detail[:min(len(detail), 3000)]), "")
		}
	}
	prompt.WriteString(goals)
	if s.cause == causeEmpty {
		out, _ := self(s.try, nil)
		prompt.WriteString(strings.ToValidUTF8(string(out[:min(len(out), 13500-len(goals))]), ""))
	}
	return prompt.String()
}

func wakeGoals(index, why string) string {
	var focus, others strings.Builder
	for line := range strings.Lines(index) {
		name, _, ok := strings.Cut(strings.TrimPrefix(line, "- "), " — ")
		if !ok || !strings.HasPrefix(name, "intent/") {
			continue
		}
		dst := &others
		if strings.Contains(why, name) || name == "intent/goal" {
			dst = &focus
		} else if strings.HasPrefix(name, "intent/learn/") {
			continue
		}
		if dst.Len() < 1800 {
			fmt.Fprintf(dst, "%.300s\n", strings.TrimSpace(line))
		}
	}
	return focus.String() + others.String()
}

// spawn runs a build or a gate in its own process group, so that a timeout stops all of it.
func (a *agent) spawn(argv []string, env []string, timeout time.Duration, log *os.File) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	c := exec.CommandContext(ctx, argv[0], argv[1:]...)
	c.Dir = a.playground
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

// staged is the payload of an event a mind staged, as far as embody reads it.
type staged struct {
	Type     string `json:"type"`
	Name     string `json:"name"`
	Resident string `json:"resident"`
	Script   string `json:"script"`
}

// passesOn reports whether a staged event is one a mind may install: not
// embody's or the world's record, and not a script self already rejected.
func (e stagedEvent) passesOn() bool {
	return e.Name != "" && e.Name != "script.rejected" && e.Name != "lesson.learned" &&
		!strings.HasPrefix(e.Via, "learn:") && !strings.HasPrefix(e.Name, "embody.") && !strings.HasPrefix(e.Name, "world.")
}

// parseCandidate reads the events a mind added to try's log. Installed
// scripts become script.authored again, for the live body to install itself.
func parseCandidate(added []byte) *candidate {
	c := &candidate{declaredCmd: map[string]bool{}, retired: map[string]bool{}, resProto: map[string]string{}}
	lines := bytes.Split(bytes.TrimSpace(added), []byte("\n"))
	for len(lines) > 0 {
		var e stagedEvent
		raw := lines[0]
		lines = lines[1:]
		var p staged
		if json.Unmarshal(raw, &e) != nil || !e.passesOn() {
			continue
		}
		if e.Name == "intent.declared" && e.Via == "cli" && c.learning(e.Payload, &lines) {
			continue
		}
		_ = json.Unmarshal(e.Payload, &p) // a payload of another shape is passed on as it is
		if (e.Name == "view.declared" || p.Type == "view") && (p.Name == "graph" || p.Name == "ledger") {
			c.bad = fmt.Sprintf("view/%s is embody's: what the body bet and what the world did is not yours to rewrite", p.Name)
		}
		c.take(&e, p)
		line := event(e.Name, e.Payload)
		c.lines = append(c.lines, line...)
		if strings.HasPrefix(e.Name, "mind.") {
			c.said = append(c.said, line...)
		}
	}
	return c
}

type stagedEvent struct {
	Via     string          `json:"via"`
	Name    string          `json:"name"`
	Payload json.RawMessage `json:"payload"`
}

func (c *candidate) take(e *stagedEvent, p staged) {
	switch e.Name {
	case "command.declared":
		c.declaredCmd[p.Name], c.resProto[p.Name] = true, p.Resident
	case "capability.retired":
		if p.Type == "command" {
			c.retired[p.Name] = true
		}
	case "script.installed":
		c.script(p)
		e.Name = "script.authored"
		e.Payload, _ = json.Marshal(map[string]string{"type": p.Type, "name": p.Name, "script": p.Script})
	}
}

// offScale reports whether a # want: is not a number from 0 to 1.
func offScale(want string) bool {
	n, err := strconv.ParseFloat(want, 64)
	return err != nil || n < 0 || n > 1
}

// script takes a staged script into the candidate, refusing a header that
// embody could not read the way it was meant.
func (c *candidate) script(p staged) {
	for _, l := range headerLines(p.Script, 4000) {
		c.checkHeaderLine(p, l)
	}
	c.names = append(c.names, p.Type+"/"+p.Name)
	if p.Type == "command" {
		c.commands = append(c.commands, p.Name)
	}
}

func (c *candidate) checkHeaderLine(p staged, l string) {
	trimmed := strings.TrimSpace(l)
	if headerish.MatchString(l) && !header.MatchString(l) && trimmed != "# async:" {
		c.bad = fmt.Sprintf("%s: cannot read the header line %q; write it as \"# when: <guards>\"", p.Name, l)
		return
	}
	k, v, ok := parseHeaderKV(l)
	if !ok {
		return
	}
	c.validateHeaderKV(p, k, v)
}

func parseHeaderKV(l string) (string, string, bool) {
	if !strings.HasPrefix(l, "# ") {
		return "", "", false
	}
	k, v, ok := strings.Cut(l[2:], ": ")
	if !ok || headerFields[k] == nil {
		return "", "", false
	}
	return k, strings.TrimSpace(v), true
}

func (c *candidate) validateHeaderKV(p staged, k, v string) {
	switch k {
	case "want":
		if offScale(v) {
			c.bad = fmt.Sprintf("%s: # want: %s is not a number from 0 to 1", p.Name, v)
		}
	case "resident":
		if p.Type == "command" {
			if !slices.Contains([]string{"jsonl", "shm"}, v) {
				c.bad = fmt.Sprintf("%s: unknown resident protocol %q; expected jsonl or shm", p.Name, v)
			}
			c.resProto[p.Name] = v
		}
	case "when", "sense":
		c.checkGuards(p.Name, k, v, false)
	case "expect", "hold":
		c.checkGuards(p.Name, k, v, true)
	case "within", "for", "every":
		if _, ok := parseSpan(v); !ok {
			c.bad = fmt.Sprintf("%s: # %s: %q is neither a positive step count nor a duration such as 2m", p.Name, k, v)
		}
	}
}

func (c *candidate) checkGuards(name, headerKey, val string, relative bool) {
	for _, tok := range strings.Fields(val) {
		if err := validateGuard(tok, relative); err != nil {
			c.bad = fmt.Sprintf("%s: # %s: %s", name, headerKey, err)
			return
		}
	}
}

// gates runs every executable in gate/ against the candidate, once for each
// command it changes, and reports the first that refuses.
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
				return fmt.Sprintf("gate %s refused %s: %s", entry.Name(), name, resident.Tail(out, 1200))
			}
		}
	}
	return ""
}

// revert installs again the version of a command before its latest.
func (a *agent) revert(name string) error {
	var versions []string
	err := eachLocalEvent(a.home, `"command"`, func(e logEvent) {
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
		if versions[i] == versions[len(versions)-1] {
			continue
		}
		if _, err := self(a.home, event("script.authored", map[string]any{"type": "command", "name": name, "script": versions[i]}), "hear"); err != nil {
			return fmt.Errorf("reinstall %s: %w", name, err)
		}
		a.record("embody.reverted", map[string]any{"name": name})
		return nil
	}
	return fmt.Errorf("%s has no earlier version", name)
}
