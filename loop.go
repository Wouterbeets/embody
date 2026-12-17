package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"maps"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/wouterbeets/embody/resident"
)

// observe logs the events the world reports and runs the commands that
// handle them (# on:), returning their acts.
func (a *agent) observe(events []any, line []byte, off bool) []json.RawMessage {
	var acts []json.RawMessage
	handlers := a.cache().eventHandlers
	for _, raw := range events {
		ev, _ := raw.(map[string]any)
		name, _ := ev["name"].(string)
		if name == "" {
			continue
		}
		name = "world." + name
		a.note(name, ev["payload"])
		if off {
			continue
		}
		payload, _ := ev["payload"].(map[string]any)
		for _, e := range handlers[name] {
			if holdsAll(e.when, payload, nil) {
				acts = append(acts, a.trigger(e, name, ev["payload"], line)...)
			}
		}
	}
	return acts
}

func (a *agent) trigger(e *edge, event string, payload any, line []byte) []json.RawMessage {
	in, _ := json.Marshal(map[string]any{"name": event, "payload": payload})
	var got resident.Reply
	out, err := a.once(e.name, in)
	if err == nil {
		got, err = parseOut(e.name, out)
	}
	if err != nil {
		a.note("embody.failed", map[string]any{"name": e.name, "why": err.Error()})
		return nil
	}
	a.note("embody.triggered", map[string]any{"reflex": e.name, "event": event})
	acts := a.deliver(e, got.Acts)
	if got.Wake != "" {
		a.callFrom(notice{"", causeAsked, got.Wake, line, ""}, false)
	}
	return acts
}

// clock wakes the mind when it has not looked for wake_every, in states or
// in time. A warm mind that is still awake is nudged instead, when its log
// has been quiet that long.
func (a *agent) clock(line []byte) {
	every, s := a.limits.WakeEvery, a.mind
	switch {
	case s != nil && every.dur > 0 && a.limits.WarmMind:
		a.looked()
		if last, ok := s.quietSince(); ok && time.Since(last) >= every.dur && last.After(s.clocked) {
			s.clocked = time.Now()
			a.callFrom(notice{"_timer", causeClock, fmt.Sprintf("you have been quiet since %s, %v ago, without calling embody sleep: look at the world again, then sleep or watch", last.Format("15:04:05.000"), time.Since(last).Round(time.Second)), line, ""}, true)
		}
	case s != nil:
		a.looked()
	case every.steps > 0 && a.step-a.lastWake >= every.steps:
		a.looked()
		a.callFrom(notice{"_timer", causeClock, fmt.Sprintf("%d states have passed since you last looked", every.steps), line, ""}, false)
	case every.dur > 0 && time.Since(a.lastWakeAt) >= every.dur:
		a.looked()
		a.callFrom(notice{"_timer", causeClock, fmt.Sprintf("%v has passed since you last looked", every.dur), line, ""}, false)
	}
	a.daily(line)
}

// daily wakes the mind for its review, once a day at wake_daily.
func (a *agent) daily(line []byte) {
	if a.limits.WakeDaily == "" {
		return
	}
	if a.dailyParsed != a.limits.WakeDaily {
		a.dailyParsed = a.limits.WakeDaily
		if at, err := time.Parse("15:04", a.limits.WakeDaily); err == nil {
			a.dailyMin = at.Hour()*60 + at.Minute()
		} else {
			a.dailyMin = -1
		}
	}
	if a.dailyMin < 0 {
		return
	}
	now := time.Now()
	if now.Hour()*60+now.Minute() < a.dailyMin {
		return
	}
	today := now.Format("2006-01-02")
	if a.dailyDone == today {
		return
	}
	stamp := filepath.Join(a.runs, "daily")
	if done, _ := os.ReadFile(stamp); string(done) == today {
		a.dailyDone = today
		return
	}
	_ = os.WriteFile(stamp, []byte(today), 0o644) // if the stamp cannot be kept, the review comes round again
	a.dailyDone = today
	a.callFrom(notice{"_timer", causeClock, "the daily review: look over what the body did and what it should do better", line, ""}, false)
}

// sense runs the senses whose guards hold and merges what they see into the state.
func (a *agent) sense(state map[string]any, line []byte) []byte {
	senses := a.cache().senses
	if len(senses) == 0 {
		return line
	}
	changed := false
	clear(a.sensed)
	if a.sensed == nil {
		a.sensed = map[string]bool{}
	}
	for _, e := range senses {
		if !holdsAll(e.senses, state, nil) {
			continue
		}
		seen, err := a.look(e, state, line)
		if err != nil {
			a.note("embody.failed", map[string]any{"name": e.name, "why": err.Error()})
			continue
		}
		a.merge(state, seen)
		if a.fieldSources != nil {
			for k := range seen {
				if a.sensed[k] {
					a.fieldSources[k] = "sense:" + e.name
				}
			}
		}
		changed = true
	}
	if changed {
		line, _ = json.Marshal(state)
	}
	return line
}

