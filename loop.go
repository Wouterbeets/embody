package main

import (
	"bufio"
	"bytes"
	"cmp"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"maps"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"

	"embody/resident"
)

type belief struct {
	reflex   string
	subject  string
	x        *expectation
	deadline int
	until    time.Time
	state    []byte
	held     bool
}

type forecast struct {
	reflex  string
	subject string
	x       *expectation
	state   []byte
	held    bool
}

type proposal struct {
	e       *edge
	want    float64
	acts    []json.RawMessage
	expects []*expectation
	wake    string
	trust   float64
}

func (p *proposal) worth() float64 { return p.want * p.trust }

type told struct {
	step   int
	chosen string
	mine   bool
}

type score struct {
	Kept, Missed, Unbet, Wanted, Chosen, Void int
}

func (s *score) precision() float64 {
	return float64(s.Kept+9) / float64(s.Kept+s.Missed+10)
}

func (a *agent) target(e *edge) resident.Target {
	return resident.Target{Path: a.path(e.name), Rev: e.rev, Protocol: e.resident}
}

func (a *agent) once(name string, state []byte) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
	defer cancel()
	c := exec.CommandContext(ctx, a.path(name))
	c.WaitDelay = time.Second
	c.Dir = a.work
	c.Env = append(os.Environ(), "SELF_HOME="+a.home)
	c.Stdin = bytes.NewReader(append(state, '\n'))
	var errb bytes.Buffer
	c.Stderr = &errb
	out, err := c.Output()
	if err != nil {
		return nil, fmt.Errorf("%s: %w %s", name, err, strings.TrimSpace(errb.String()))
	}
	return out, nil
}

func proposes(line []byte) bool {
	var obj map[string]json.RawMessage
	if json.Unmarshal(line, &obj) != nil {
		return false
	}
	for _, k := range []string{"acts", "want", "expect", "wake_mind", "predict"} {
		if _, ok := obj[k]; ok {
			return true
		}
	}
	return false
}

func parseOut(name string, out []byte) (resident.Reply, error) {
	var r resident.Reply
	var err error
	for _, l := range bytes.Split(out, []byte("\n")) {
		l = bytes.TrimSpace(l)
		var ev struct {
			Name    string
			Payload json.RawMessage
		}
		if len(l) == 0 || l[0] != '{' || json.Unmarshal(l, &ev) != nil {
			continue
		}
		switch ev.Name {
		case "embody.act":
			if resident.Wrapped(ev.Payload) {
				err = resident.ErrWrapped
			}
			r.Acts = append(r.Acts, ev.Payload)
		case "embody.wake":
			var w struct{ Why string }
			json.Unmarshal(ev.Payload, &w)
			if r.Wake = w.Why; r.Wake == "" {
				r.Wake = "a reflex asked for you"
			}
		case "":
			if !proposes(l) {
				continue
			}
			p, perr := resident.ParseLine(name, l)
			if perr != nil {
				err = perr
				continue
			}
			r.Acts = append(r.Acts, p.Acts...)
			if p.HasWant {
				r.Want, r.HasWant = p.Want, true
			}
			if p.Expect != nil {
				r.Expect = p.Expect
			}
			if p.Predict != nil {
				r.Predict = p.Predict
			}
			if p.Wake != "" {
				r.Wake = p.Wake
			}
		}
	}
	if err != nil {
		return r, fmt.Errorf("read the reflex's output: %w", err)
	}
	return r, nil
}

func (a *agent) act(e *edge, state map[string]any, line []byte) (resident.Reply, error) {
	if e.resident != "" {
		r, us, err := a.pool.Act(e.name, a.target(e), state, line)
		a.reflexUs += us
		if err != nil {
			return r, fmt.Errorf("resident reflex: %w", err)
		}
		return r, nil
	}
	t0 := time.Now()
	out, err := a.once(e.name, line)
	a.reflexUs += float64(time.Since(t0).Nanoseconds()) / 1000
	if err != nil {
		return resident.Reply{}, fmt.Errorf("reflex: %w", err)
	}
	r, err := parseOut(e.name, out)
	if err != nil {
		return r, fmt.Errorf("reflex: %s: %w", e.name, err)
	}
	return r, nil
}

