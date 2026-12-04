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
	expect   []string
	deadline int
	until    time.Time
	state    []byte
	held     bool
}

type forecast struct {
	*resident.Predict
	state []byte
	held  bool
}

type score struct {
	Kept, Missed, Unbet, Wanted, Chosen int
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

func parseOut(out []byte) (acts []json.RawMessage, wake string, err error) {
	for _, l := range bytes.Split(out, []byte("\n")) {
		var ev struct {
			Name    string
			Payload json.RawMessage
		}
		if json.Unmarshal(l, &ev) != nil {
			continue
		}
		switch ev.Name {
		case "embody.act":
			if resident.Wrapped(ev.Payload) {
				err = resident.ErrWrapped
			}
			acts = append(acts, ev.Payload)
		case "embody.wake":
			var w struct{ Why string }
			json.Unmarshal(ev.Payload, &w)
			if wake = w.Why; wake == "" {
				wake = "a reflex asked for you"
			}
		}
	}
	if err != nil {
		return nil, wake, fmt.Errorf("read the reflex's output: %w", err)
	}
	return acts, wake, nil
}

func (a *agent) act(e *edge, state map[string]any, line []byte) ([]json.RawMessage, *resident.Predict, string, error) {
	if e.resident != "" {
		acts, pred, wake, us, err := a.pool.Act(e.name, a.target(e), state, line)
		a.reflexUs = us
		if err != nil {
			return nil, nil, "", fmt.Errorf("resident reflex: %w", err)
		}
		return acts, pred, wake, nil
	}
	t0 := time.Now()
	out, err := a.once(e.name, line)
	a.reflexUs = float64(time.Since(t0).Nanoseconds()) / 1000
	if err != nil {
		return nil, nil, "", fmt.Errorf("reflex: %w", err)
	}
	acts, wake, err := parseOut(out)
	if err != nil {
		return nil, nil, wake, fmt.Errorf("reflex: %s: %w", e.name, err)
	}
	return acts, nil, wake, nil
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
			got, wake, err := parseOut(out)
			if err != nil {
				a.note("embody.failed", map[string]any{"name": reflex, "why": err.Error()})
				continue
			}
			a.note("embody.triggered", map[string]any{"reflex": reflex, "event": "world." + name})
			acts = append(acts, a.deliver(e, got)...)
			if wake != "" {
				a.callFrom("", "asked", wake, line, false)
			}
		}
	}
	return acts
}

func (a *agent) timed(line []byte) {
	if a.mind != nil {
		a.lastWake = a.step
		a.lastWakeAt = time.Now()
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
			a.note("embody.scored", map[string]any{"reflex": name, "rev": e.rev, "kept": s.Kept, "missed": s.Missed, "unbet": s.Unbet, "wanted": s.Wanted, "chosen": s.Chosen})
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
		n := make([]int, 8)
		for i := 1; i < min(len(f), 8); i++ {
			n[i], _ = strconv.Atoi(f[i])
		}
		scores[f[0]] = &score{Kept: n[1], Missed: n[2], Unbet: n[3], Wanted: n[6], Chosen: n[7]}
	}
	return scores
}

func (a *agent) check(state map[string]any, line []byte) {
	for _, p := range a.due[a.step] {
		field, want, got, _, tol, ok := p.Check(state)
		expected := ""
		if !ok {
			expected = fmt.Sprintf("%s=%g±%g (got %g)", field, want, tol, got)
		}
		a.bet(p.Reflex, "", expected, ok, true, p.held, p.state, line)
	}
	delete(a.due, a.step)
	for key, b := range a.owed {
		late := (b.until.IsZero() && a.step >= b.deadline) || (!b.until.IsZero() && time.Now().After(b.until))
		if here := b.subject == subjectOf(state); here && holds(b.expect, state) {
			delete(a.owed, key)
			a.bet(b.reflex, b.subject, "", true, false, b.held, b.state, line)
		} else if late && (here || !b.until.IsZero()) {
			delete(a.owed, key)
			a.bet(b.reflex, b.subject, strings.Join(b.expect, " "), false, false, b.held, b.state, line)
		}
	}
}