func (a *agent) merge(state, seen map[string]any) {
	if a.sensed == nil {
		a.sensed = map[string]bool{}
	}
	for k, v := range seen {
		if _, world := state[k]; !world || a.sensed[k] {
			state[k], a.sensed[k] = v, true
		}
	}
}

func (a *agent) look(e *edge, state map[string]any, line []byte) (map[string]any, error) {
	if e.resident != resident.OneShot {
		return a.pool.Sense(e.name, a.target(e), state, line)
	}
	var seen map[string]any
	out, err := a.once(e.name, line)
	if err == nil {
		err = json.Unmarshal(bytes.TrimSpace(out), &seen)
	}
	return seen, err
}

// latest holds the newest state the world has sent and the loop has not read yet.
type latest struct {
	mu      sync.Mutex
	line    []byte
	skipped int
	end     error
	ready   chan struct{}
	done    chan struct{}
}

// drain reads the world's states as they come. A state the loop was too slow
// for is dropped, but its events are carried into the next.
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

// ended says why the world's output stopped, or "" while it has not.
func (l *latest) ended() string {
	select {
	case <-l.done:
	default:
		return ""
	}
	if l.end != nil {
		return "reading the world failed: " + l.end.Error()
	}
	return "the world closed its output"
}

func (l *latest) take() ([]byte, int) {
	l.mu.Lock()
	defer l.mu.Unlock()
	line, skipped := l.line, l.skipped
	l.line, l.skipped = nil, 0
	return line, skipped
}

// carry moves the events of a state that was skipped into the one that replaces it.
func carry(old, next []byte) []byte {
	var o, n map[string]any
	if !bytes.Contains(old, []byte(`"events"`)) || json.Unmarshal(old, &o) != nil || json.Unmarshal(next, &n) != nil {
		return next
	}
	kept, _ := o["events"].([]any)
	more, _ := n["events"].([]any)
	if len(kept) == 0 {
		return next
	}
	n["events"] = append(kept, more...)
	if b, err := json.Marshal(n); err == nil {
		return b
	}
	return next
}

// run drives the world until it ends: a state in, the body's acts out.
func (a *agent) run() error {
	defer a.pool.Close()
	if err := a.startCtl(); err != nil {
		return fmt.Errorf("start the control socket: %w", err)
	}
	defer a.stopCtl()
	if err := a.loadField(); err != nil {
		return err
	}
	for _, e := range a.graph {
		if e.resident == resident.OneShot {
			continue
		}
		if err := a.pool.Start(e.name, a.target(e)); err != nil {
			a.note("embody.failed", map[string]any{"name": e.name, "why": err.Error()})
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
	trace, err := os.OpenFile(filepath.Join(a.runs, "trace.jsonl"), os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644)
	if err != nil {
		return fmt.Errorf("open the trace: %w", err)
	}
	defer trace.Close()
	why := a.loop(drain(out), in, bufio.NewWriterSize(trace, 1<<16))
	a.cancelProbe()
	if a.experiment != nil {
		a.closeExperiment("world ended")
	}
	in.Close()
	a.shutdown()
	a.keepScores()
	err = world.Wait()
	if err != nil {
		why += "; the world exited with " + err.Error()
	}
	fmt.Fprintf(os.Stderr, "embody: the world ended after step %d: %s\n", a.step, why)
	if snap := a.fieldSummary(); snap != nil {
		a.record("embody.ended", map[string]any{"step": a.step, "why": why, "tissue": snap})
	} else {
		a.record("embody.ended", map[string]any{"step": a.step, "why": why})
	}
	if err != nil {
		return fmt.Errorf("the world ended badly: %w", err)
	}
	return a.saveField()
}

// loop answers each state the world sends until the world stops, and says why it stopped.
func (a *agent) loop(frames *latest, world io.Writer, trace *bufio.Writer) string {
	defer func() { _ = trace.Flush() }() // a trace that cannot be written does not stop the body
	a.stalled, a.patience = 0, a.limits.Stall
	flushed, scored := time.Now(), time.Now()
	reply := make([]byte, 0, 256)
	traceBuf := make([]byte, 0, 256)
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
			if why := frames.ended(); why != "" {
				return why
			}
			continue
		}
		a.lastState = line
		t0 := time.Now()
		r, ok := a.stepLine(line)
		if !ok {
			continue
		}
		reply = answer(reply, r.acts)
		us := float64(time.Since(t0).Nanoseconds()) / 1000
		var slots map[string]string
		if len(a.tickSlots) > 0 {
			slots = maps.Clone(a.tickSlots)
		}
		a.recordFrame(tickFrame{
			Step: a.step, At: t0, RawState: line, State: a.lastPostState,
			Pick: r.pick, Proposed: r.proposed, Unsure: r.unsure, Failed: r.failed,
			Acts: r.acts, ReflexUs: a.reflexUs, StepUs: us, Slots: slots,
		})
		if _, err := world.Write(reply); err != nil {
			return "writing to the world failed: " + err.Error()
		}
		traceBuf = appendTrace(traceBuf, a.step, r.pick, r.proposed, r.unsure, len(r.acts), skipped, a.reflexUs, us)
		_, _ = trace.Write(traceBuf)
		if time.Since(flushed) > time.Second {
			flushed = time.Now()
			_ = trace.Flush()
		}
		if a.pendingAttempts >= 256 {
			a.keepScores()
		}
		if time.Since(scored) > time.Minute {
			scored = time.Now()
			a.keepScores()
			a.fieldSummary()
			if err := a.saveField(); err != nil {
				fmt.Fprintln(os.Stderr, "embody:", err)
			}
		}
		a.flush()
	}
}

