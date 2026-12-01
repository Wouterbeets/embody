package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"saa/resident"
)

type belief struct {
	reflex   string
	subject  string
	expect   []string
	deadline int
	until    time.Time
}

func (a *agent) target(e *edge) resident.Target {
	return resident.Target{Path: a.path(e.name), Rev: e.rev, Protocol: e.resident}
}

func (a *agent) once(name string, state []byte) ([]byte, error) {
	c := exec.Command(a.path(name))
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

func (a *agent) act(e *edge, state map[string]any, line []byte) ([]json.RawMessage, *resident.Predict, error) {
	if e.resident != "" {
		acts, pred, us, err := a.pool.Act(e.name, a.target(e), state, line)
		a.reflexUs = us
		if err != nil {
			return nil, nil, fmt.Errorf("resident reflex: %w", err)
		}
		return acts, pred, nil
	}
	t0 := time.Now()
	out, err := a.once(e.name, line)
	a.reflexUs = float64(time.Since(t0).Nanoseconds()) / 1000
	if err != nil {
		return nil, nil, fmt.Errorf("reflex: %w", err)
	}
	var acts []json.RawMessage
	for _, l := range bytes.Split(out, []byte("\n")) {
		var ev struct {
			Name    string
			Payload json.RawMessage
		}
		if json.Unmarshal(l, &ev) == nil && ev.Name == "saa.act" {
			acts = append(acts, ev.Payload)
		}
	}
	return acts, nil, nil
}

func (a *agent) sense(state map[string]any, line []byte) []byte {
	changed := false
	for _, e := range a.graph {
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
			a.note("saa.failed", map[string]any{"name": e.name, "why": err.Error()})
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

func (a *agent) allowed(act json.RawMessage) bool {
	if a.limits.PerStep == 0 && a.limits.PerDay == 0 {
		return true
	}
	var fields map[string]any
	if json.Unmarshal(act, &fields) == nil {
		for _, g := range a.limits.Free {
			if holdsOne(g, fields) {
				return true
			}
		}
	}
	now := time.Now()
	for len(a.sent) > 0 && now.Sub(a.sent[0]) >= 24*time.Hour {
		a.sent = a.sent[1:]
	}
	if (a.limits.PerDay > 0 && len(a.sent) >= a.limits.PerDay) || (a.limits.PerStep > 0 && a.stepSent >= a.limits.PerStep) {
		return false
	}
	a.sent = append(a.sent, now)
	a.stepSent++
	return true
}

func (a *agent) deopt(name, why string, line []byte) {
	a.deopted[name] = true
	a.pool.Drop(name)
	a.record("saa.deopt", map[string]any{"reflex": name, "why": why, "step": a.step})
	a.wake(fmt.Sprintf("the reflex %s was taken off the menu: %s", name, why), line)
}

func (a *agent) check(state map[string]any, line []byte) {
	for _, p := range a.due[a.step] {
		field, want, got, _, tol, ok := p.Check(state)
		if ok {
			a.misses[p.Reflex] = 0
			continue
		}
		a.misses[p.Reflex]++
		threshold := a.limits.Deopt
		if e := a.graph[p.Reflex]; e != nil && e.deopt > 0 {
			threshold = e.deopt
		}
		if a.misses[p.Reflex] == 1 {
			a.note("saa.surprised", map[string]any{"reflex": p.Reflex, "field": field, "expected": want, "got": got, "tol": tol, "step": a.step})
		}
		if a.misses[p.Reflex] >= threshold && !a.deopted[p.Reflex] {
			a.deopt(p.Reflex, fmt.Sprintf("%d predictions in a row missed; last: %s expected %g, got %g (tolerance %g)", a.misses[p.Reflex], field, want, got, tol), line)
		}
	}
	delete(a.due, a.step)
	for key, b := range a.owed {
		if b.subject != subjectOf(state) {
			continue
		}
		late := (b.until.IsZero() && a.step >= b.deadline) || (!b.until.IsZero() && time.Now().After(b.until))
		switch {
		case holds(b.expect, state):
			delete(a.owed, key)
			a.surprised[key] = false
		case late:
			delete(a.owed, key)
			if !a.surprised[key] {
				a.surprised[key] = true
				a.record("saa.surprised", map[string]any{"reflex": b.reflex, "subject": b.subject, "expected": b.expect, "state": json.RawMessage(line), "step": a.step})
				a.wake(fmt.Sprintf("the reflex %s expected %s and the world did not do that", b.reflex, strings.Join(b.expect, " ")), line)
			}
		}
	}
}

func subjectOf(state map[string]any) string {
	if s, ok := state["subject"].(string); ok {
		return s
	}
	return ""
}

func (a *agent) owe(e *edge, state map[string]any) {
	key := e.name + "\x00" + subjectOf(state)
	if len(e.expect) == 0 || a.owed[key] != nil {
		return
	}
	b := &belief{reflex: e.name, subject: subjectOf(state), expect: e.expect, deadline: a.step + 1}
	if n, err := strconv.Atoi(e.within); err == nil && n > 0 {
		b.deadline = a.step + n
	} else if d, err := time.ParseDuration(e.within); err == nil {
		b.until = time.Now().Add(d)
	}
	a.owed[key] = b
}

func (a *agent) decide(menu []string, state []byte) string {
	c := exec.Command(filepath.Join(a.dir, "decide"))
	c.Dir = a.dir
	c.Env = append(os.Environ(), "SELF_HOME="+a.home)
	c.Stdin = strings.NewReader(strings.Join(menu, "\n") + "\n" + string(state) + "\n")
	out, err := c.Output()
	pick := strings.TrimSpace(string(out))
	for _, name := range menu {
		if err == nil && name == pick {
			return name
		}
	}
	return menu[0]
}

func (a *agent) run() error {
	defer a.pool.Close()
	for _, e := range a.graph {
		if e.resident != "" {
			if err := a.pool.Start(e.name, a.target(e)); err != nil {
				a.note("saa.failed", map[string]any{"name": e.name, "why": err.Error()})
			}
		}
	}
	world := exec.Command(filepath.Join(a.dir, "world"))
	world.Dir = a.dir
	world.Env = append(os.Environ(), "SELF_HOME="+a.home, "SAA_DIR="+a.dir)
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

	stalled, patience := 0, a.limits.Stall
	lines := bufio.NewScanner(out)
	lines.Buffer(make([]byte, 1<<20), 1<<24)
	reply := make([]byte, 0, 256)
	for lines.Scan() {
		t0 := time.Now()
		line := append([]byte(nil), lines.Bytes()...)
		var state map[string]any
		if json.Unmarshal(line, &state) != nil {
			continue
		}
		a.step++
		a.stepSent, a.reflexUs = 0, 0
		a.check(state, line)
		line = a.sense(state, line)
		var acts []json.RawMessage
		pick := ""
		if menu := a.menu(state); exists(filepath.Join(a.dir, "off")) {
			pick = "off"
		} else if len(menu) == 0 {
			if stalled++; stalled >= patience {
				a.wake("no reflex applies to this state", line)
				stalled, patience = 0, patience*2
			}
		} else {
			stalled, patience = 0, a.limits.Stall
			pick = menu[0]
			if len(menu) > 1 {
				pick = a.decide(menu, line)
			}
			e := a.graph[pick]
			var pred *resident.Predict
			var err error
			if acts, pred, err = a.act(e, state, line); err != nil {
				acts = nil
				a.deopt(pick, err.Error(), line)
				if fb := a.graph[e.fallback]; fb != nil {
					pick = fb.name
					acts, pred, _ = a.act(fb, state, line)
				}
			}
			if pred != nil {
				a.due[a.step+pred.Horizon] = append(a.due[a.step+pred.Horizon], pred)
			}
			ran := a.graph[pick]
			if ran == nil {
				ran = e
			}
			a.owe(ran, state)
			kept := acts[:0]
			for _, act := range acts {
				if !a.allowed(act) {
					a.note("saa.limited", map[string]any{"reflex": pick, "act": act})
					continue
				}
				kept = append(kept, act)
				if ran.resident == "" {
					a.note("saa.sent", map[string]any{"reflex": pick, "act": act})
				}
			}
			acts = kept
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
			break
		}
		fmt.Fprintf(trace, `{"step":%d,"reflex":%q,"acts":%d,"reflex_us":%.1f,"step_us":%.1f}`+"\n", a.step, pick, len(acts), a.reflexUs, us)
		a.flush()
	}
	in.Close()
	a.flush()
	if err := world.Wait(); err != nil {
		return fmt.Errorf("the world ended badly: %w", err)
	}
	return nil
}