func subjectOf(state map[string]any) string {
	if s, ok := state["subject"].(string); ok {
		return s
	}
	return ""
}

func (a *agent) owe(e *edge, state map[string]any, line []byte) {
	key := e.name + "\x00" + subjectOf(state)
	if len(e.expect) == 0 || a.owed[key] != nil {
		return
	}
	b := &belief{reflex: e.name, subject: subjectOf(state), expect: e.expect, deadline: a.step + 1, state: a.decide.keep(line), held: holds(e.expect, state)}
	if n, err := strconv.Atoi(e.within); err == nil && n > 0 {
		b.deadline = a.step + n
	} else if d, err := time.ParseDuration(e.within); err == nil {
		b.until = time.Now().Add(d)
	}
	a.owed[key] = b
}

func (a *agent) worth(name string) float64 {
	return a.graph[name].want * a.score(name).precision()
}

func (a *agent) best(menu []string, subject string) string {
	top := slices.MaxFunc(menu, func(x, y string) int { return cmp.Compare(a.worth(x), a.worth(y)) })
	if last := a.control[subject]; last != top && slices.Contains(menu, last) && a.worth(top) <= a.worth(last)+a.limits.HoldMargin {
		return last
	}
	return top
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
		return err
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
		pick, unsure := "", false
		if menu := a.menu(state); off {
			pick = "off: " + strings.Join(menu, " ")
		} else if len(menu) == 0 {
			if a.limits.WarmMind || a.mind == nil {
				if stalled++; stalled >= patience {
					if !a.limits.WarmMind && (a.limits.WaitOnEmpty == nil || *a.limits.WaitOnEmpty) {
						a.wake("_empty", "empty", "no reflex applies to this state", line)
					} else {
						a.callFrom("_empty", "empty", "no reflex applies to this state", line, true)
					}
					stalled, patience = 0, patience*2
				}
			}
		} else {
			stalled, patience = 0, a.limits.Stall
			pick = menu[0]
			if a.decide.asks(menu) {
				if pick = a.choose(menu, line); pick == "" {
					pick, unsure = a.best(menu, subjectOf(state)), true
				}
			} else if len(menu) > 1 {
				pick = a.best(menu, subjectOf(state))
			}
			for _, name := range menu {
				a.score(name).Wanted++
				a.scored[name] = true
			}
			a.score(pick).Chosen++
			e := a.graph[pick]
			got, pred, wake, err := a.act(e, state, line)
			if err != nil {
				fb := a.standIn(pick)
				a.withdraw(pick, "failed", err.Error(), line)
				if fb != nil {
					pick, e = fb.name, fb
					a.score(pick).Chosen++
					a.scored[pick] = true
					got, pred, wake, _ = a.act(fb, state, line)
				}
			} else if a.held[pick] == "failed" {
				delete(a.held, pick)
			}
			a.control[subjectOf(state)] = pick
			if pred != nil {
				a.due[a.step+pred.Horizon] = append(a.due[a.step+pred.Horizon], forecast{pred, a.decide.keep(line), pred.Holds(state)})
			}
			a.owe(e, state, line)
			if len(e.expect) == 0 && pred == nil {
				a.score(e.name).Unbet++
				a.scored[e.name] = true
			}
			acts = append(acts, a.deliver(e, got)...)
			if wake != "" && !a.asked[pick] {
				a.asked[pick] = true
				a.callFrom(pick, "asked", wake, line, false)
			} else if wake == "" {
				delete(a.asked, pick)
			}
		}
		for name := range a.asked {
			if name != pick && name != "" {
				delete(a.asked, name)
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
		fmt.Fprintf(trace, `{"step":%d,"reflex":%q,"unsure":%t,"acts":%d,"skipped":%d,"reflex_us":%.1f,"step_us":%.1f}`+"\n", a.step, pick, unsure, len(acts), skipped, a.reflexUs, us)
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