func withField(line []byte, key string, v any) []byte {
	b, err := json.Marshal(v)
	t := bytes.TrimSpace(line)
	if err != nil || len(t) < 2 || t[0] != '{' || t[len(t)-1] != '}' {
		return line
	}
	out := make([]byte, 0, len(t)+len(key)+len(b)+4)
	out = append(out, t[:len(t)-1]...)
	if len(bytes.TrimSpace(t[1:len(t)-1])) > 0 {
		out = append(out, ',')
	}
	out = strconv.AppendQuote(out, key)
	out = append(out, ':')
	out = append(out, b...)
	return append(out, '}')
}

func (a *agent) propose(e *edge, state map[string]any, line []byte) (*proposal, error) {
	r, err := a.act(e, state, line)
	if err != nil {
		return nil, fmt.Errorf("ask for a proposal: %w", err)
	}
	p := &proposal{e: e, acts: r.Acts, wake: r.Wake}
	switch {
	case r.HasWant:
		if math.IsNaN(r.Want) || r.Want < 0 || r.Want > 1 {
			return nil, fmt.Errorf("reflex: %s: want %g is not from 0 to 1", e.name, r.Want)
		}
		p.want = r.Want
	case len(e.when) > 0 || len(r.Acts) > 0:
		p.want = e.want
	}
	if r.Expect != nil {
		x, err := parseExpect(r.Expect)
		if err != nil {
			return nil, fmt.Errorf("reflex: %s: %w", e.name, err)
		}
		if x != nil {
			p.expects = append(p.expects, x)
		}
	} else if e.expectation != nil {
		p.expects = append(p.expects, e.expectation)
	}
	if x := predictExpectation(r.Predict); x != nil {
		p.expects = append(p.expects, x)
	}
	return p, nil
}

func (a *agent) proposals(admitted []string, state map[string]any, line []byte) (props []*proposal, failed bool) {
	own, hadOwn := state["embody"]
	restore := func() {
		if hadOwn {
			state["embody"] = own
		} else {
			delete(state, "embody")
		}
	}
	defer restore()
	ran := map[string]bool{}
	var run func(e *edge)
	run = func(e *edge) {
		ran[e.name] = true
		in := line
		restore()
		if t, ok := a.tell[e.name]; ok && e.resident == "shm" {
			state["embody"] = map[string]any{"step": float64(t.step), "chosen": t.chosen, "mine": t.mine}
		} else if ok {
			in = withField(line, "embody", map[string]any{"step": t.step, "chosen": t.chosen, "mine": t.mine})
		}
		p, err := a.propose(e, state, in)
		if err != nil {
			failed = true
			fb := a.standIn(e.name)
			a.withdraw(e.name, "failed", err.Error(), line)
			if fb != nil && !ran[fb.name] {
				run(fb)
			}
			return
		}
		if a.held[e.name] == "failed" {
			delete(a.held, e.name)
		}
		props = append(props, p)
	}
	for _, name := range admitted {
		if e := a.graph[name]; e != nil && !ran[name] {
			run(e)
		}
	}
	return props, failed
}

func (a *agent) deliver(e *edge, acts []json.RawMessage) []json.RawMessage {
	kept := acts[:0]
	for _, act := range acts {
		ok, counted := a.allowed(act)
		if !ok {
			a.note("embody.limited", map[string]any{"reflex": e.name, "act": act})
			continue
		}
		kept = append(kept, act)
		if e.resident == "" || (counted && a.limits.PerDay > 0) {
			a.note("embody.sent", map[string]any{"reflex": e.name, "act": act, "counted": counted})
		}
	}
	return kept
}