// appendTrace formats one trace.jsonl line into buf without fmt reflection.
func appendTrace(buf []byte, step int, pick string, proposed int, unsure bool, acts, skipped int, reflexUs, stepUs float64) []byte {
	buf = append(buf[:0], `{"step":`...)
	buf = strconv.AppendInt(buf, int64(step), 10)
	buf = append(buf, `,"reflex":`...)
	buf = strconv.AppendQuote(buf, pick)
	buf = append(buf, `,"proposed":`...)
	buf = strconv.AppendInt(buf, int64(proposed), 10)
	buf = append(buf, `,"unsure":`...)
	buf = strconv.AppendBool(buf, unsure)
	buf = append(buf, `,"acts":`...)
	buf = strconv.AppendInt(buf, int64(acts), 10)
	buf = append(buf, `,"skipped":`...)
	buf = strconv.AppendInt(buf, int64(skipped), 10)
	buf = append(buf, `,"reflex_us":`...)
	buf = strconv.AppendFloat(buf, reflexUs, 'f', 1, 64)
	buf = append(buf, `,"step_us":`...)
	buf = strconv.AppendFloat(buf, stepUs, 'f', 1, 64)
	return append(buf, "}\n"...)
}

// answer is the line the world reads after a state: the acts, in buf.
func answer(buf []byte, acts []json.RawMessage) []byte {
	buf = append(buf[:0], `{"acts":[`...)
	for i, act := range acts {
		if i > 0 {
			buf = append(buf, ',')
		}
		buf = append(buf, act...)
	}
	return append(buf, "]}\n"...)
}

// stepLine parses a JSON state line without full map reflection and advances one tick.
func (a *agent) stepLine(line []byte) (slotRun, bool) {
	if err := a.doc.Parse(line); err != nil {
		return slotRun{}, false
	}
	return a.advanceFrame(frame{doc: &a.doc}, line), true
}

func (a *agent) isOff() bool {
	if a.offPath == "" && a.dir != "" {
		a.offPath = filepath.Join(a.dir, "off")
	}
	if a.offPath == "" {
		return false
	}
	now := time.Now()
	if a.offCheckedAt.IsZero() || now.Sub(a.offCheckedAt) >= 5*time.Millisecond {
		a.offCached = syscall.Access(a.offPath, 0) == nil
		a.offCheckedAt = now
	}
	return a.offCached
}

func (a *agent) recordDispatched(r slotRun) {
	a.lastDispatchedStep = a.step
	a.lastDispatchedPick = r.pick
	a.lastDispatchedActs = make([]json.RawMessage, len(r.acts))
	for i, act := range r.acts {
		a.lastDispatchedActs[i] = bytes.Clone(act)
	}
	b := make([]byte, 0, 128)
	b = append(b, `{"step":`...)
	b = strconv.AppendInt(b, int64(a.step), 10)
	b = append(b, `,"pick":`...)
	b = strconv.AppendQuote(b, r.pick)
	b = append(b, `,"acts":[`...)
	for i, act := range a.lastDispatchedActs {
		if i > 0 {
			b = append(b, ',')
		}
		b = append(b, act...)
	}
	b = append(b, "]}"...)
	a.lastDispatchedRaw = b
}

func (a *agent) advanceFrame(f frame, line []byte) (out slotRun) {
	defer func() { a.recordDispatched(out) }()
	if d, ok := f.dt(); ok && d > 0 {
		a.dt = d
	}
	a.step++
	a.stepSent, a.reflexUs = 0, 0
	off := a.isOff()
	var acts []json.RawMessage
	if f.hasEvents() {
		if events, _ := f.asMap()["events"].([]any); len(events) > 0 {
			acts = a.observe(events, line, off)
			a.flush()
		}
	}
	a.clock(line)
	a.markWorldFieldsFrame(&f)
	if len(a.sensed) > 0 {
		clear(a.sensed)
	}
	if len(a.cache().senses) > 0 {
		line = a.sense(f.asMap(), line)
	}
	a.lastPostState = line
	if len(a.tickSlots) > 0 {
		clear(a.tickSlots)
	}
	a.checkFrame(&f, line)
	a.checkExperiment(&f, line)
	a.rearmCheck()
	a.checkWorldAskFrame(&f, line)
	if off {
		a.checkOwnership(&f)
		return slotRun{pick: "off: " + a.worldMenuSummaryFrame(&f), acts: acts}
	}
	if a.probe != nil {
		if r, probed := a.stepProbe(f.asMap(), line); probed {
			a.checkOwnership(&f)
			r.acts = append(acts, r.acts...)
			return r
		}
	}
	a.tissue.beginTick(
		a.historyTrust,
		a.off,
	)
	r := a.runSlotsFrame(&f, line)
	a.checkOwnership(&f)
	a.tissue.endTick()
	if len(acts) > 0 {
		r.acts = append(acts, r.acts...)
	}
	a.stall(r, line)
	for _, rs := range a.reflexes {
		if !rs.asking {
			rs.asked = ""
		}
		rs.asking = false
	}
	return r
}

func (a *agent) markWorldFieldsFrame(f *frame) {
	if a.fieldSources == nil {
		return
	}
	if f.m != nil {
		for k := range f.m {
			if k != "events" && k != "embody" && a.fieldSources[k] != "world" {
				a.fieldSources[k] = "world"
			}
		}
		return
	}
	if f.doc == nil {
		return
	}
	f.doc.ForEachRootKey(func(kb []byte) {
		if string(kb) == "events" || string(kb) == "embody" {
			return
		}
		if a.fieldSources[string(kb)] != "world" {
			a.fieldSources[string(kb)] = "world"
		}
	})
}

func (a *agent) checkWorldAskFrame(f *frame, line []byte) {
	reason := f.wakeReason()
	if a.worldAsked != reason && reason != "" {
		a.callFrom(notice{"_sense", causeAsked, reason, line, ""}, false)
	}
	a.worldAsked = reason
}

func (a *agent) worldMenuSummaryFrame(f *frame) string {
	var names []string
	for _, slot := range a.slots {
		if isWorldSlot(slot) {
			names = append(names, a.menuForSlotFrame(slot, f)...)
		}
	}
	return strings.Join(names, " ")
}

func (a *agent) runSlotsFrame(f *frame, line []byte) slotRun {
	n := len(a.graph)
	if cap(a.propsBuf) < n {
		a.propsBuf = make([]proposal, 0, n)
	}
	if cap(a.shmResps) < n {
		a.shmResps = make([]resident.SHMBatchResp, 0, n)
	}
	a.propsBuf = a.propsBuf[:0]
	a.propPtrsBuf = a.propPtrsBuf[:0]
	a.wantingBuf = a.wantingBuf[:0]
	a.shmResps = a.shmResps[:0]
	a.worldsBuf = a.worldsBuf[:0]
	for _, slot := range a.slots {
		if !isWorldSlot(slot) {
			line = a.runInternal(slot, f.asMap(), line)
			continue
		}
		var plan slotPlan
		line, plan = a.planFrame(slot, f, line)
		a.worldsBuf = append(a.worldsBuf, plan)
	}
	a.lastPostState = line
	return a.commitWorldFrame(a.worldsBuf, f, line)
}

// stall counts the states in a row that no reflex wanted, and wakes the mind
// when they reach the stall limit, which doubles each time.
func (a *agent) stall(r slotRun, line []byte) {
	empty := notice{"_empty", causeEmpty, "no reflex wants this state", line, ""}
	switch {
	case r.proposed > 0 || r.failed:
		a.stalled, a.patience = 0, a.limits.Stall
		return
	case !a.limits.WarmMind && a.mind != nil:
		return
	case a.stalled+1 < a.patience:
		a.stalled++
		return
	case !a.limits.WarmMind && a.limits.WaitOnEmpty:
		a.wake(empty)
	default:
		a.callFrom(empty, true)
	}
	a.stalled, a.patience = 0, a.patience*2
}