func (a *agent) observe(events []any, line []byte, off bool) []json.RawMessage {
	var acts []json.RawMessage
	names := slices.Sorted(maps.Keys(a.graph))
	for _, raw := range events {
		ev, _ := raw.(map[string]any)
		name, _ := ev["name"].(string)
		if name == "" {
			continue
		}
		a.note("world."+name, ev["payload"])
		payload, _ := ev["payload"].(map[string]any)
		for _, reflex := range names {
			e := a.graph[reflex]
			if off || e.on != "world."+name || !holds(e.when, payload) {
				continue
			}
			in, _ := json.Marshal(map[string]any{"name": "world." + name, "payload": ev["payload"]})
			out, err := a.once(reflex, in)
			if err != nil {
				a.note("embody.failed", map[string]any{"name": reflex, "why": err.Error()})
				continue
			}
			got, err := parseOut(reflex, out)
			if err != nil {
				a.note("embody.failed", map[string]any{"name": reflex, "why": err.Error()})
				continue
			}
			a.note("embody.triggered", map[string]any{"reflex": reflex, "event": "world." + name})
			acts = append(acts, a.deliver(e, got.Acts)...)
			if got.Wake != "" {
				a.callFrom("", "asked", got.Wake, line, false)
			}
		}
	}
	return acts
}

func (a *agent) timed(line []byte) {
	if s := a.mind; s != nil {
		a.lastWake = a.step
		a.lastWakeAt = time.Now()
		if d := a.limits.WakeEvery.Dur; d > 0 && a.limits.WarmMind {
			if last, ok := s.quietSince(); ok && time.Since(last) >= d && last.After(s.clocked) {
				s.clocked = time.Now()
				a.callFrom("_timer", "clock", fmt.Sprintf("you have been quiet since %s, %v ago, without calling embody sleep: look at the world again, then sleep or watch", last.Format("15:04:05.000"), time.Since(last).Round(time.Second)), line, true)
			}
		}
	} else if a.limits.WakeEvery.Steps > 0 && a.step-a.lastWake >= a.limits.WakeEvery.Steps {
		a.lastWake = a.step
		a.lastWakeAt = time.Now()
		a.callFrom("_timer", "clock", fmt.Sprintf("%d states have passed since you last looked", a.limits.WakeEvery.Steps), line, false)
	} else if a.limits.WakeEvery.Dur > 0 && time.Since(a.lastWakeAt) >= a.limits.WakeEvery.Dur {
		a.lastWake = a.step
		a.lastWakeAt = time.Now()
		a.callFrom("_timer", "clock", fmt.Sprintf("%v has passed since you last looked", a.limits.WakeEvery.Dur), line, false)
	}
	if at, err := time.Parse("15:04", a.limits.WakeDaily); err == nil {
		now := time.Now()
		today := now.Format("2006-01-02")
		stamp := filepath.Join(a.runs, "daily")
		done, _ := os.ReadFile(stamp)
		if string(done) != today && now.Hour()*60+now.Minute() >= at.Hour()*60+at.Minute() {
			os.WriteFile(stamp, []byte(today), 0o644)
			a.callFrom("_timer", "clock", "the daily review: look over what the body did and what it should do better", line, false)
		}
	}
}

func (a *agent) sense(state map[string]any, line []byte) []byte {
	changed := false
	for _, name := range slices.Sorted(maps.Keys(a.graph)) {
		e := a.graph[name]
		if !e.sense || !holds(e.senses, state) {
			continue
		}
		var seen map[string]any
		var err error
		if e.resident != "" {
			seen, _, err = a.pool.Sense(e.name, a.target(e), state, line)
		} else {
			var out []byte
			if out, err = a.once(e.name, line); err == nil {
				err = json.Unmarshal(bytes.TrimSpace(out), &seen)
			}
		}
		if err != nil {
			a.note("embody.failed", map[string]any{"name": e.name, "why": err.Error()})
			continue
		}
		for k, v := range seen {
			state[k] = v
		}
		changed = true
	}
	if changed {
		line, _ = json.Marshal(state)
	}
	return line
}

func (a *agent) allowed(act json.RawMessage) (ok, counted bool) {
	if a.limits.PerStep == 0 && a.limits.PerDay == 0 {
		return true, false
	}
	var fields map[string]any
	if json.Unmarshal(act, &fields) == nil && slices.ContainsFunc(a.limits.Free, func(g string) bool { return holdsOne(g, fields) }) {
		return true, false
	}
	now := time.Now()
	for len(a.sent) > 0 && now.Sub(a.sent[0]) >= 24*time.Hour {
		a.sent = a.sent[1:]
	}
	if (a.limits.PerDay > 0 && len(a.sent) >= a.limits.PerDay) || (a.limits.PerStep > 0 && a.stepSent >= a.limits.PerStep) {
		return false, false
	}
	a.sent = append(a.sent, now)
	a.stepSent++
	return true, true
}

func (a *agent) standIn(name string) *edge {
	if e := a.graph[name]; e != nil {
		if fb := a.graph[e.fallback]; fb != nil && fb.name != name && !a.withdrawn[fb.name] {
			return fb
		}
	}
	return nil
}

func (a *agent) withdraw(name, impasse, why string, line []byte) {
	if a.standIn(name) == nil {
		if a.held[name] == "" {
			a.held[name] = impasse
			a.record("embody.held", map[string]any{"reflex": name, "impasse": impasse, "why": why, "step": a.step})
			a.callFrom(name, impasse, fmt.Sprintf("the reflex %s would have been taken off the menu, but it has no fallback, so it stays on: %s", name, why), line, true)
		}
		return
	}
	a.withdrawn[name] = true
	a.pool.Drop(name)
	a.record("embody.withdrawn", map[string]any{"reflex": name, "impasse": impasse, "why": why, "step": a.step})
	a.callFrom(name, impasse, fmt.Sprintf("the reflex %s was taken off the menu: %s", name, why), line, true)
}

func (a *agent) voidFor(reflex, subject string) {
	n := 0
	if key := reflex + "\x00" + subject; a.owed[key] != nil {
		delete(a.owed, key)
		n++
	}
	if a.forecasts[reflex] > 0 {
		for step, fs := range a.due {
			kept := fs[:0]
			for _, f := range fs {
				if f.reflex == reflex && f.subject == subject {
					n++
					a.forecasts[reflex]--
				} else {
					kept = append(kept, f)
				}
			}
			a.due[step] = kept
		}
	}
	if n > 0 {
		a.score(reflex).Void += n
		a.scored[reflex] = true
	}
}

func (a *agent) score(name string) *score {
	if a.scores[name] == nil {
		a.scores[name] = &score{}
	}
	return a.scores[name]
}

func (a *agent) bet(reflex, subject, expected string, kept, fast, held bool, made, line []byte) {
	s, key := a.score(reflex), reflex+"\x00"+subject
	if fast {
		key += "\x00"
	}
	a.scored[reflex] = true
	a.decide.settle(reflex, subject, kept, made, a.step)
	if kept {
		if held {
			s.Unbet++
		} else {
			s.Kept++
		}
		delete(a.misses, key)
		if a.held[reflex] == "surprised" {
			delete(a.held, reflex)
		}
		return
	}
	bits := -math.Log2(1 - s.precision())
	if !held {
		s.Missed++
	}
	if a.misses[key] == 0 && !fast {
		a.note("embody.surprised", map[string]any{"reflex": reflex, "subject": subject, "expected": expected, "bits": math.Round(bits*10) / 10, "state": json.RawMessage(line), "step": a.step})
	}
	if a.misses[key] += bits; a.misses[key] >= a.limits.Surprise && !a.withdrawn[reflex] {
		a.withdraw(reflex, "surprised", fmt.Sprintf("it expected %s and the world did not do that; its misses in a row carried %.1f bits of surprise (precision %.2f over %d bets)", expected, a.misses[key], s.precision(), s.Kept+s.Missed), line)
		if a.withdrawn[reflex] {
			delete(a.misses, key)
		}
	}
}

func (a *agent) keepScores() {
	for name := range a.scored {
		if e, s := a.graph[name], a.scores[name]; e != nil && s != nil {
			a.note("embody.scored", map[string]any{"reflex": name, "rev": e.rev, "kept": s.Kept, "missed": s.Missed, "unbet": s.Unbet, "wanted": s.Wanted, "chosen": s.Chosen, "void": s.Void})
		}
	}
	clear(a.scored)
}

func readLedger(home string, g map[string]*edge) map[string]*score {
	scores := map[string]*score{}
	out, _ := self(home, nil, "view", "ledger")
	for _, line := range strings.Split(string(out), "\n") {
		f := strings.Split(line, "\t")
		if len(f) < 6 || g[f[0]] == nil || g[f[0]].rev != f[5] {
			continue
		}
		n := make([]int, 9)
		for i := 1; i < min(len(f), 9); i++ {
			n[i], _ = strconv.Atoi(f[i])
		}
		scores[f[0]] = &score{Kept: n[1], Missed: n[2], Unbet: n[3], Wanted: n[6], Chosen: n[7], Void: n[8]}
	}
	return scores
}

func (a *agent) check(state map[string]any, line []byte) {
	for _, f := range a.due[a.step] {
		a.forecasts[f.reflex]--
		ok, expected := f.x.settle(state)
		a.bet(f.reflex, f.subject, expected, ok, true, f.held, f.state, line)
	}
	delete(a.due, a.step)
	for key, b := range a.owed {
		late := (b.until.IsZero() && a.step >= b.deadline) || (!b.until.IsZero() && time.Now().After(b.until))
		here := b.subject == subjectOf(state)
		if kept, _ := b.x.settle(state); here && kept {
			delete(a.owed, key)
			a.bet(b.reflex, b.subject, "", true, false, b.held, b.state, line)
		} else if late && (here || !b.until.IsZero()) {
			delete(a.owed, key)
			a.bet(b.reflex, b.subject, b.x.String(), false, false, b.held, b.state, line)
		}
	}
}

func subjectOf(state map[string]any) string {
	if s, ok := state["subject"].(string); ok {
		return s
	}
	return ""
}

func (a *agent) owe(reflex string, x *expectation, state map[string]any, line []byte) {
	subject := x.subject(state)
	held := subject == subjectOf(state) && x.holdsOn(state)
	if x.At > 0 {
		a.due[a.step+x.At] = append(a.due[a.step+x.At], forecast{reflex, subject, x, a.decide.keep(line), held})
		a.forecasts[reflex]++
		return
	}
	key := reflex + "\x00" + subject
	if a.owed[key] != nil {
		return
	}
	b := &belief{reflex: reflex, subject: subject, x: x, deadline: a.step + 1, state: a.decide.keep(line), held: held}
	if x.steps > 0 {
		b.deadline = a.step + x.steps
	} else if x.until > 0 {
		b.until = time.Now().Add(x.until)
	}
	a.owed[key] = b
}

func (a *agent) choose(props []*proposal, state map[string]any, line []byte) (*proposal, bool) {
	for _, p := range props {
		p.trust = a.score(p.e.name).precision()
	}
	answer, asked := "", a.decide.asks(len(props))
	if asked {
		trust, ok, why := a.trusts(props, line)
		if ok {
			for _, p := range props {
				if t, has := trust[p.e.name]; has {
					p.trust = t
				}
			}
		} else {
			answer = why
		}
	}
	ranked := slices.Clone(props)
	slices.SortFunc(ranked, func(x, y *proposal) int {
		if c := cmp.Compare(y.worth(), x.worth()); c != 0 {
			return c
		}
		return strings.Compare(x.e.name, y.e.name)
	})
	pick := ranked[0]
	if last := a.control[subjectOf(state)]; last != pick.e.name {
		for _, p := range props {
			if p.e.name == last && pick.worth() <= p.worth()+a.limits.HoldMargin {
				pick = p
			}
		}
	}
	if !asked && len(props) < 2 {
		return pick, false
	}
	var tie []*proposal
	if len(ranked) > 1 && ranked[1].worth() > 0 && ranked[0].worth()-ranked[1].worth() <= a.limits.HoldMargin {
		tie = ranked[:2]
	}
	if answer == "" && tie == nil {
		a.sure()
		return pick, false
	}
	a.doubted(answer, tie, line)
	return pick, true
}

type latest struct {
	mu      sync.Mutex
	line    []byte
	skipped int
	end     error
	ready   chan struct{}
	done    chan struct{}
}

func drain(r io.Reader) *latest {
	l := &latest{ready: make(chan struct{}, 1), done: make(chan struct{})}
	go func() {
		lines := bufio.NewScanner(r)
		lines.Buffer(make([]byte, 1<<20), 1<<24)
		for lines.Scan() {
			next := bytes.Clone(lines.Bytes())
			l.mu.Lock()
			if l.line != nil {
				next = carry(l.line, next)
				l.skipped++
			}
			l.line = next
			l.mu.Unlock()
			select {
			case l.ready <- struct{}{}:
			default:
			}
		}
		l.mu.Lock()
		l.end = lines.Err()
		l.mu.Unlock()
		close(l.done)
	}()
	return l
}

func (l *latest) take() (line []byte, skipped int) {
	l.mu.Lock()
	defer l.mu.Unlock()
	line, skipped, l.line, l.skipped = l.line, l.skipped, nil, 0
	return line, skipped
}

func carry(old, next []byte) []byte {
	if !bytes.Contains(old, []byte(`"events"`)) {
		return next
	}
	var o, n map[string]any
	if json.Unmarshal(old, &o) != nil || json.Unmarshal(next, &n) != nil {
		return next
	}
	kept, _ := o["events"].([]any)
	if len(kept) == 0 {
		return next
	}
	more, _ := n["events"].([]any)
	n["events"] = append(kept, more...)
	if b, err := json.Marshal(n); err == nil {
		return b
	}
	return next
}

func (a *agent) run() error {
	defer a.pool.Close()
	if err := a.startCtl(); err != nil {
		return fmt.Errorf("start the control socket: %w", err)
	}
	defer a.stopCtl()
	for _, e := range a.graph {
		if e.resident != "" {
			if err := a.pool.Start(e.name, a.target(e)); err != nil {
				a.note("embody.failed", map[string]any{"name": e.name, "why": err.Error()})
			}
		}
	}
	world := exec.Command(filepath.Join(a.dir, "world"))
	world.Dir = a.dir
	world.Env = append(os.Environ(), "SELF_HOME="+a.home, "EMBODY_DIR="+a.dir)
	world.Stderr = os.Stderr
	in, _ := world.StdinPipe()
	out, _ := world.StdoutPipe()
	if err := world.Start(); err != nil {
		return fmt.Errorf("start the world: %w", err)
	}
	traceFile, err := os.OpenFile(filepath.Join(a.runs, "trace.jsonl"), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644)
	if err != nil {
		return fmt.Errorf("open the trace: %w", err)
	}
	trace := bufio.NewWriterSize(traceFile, 1<<16)
	defer traceFile.Close()
	defer trace.Flush()

	frames := drain(out)
	stalled, patience, flushed, scored := 0, a.limits.Stall, time.Now(), time.Now()
	reply := make([]byte, 0, 256)
	why := "the world closed its output"
	for {
		select {
		case <-frames.ready:
		case <-frames.done:
		case f := <-a.inbox:
			f()
			continue
		}
		line, skipped := frames.take()
		if line == nil {
			select {
			case <-frames.done:
			default:
				continue
			}
			if frames.end != nil {
				why = "reading the world failed: " + frames.end.Error()
			}
			break
		}
		a.lastState = line
		t0 := time.Now()
		var state map[string]any
		if json.Unmarshal(line, &state) != nil {
			continue
		}
		a.step++
		a.stepSent, a.reflexUs = 0, 0
		off := exists(filepath.Join(a.dir, "off"))
		var acts []json.RawMessage
		if events, ok := state["events"].([]any); ok && len(events) > 0 {
			acts = a.observe(events, line, off)
			a.flush()
		}
		a.timed(line)
		line = a.sense(state, line)
		a.check(state, line)
		if why, ok := state["wake_mind"]; ok && truthy(why) {
			if !a.asked[""] {
				a.asked[""] = true
				a.callFrom("_sense", "asked", fmt.Sprint(why), line, false)
			}
		} else {
			delete(a.asked, "")
		}
		pick, unsure, proposed := "", false, 0
		if admitted := a.menu(state); off {
			pick = "off: " + strings.Join(admitted, " ")
		} else {
			props, failed := a.proposals(admitted, state, line)
			var wanting []*proposal
			for _, p := range props {
				if p.want > 0 {
					wanting = append(wanting, p)
				}
			}
			proposed = len(wanting)
			if len(wanting) > 0 || failed {
				stalled, patience = 0, a.limits.Stall
			} else if a.limits.WarmMind || a.mind == nil {
				if stalled++; stalled >= patience {
					if !a.limits.WarmMind && (a.limits.WaitOnEmpty == nil || *a.limits.WaitOnEmpty) {
						a.wake("_empty", "empty", "no reflex wants this state", line)
					} else {
						a.callFrom("_empty", "empty", "no reflex wants this state", line, true)
					}
					stalled, patience = 0, patience*2
				}
			}
			if len(wanting) > 0 {
				var chosen *proposal
				chosen, unsure = a.choose(wanting, state, line)
				pick = chosen.e.name
				for _, p := range wanting {
					a.score(p.e.name).Wanted++
					a.scored[p.e.name] = true
					if p != chosen {
						a.voidFor(p.e.name, subjectOf(state))
					}
				}
				a.score(pick).Chosen++
				a.control[subjectOf(state)] = pick
				for _, x := range chosen.expects {
					a.owe(pick, x, state, line)
				}
				if len(chosen.expects) == 0 {
					a.score(pick).Unbet++
				}
				acts = append(acts, a.deliver(chosen.e, chosen.acts)...)
			}
			asking := map[string]bool{}
			for _, p := range props {
				name := p.e.name
				a.tell[name] = told{a.step, pick, name == pick}
				if p.wake == "" {
					continue
				}
				asking[name] = true
				if !a.asked[name] {
					a.asked[name] = true
					a.callFrom(name, "asked", p.wake, line, false)
				}
			}
			for name := range a.asked {
				if name != "" && !asking[name] {
					delete(a.asked, name)
				}
			}
		}
		reply = append(reply[:0], `{"acts":[`...)
		for i, act := range acts {
			if i > 0 {
				reply = append(reply, ',')
			}
			reply = append(reply, act...)
		}
		reply = append(reply, "]}\n"...)
		us := float64(time.Since(t0).Nanoseconds()) / 1000
		if _, err := in.Write(reply); err != nil {
			why = "writing to the world failed: " + err.Error()
			break
		}
		fmt.Fprintf(trace, `{"step":%d,"reflex":%q,"proposed":%d,"unsure":%t,"acts":%d,"skipped":%d,"reflex_us":%.1f,"step_us":%.1f}`+"\n", a.step, pick, proposed, unsure, len(acts), skipped, a.reflexUs, us)
		if time.Since(flushed) > time.Second {
			trace.Flush()
			flushed = time.Now()
		}
		if time.Since(scored) > time.Minute {
			a.keepScores()
			scored = time.Now()
		}
		a.flush()
	}
	in.Close()
	a.shutdown()
	a.keepScores()
	err = world.Wait()
	if err != nil {
		why += "; the world exited with " + err.Error()
	}
	fmt.Fprintf(os.Stderr, "embody: the world ended after step %d: %s\n", a.step, why)
	a.record("embody.ended", map[string]any{"step": a.step, "why": why})
	if err != nil {
		return fmt.Errorf("the world ended badly: %w", err)
	}
	return nil
}
