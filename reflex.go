package main

import (
	"bytes"
	"cmp"
	"context"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/wouterbeets/embody/resident"
)

// A proposal is what one reflex offered for one state.
type proposal struct {
	e       *edge
	want    float64
	acts    []json.RawMessage
	expects []*expectation
	wake    string
	trust   float64
	covered bool // continuing a named attempt on this subject
	shm     *resident.SHMBatchResp
}

func (p *proposal) worth() float64 { return p.want * p.trust }

func (p *proposal) hasExpects() bool {
	return len(p.expects) > 0 || (p.shm != nil && p.shm.HasPredict)
}

func (p *proposal) hasActs() bool {
	return len(p.acts) > 0 || p.shm != nil
}

func (p *proposal) materializeActs() []json.RawMessage {
	if len(p.acts) == 0 && p.shm != nil {
		p.acts = []json.RawMessage{p.shm.FormatAct(nil)}
	}
	return p.acts
}

func (p *proposal) takeSHMExpect() *expectation {
	if p.shm == nil || !p.shm.HasPredict {
		return nil
	}
	shm := p.shm
	p.shm = nil
	return shmExpectation(shm)
}

func (a *agent) target(e *edge) resident.Target {
	p := e.runPath
	if p == "" {
		p = a.path(e.name)
		e.runPath = p
	}
	return resident.Target{Path: p, Rev: e.rev, Protocol: e.resident}
}

// once runs a command for one line of input and returns what it printed.
func (a *agent) once(name string, state []byte) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
	defer cancel()
	c := exec.CommandContext(ctx, a.path(name))
	c.WaitDelay = time.Second
	c.Dir = a.playground
	c.Env = append(os.Environ(), "SELF_HOME="+a.home)
	c.Stdin = bytes.NewReader(append(state[:len(state):len(state)], '\n'))
	var errb bytes.Buffer
	c.Stderr = &errb
	out, err := c.Output()
	if err != nil {
		return nil, fmt.Errorf("%s: %w %s", name, err, strings.TrimSpace(errb.String()))
	}
	return out, nil
}

// proposes reports whether a line a one-shot reflex printed is a reply, not other output.
func proposes(line []byte) bool {
	var obj map[string]json.RawMessage
	_ = json.Unmarshal(line, &obj) // the caller has read it as an object already
	return slices.ContainsFunc([]string{"acts", "want", "expect", "wake_mind", "predict"}, func(k string) bool { return obj[k] != nil })
}

// parseOut reads what a one-shot reflex printed: embody.act and embody.wake
// events, and reply lines as a resident would send them.
func parseOut(name string, out []byte) (resident.Reply, error) {
	var r resident.Reply
	var err error
	for _, l := range bytes.Split(out, []byte("\n")) {
		var ev struct {
			Name    string          `json:"name"`
			Payload json.RawMessage `json:"payload"`
		}
		if l = bytes.TrimSpace(l); len(l) == 0 || l[0] != '{' || json.Unmarshal(l, &ev) != nil {
			continue
		}
		switch {
		case ev.Name == "embody.act":
			if resident.Wrapped(ev.Payload) {
				err = resident.ErrWrapped
			}
			r.Acts = append(r.Acts, ev.Payload)
		case ev.Name == "embody.wake":
			var w struct {
				Why string `json:"why"`
			}
			_ = json.Unmarshal(ev.Payload, &w) // a wake that gives no reason still wakes
			r.Wake = cmp.Or(w.Why, "a reflex asked for you")
		case ev.Name == "" && proposes(l):
			p, perr := resident.ParseLine(name, l)
			if perr != nil {
				err = perr
				continue
			}
			r.Add(p)
		}
	}
	if err != nil {
		return r, fmt.Errorf("read the reflex's output: %w", err)
	}
	return r, nil
}

// actFrame asks a reflex what it would do in this state.
func (a *agent) actFrame(e *edge, f *frame, line []byte) (resident.Reply, error) {
	if e.resident == resident.SHM {
		meta := a.embodyMeta(e.name)
		r, us, err := a.pool.ActState(e.name, a.target(e), f.doc, f.m, &meta, line)
		a.reflexUs += us
		if err != nil {
			return r, fmt.Errorf("resident reflex: %w", err)
		}
		return r, nil
	}
	if e.resident != resident.OneShot {
		r, us, err := a.pool.ActState(e.name, a.target(e), nil, nil, nil, a.inputJSONL(e, line))
		a.reflexUs += us
		if err != nil {
			return r, fmt.Errorf("resident reflex: %w", err)
		}
		return r, nil
	}
	t0 := time.Now()
	out, err := a.once(e.name, a.inputJSONL(e, line))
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

// withField adds a field to a JSON object without parsing it.
func withField(line []byte, key string, v any) []byte {
	b, err := json.Marshal(v)
	if err != nil {
		return line
	}
	return withRawField(line, key, b)
}

func withRawField(line []byte, key string, raw []byte) []byte {
	t := bytes.TrimSpace(line)
	if len(t) < 2 || t[0] != '{' || t[len(t)-1] != '}' {
		return line
	}
	out := make([]byte, 0, len(t)+len(key)+len(raw)+4)
	out = append(out, t[:len(t)-1]...)
	if len(bytes.TrimSpace(t[1:len(t)-1])) > 0 {
		out = append(out, ',')
	}
	out = strconv.AppendQuote(out, key)
	out = append(out, ':')
	out = append(out, raw...)
	return append(out, '}')
}

// propose turns a reflex's reply into a proposal: how much it wants the
// state, by its reply or its header, and the bets it stakes on its acts.
func (a *agent) propose(e *edge, state map[string]any, line []byte) (*proposal, error) {
	return a.proposeFrame(e, &frame{m: state}, line)
}

func (a *agent) proposeFrame(e *edge, f *frame, line []byte) (*proposal, error) {
	actFrame, actLine := f, line
	if a.tissue.active() {
		modState, modLine := a.tissue.modulateInput(e.name, f.asMap(), line, e.resident == resident.SHM)
		actFrame, actLine = &frame{m: modState}, modLine
	}
	r, err := a.actFrame(e, actFrame, actLine)
	if err != nil {
		return nil, fmt.Errorf("ask for a proposal: %w", err)
	}
	return a.buildProposal(e, r)
}

func (a *agent) buildProposal(e *edge, r resident.Reply) (*proposal, error) {
	p, err := replyProposal(e, r)
	if err == nil {
		p.want = a.tissue.modulateWant(e.name, p.want)
	}
	return p, err
}

func replyProposal(e *edge, r resident.Reply) (*proposal, error) {
	p := &proposal{e: e, acts: r.Acts, wake: r.Wake, expects: slices.Clip(e.expectations)}
	switch {
	case r.HasWant && !(r.Want >= 0 && r.Want <= 1):
		return nil, fmt.Errorf("reflex: %s: want %g is not from 0 to 1", e.name, r.Want)
	case r.HasWant:
		p.want = r.Want
	case len(e.when) > 0 || len(r.Acts) > 0:
		p.want = e.want
	}
	if r.Expect != nil {
		var err error
		if p.expects, err = parseExpect(r.Expect); err != nil {
			return nil, fmt.Errorf("reflex: %s: %w", e.name, err)
		}
	}
	if r.Predict != nil {
		if len(p.expects) > 0 && p.expects[0].ID != "" {
			return nil, fmt.Errorf("reflex %s: use one named attempt or a streaming predict, not both", e.name)
		}
		p.expects = append(p.expects, predictExpectation(r.Predict)...)
	}
	return p, nil
}

func (a *agent) embodyMeta(name string) resident.EmbodyMeta {
	meta := resident.EmbodyMeta{Signal: a.mindSignal}
	for slot, s := range a.slotStates {
		if s.fallback {
			if meta.Fallbacks == nil {
				meta.Fallbacks = map[string]bool{}
			}
			meta.Fallbacks[slot] = true
		}
	}
	if rs := a.reflexes[name]; rs != nil && rs.told.step > 0 {
		meta.HasTold = true
		meta.Step = rs.told.step
		meta.Mine = rs.told.mine
	}
	return meta
}

// inputJSONL attaches the "embody" object to a JSON line when needed, using a
// zero-reflection fast path for the common case (no fallbacks, no last_bet).
func (a *agent) inputJSONL(e *edge, line []byte) []byte {
	hasFallback := false
	for _, s := range a.slotStates {
		if s.fallback {
			hasFallback = true
			break
		}
	}
	rs := a.reflexes[e.name]
	var t told
	var lastBet *betOutcome
	if rs != nil {
		t, lastBet = rs.told, rs.lastBet
	}
	if t.step == 0 && lastBet == nil && !hasFallback && a.mindSignal == 0 {
		return line
	}
	if !hasFallback && lastBet == nil {
		var buf [256]byte
		b := append(buf[:0], `{"signal":`...)
		b = strconv.AppendFloat(b, a.mindSignal, 'g', -1, 64)
		if t.step > 0 {
			b = append(b, `,"step":`...)
			b = strconv.AppendInt(b, int64(t.step), 10)
			b = append(b, `,"chosen":`...)
			b = strconv.AppendQuote(b, t.chosen)
			b = append(b, `,"mine":`...)
			b = strconv.AppendBool(b, t.mine)
		}
		if a.lastDispatchedStep > 0 && len(a.lastDispatchedRaw) > 0 {
			b = append(b, `,"dispatched":`...)
			b = append(b, a.lastDispatchedRaw...)
		}
		b = append(b, '}')
		return withRawField(line, "embody", b)
	}
	return a.input(e, nil, line)
}

// input is the state as one reflex gets it: with an "embody" field that says
// how the last choice went for it, which slots run on a fallback, what embody
// dispatched to the world, and how close the body is to waking the mind.
func (a *agent) input(e *edge, state map[string]any, line []byte) []byte {
	em := map[string]any{"signal": a.mindSignal}
	fallbacks := map[string]any{}
	for slot, s := range a.slotStates {
		if s.fallback {
			fallbacks[slot] = 1.0
		}
	}
	if len(fallbacks) > 0 {
		em["fallback"] = fallbacks
	}
	rs := a.reflex(e.name)
	t := rs.told
	if t.step > 0 {
		em["step"], em["chosen"], em["mine"] = float64(t.step), t.chosen, t.mine
	}
	if a.lastDispatchedStep > 0 {
		acts := a.lastDispatchedActs
		if acts == nil {
			acts = []json.RawMessage{}
		}
		em["dispatched"] = map[string]any{
			"step": float64(a.lastDispatchedStep),
			"pick": a.lastDispatchedPick,
			"acts": acts,
		}
	}
	if last := rs.feedback(state, line); last != nil {
		em["last_bet"] = last
	}
	switch {
	case e.resident == resident.SHM && state != nil:
		state["embody"] = em
	case t.step > 0 || rs.lastBet != nil || len(fallbacks) > 0 || a.mindSignal > 0:
		return withField(line, "embody", em)
	}
	return line
}

func (a *agent) recovered(name string) {
	if r := a.reflexes[name]; r != nil && r.held == causeFailed {
		r.held, r.failure = "", ""
	}
}

func (a *agent) standInProposal(e *edge, err error, asked map[string]bool, f *frame, line []byte) *proposal {
	fallback := a.standIn(e.name)
	a.withdraw(e.name, causeFailed, err.Error(), line, 0, "")
	for fb := fallback; fb != nil && !asked[fb.name]; {
		asked[fb.name] = true
		fp, ferr := a.proposeFrame(fb, f, line)
		if ferr == nil {
			a.recovered(fb.name)
			return fp
		}
		next := a.standIn(fb.name)
		a.withdraw(fb.name, causeFailed, ferr.Error(), line, 0, "")
		fb = next
	}
	return nil
}

func (a *agent) canBatchSHM(admitted []string) bool {
	if len(admitted) == 0 || a.tissue.active() {
		return false
	}
	for _, name := range admitted {
		e := a.graph[name]
		if e == nil || e.resident != resident.SHM {
			return false
		}
	}
	return true
}

func (a *agent) proposalsBatchSHM(admitted []string, f *frame, line []byte) ([]*proposal, []byte, bool) {
	n := len(admitted)
	a.shmReqs = a.shmReqs[:0]
	for _, name := range admitted {
		e := a.graph[name]
		a.shmReqs = append(a.shmReqs, resident.SHMBatchReq{
			Name:   e.name,
			Target: a.target(e),
			Meta:   a.embodyMeta(e.name),
		})
	}
	respStart := len(a.shmResps)
	if cap(a.shmResps) < respStart+n {
		grown := make([]resident.SHMBatchResp, respStart+n)
		copy(grown, a.shmResps)
		a.shmResps = grown
	} else {
		a.shmResps = a.shmResps[:respStart+n]
	}
	resps := a.shmResps[respStart : respStart+n]
	a.reflexUs += a.pool.ActBatchSHM(a.shmReqs, resps, f.doc, f.m)
	ptrStart := len(a.propPtrsBuf)
	failed := false
	var asked map[string]bool
	for i, name := range admitted {
		e := a.graph[name]
		resp := &resps[i]
		err := resp.Err
		var want float64
		if err == nil {
			switch {
			case resp.HasWant && !(resp.Want >= 0 && resp.Want <= 1):
				err = fmt.Errorf("reflex: %s: want %g is not from 0 to 1", e.name, resp.Want)
			case resp.HasWant:
				want = resp.Want
			default:
				want = e.want
			}
		} else {
			err = fmt.Errorf("ask for a proposal: resident reflex: %w", err)
		}
		if err == nil {
			a.recovered(e.name)
			a.propsBuf = append(a.propsBuf, proposal{e: e, want: want, expects: e.expectations, shm: resp})
			a.propPtrsBuf = append(a.propPtrsBuf, &a.propsBuf[len(a.propsBuf)-1])
			continue
		}
		failed = true
		if asked == nil {
			asked = make(map[string]bool, n)
			for _, nm := range admitted {
				asked[nm] = true
			}
		}
		if fp := a.standInProposal(e, err, asked, f, line); fp != nil {
			a.propPtrsBuf = append(a.propPtrsBuf, fp)
		}
	}
	return a.propPtrsBuf[ptrStart:], line, failed
}

func (a *agent) canBatchJSONL(admitted []string) bool {
	if len(admitted) < 2 || a.tissue.active() {
		return false
	}
	for _, name := range admitted {
		e := a.graph[name]
		if e == nil || e.resident != resident.JSONL {
			return false
		}
	}
	return true
}

func (a *agent) proposalsBatchJSONL(admitted []string, f *frame, line []byte) ([]*proposal, []byte, bool) {
	n := len(admitted)
	reqs := make([]resident.JSONLBatchReq, n)
	for i, name := range admitted {
		e := a.graph[name]
		reqs[i] = resident.JSONLBatchReq{
			Name:   e.name,
			Target: a.target(e),
			Line:   a.inputJSONL(e, line),
		}
	}
	resps := make([]resident.JSONLBatchResp, n)
	a.reflexUs += a.pool.ActBatchJSONL(reqs, resps)
	ptrStart := len(a.propPtrsBuf)
	failed := false
	var asked map[string]bool
	for i, name := range admitted {
		e := a.graph[name]
		var p *proposal
		err := resps[i].Err
		if err == nil {
			p, err = a.buildProposal(e, resps[i].Reply)
		} else {
			err = fmt.Errorf("ask for a proposal: resident reflex: %w", err)
		}
		if err == nil {
			a.recovered(e.name)
			a.propPtrsBuf = append(a.propPtrsBuf, p)
			continue
		}
		failed = true
		if asked == nil {
			asked = make(map[string]bool, n)
			for _, nm := range admitted {
				asked[nm] = true
			}
		}
		if fp := a.standInProposal(e, err, asked, f, line); fp != nil {
			a.propPtrsBuf = append(a.propPtrsBuf, fp)
		}
	}
	return a.propPtrsBuf[ptrStart:], line, failed
}

// proposalsFrame asks each admitted reflex for its proposal. One that fails is
// withdrawn, and its fallback asked in its place.
func (a *agent) proposalsFrame(admitted []string, f *frame, line []byte) ([]*proposal, []byte, bool) {
	if a.canBatchSHM(admitted) {
		return a.proposalsBatchSHM(admitted, f, line)
	}
	if a.canBatchJSONL(admitted) {
		return a.proposalsBatchJSONL(admitted, f, line)
	}
	var props []*proposal
	failed := false
	var asked map[string]bool
	if len(admitted) > 1 {
		asked = make(map[string]bool, len(admitted))
	}
	for _, name := range admitted {
		for e := a.graph[name]; e != nil; {
			if asked != nil && asked[e.name] {
				break
			}
			if asked != nil {
				asked[e.name] = true
			}
			p, err := a.proposeFrame(e, f, line)
			if err == nil {
				a.recovered(e.name)
				props = append(props, p)
				break
			}
			failed = true
			if asked == nil {
				asked = map[string]bool{e.name: true}
			}
			fallback := a.standIn(e.name)
			a.withdraw(e.name, causeFailed, err.Error(), line, 0, "")
			e = fallback
		}
	}
	return props, line, failed
}

// deliver passes on the acts the limits allow, and logs what was sent.
func (a *agent) deliver(e *edge, acts []json.RawMessage) []json.RawMessage {
	kept := acts[:0]
	for _, act := range acts {
		ok, counted := a.allowed(act)
		if !ok {
			a.note("embody.limited", map[string]any{"reflex": e.name, "act": act})
			continue
		}
		kept = append(kept, act)
		if e.resident == resident.OneShot || (counted && a.limits.PerDay > 0) {
			a.note("embody.sent", map[string]any{"reflex": e.name, "act": act, "counted": counted})
		}
	}
	return kept
}

// allowed reports whether the limits let an act through, and whether it
// counted against them.
func (a *agent) allowed(act json.RawMessage) (bool, bool) {
	if a.limits.PerStep == 0 && a.limits.PerDay == 0 || a.exempt(act) {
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

// exempt reports whether an act matches a guard in the limits' free list.
func (a *agent) exempt(act json.RawMessage) bool {
	var fields map[string]any
	return json.Unmarshal(act, &fields) == nil && slices.ContainsFunc(a.free, func(g guard) bool { return g.holds(fields, nil) })
}

// slotRun is how a slot's turn went.
type slotRun struct {
	pick     string
	unsure   bool
	proposed int
	failed   bool
	acts     []json.RawMessage
}

type slotPlan struct {
	slot           string
	props          []*proposal
	wanting        []*proposal
	chosen         *proposal
	failed, unsure bool
}

func (a *agent) planFrame(slot string, f *frame, line []byte) ([]byte, slotPlan) {
	admitted := a.menuForSlotFrame(slot, f)
	if !isWorldSlot(slot) && !a.slotDue(slot, admitted) {
		return line, slotPlan{slot: slot}
	}
	props, line, failed := a.proposalsFrame(admitted, f, line)
	return line, slotPlan{slot: slot, props: props, failed: failed}
}

func (a *agent) rank(p *slotPlan, state map[string]any, line []byte) {
	a.rankFrame(p, &frame{m: state}, line)
}

func (a *agent) rankFrame(p *slotPlan, f *frame, line []byte) {
	wStart := len(a.wantingBuf)
	for _, q := range p.props {
		if q.want > 0 && !a.off(q.e.name) {
			a.wantingBuf = append(a.wantingBuf, q)
			a.score(q.e.name).Wanted++
		}
	}
	p.wanting = a.wantingBuf[wStart:]
	if len(p.wanting) > 0 {
		p.chosen, p.unsure = a.chooseFrame(p.slot, p.wanting, f, line)
	}
}

func (a *agent) runInternal(slot string, state map[string]any, line []byte) []byte {
	f := frame{m: state}
	admitted := a.menuForSlotFrame(slot, &f)
	if a.hasAsync(admitted) {
		if a.asyncSlotDue(slot, admitted) {
			a.launchAsyncSlot(slot, admitted, state, line)
		}
		return a.latch(slot, state, line)
	}
	line, p := a.planFrame(slot, &f, line)
	a.rankFrame(&p, &f, line)
	if p.chosen == nil {
		line = a.latch(slot, state, line)
	} else {
		line = a.publish(slot, p.chosen, state, line)
		a.acceptFrame(&p, &f, line)
	}
	a.tell(&p, line)
	return line
}

func (a *agent) tell(plan *slotPlan, line []byte) {
	pick := ""
	if plan.chosen != nil {
		pick = plan.chosen.e.name
	}
	for _, p := range plan.props {
		rs := a.reflex(p.e.name)
		rs.told = told{a.step, pick, p.e.name == pick}
		if p.wake == "" {
			continue
		}
		if rs.asking = true; rs.asked != p.wake {
			rs.asked = p.wake
			a.callFrom(notice{p.e.name, causeAsked, p.wake, line, ""}, false)
		}
	}
}

// accept records only choices that survived conflict resolution and limits.
func (a *agent) accept(plan *slotPlan, state map[string]any, line []byte) {
	a.acceptFrame(plan, &frame{m: state}, line)
}

func (a *agent) acceptFrame(plan *slotPlan, f *frame, line []byte) {
	chosen, slot := plan.chosen, plan.slot
	pick := chosen.e.name
	subject := f.subject()
	if a.openAttempts > 0 {
		if old := a.control[slotSubject{slot, subject}]; old != "" && old != pick {
			a.voidAttempt(old, subject)
		}
		if b := a.owed[attemptKey(pick, subject)]; b != nil {
			b.lastControl = a.step
			chosen.covered = true
		}
	}
	for _, p := range plan.wanting {
		if p != chosen {
			a.voidFor(p.e.name, subject)
		}
	}
	a.score(pick).Chosen++
	a.control[slotSubject{slot, subject}] = pick
	if !a.isFallbackTarget(pick) {
		a.slot(slot).fallback = false
	}
	acts := chosen.materializeActs()
	shmExp := chosen.takeSHMExpect()
	for _, x := range chosen.expects {
		a.oweFrame(pick, x, f, line, acts)
	}
	if shmExp != nil {
		a.oweFrame(pick, shmExp, f, line, acts)
	}
	if chosen.covered || len(chosen.expects) > 0 || shmExp != nil {
		a.reflex(pick).unbet = 0
	} else {
		a.score(pick).Unbet++
		if len(acts) > 0 {
			a.noteUnbet(pick, line)
		}
	}
}

func (a *agent) noteUnbet(name string, line []byte) {
	if !a.limits.RequireBets || a.isFallbackTarget(name) || a.limits.Stall <= 0 {
		return
	}
	r := a.reflex(name)
	if r.unbet++; r.unbet == a.limits.Stall {
		a.callFrom(notice{
			source: name,
			cause:  causeAsked,
			why:    fmt.Sprintf("the reflex %s acted %d times in a row without a bet, and require_bets is on: give its proposal an expect, a hold or a predict, so the world can settle it. For sustained control use a fresh expect.id per attempt (embody help skills)", name, a.limits.Stall),
			state:  line,
		}, true)
	}
}

// latch shows the slots below what a slot last published.
func (a *agent) latch(slot string, state map[string]any, line []byte) []byte {
	frame := a.slot(slot).frame
	if frame == nil {
		return line
	}
	state[slot] = frame
	return withField(line, slot, frame)
}

// publish makes the chosen proposal's first act the slot's frame.
func (a *agent) publish(slot string, chosen *proposal, state map[string]any, line []byte) []byte {
	s := a.slot(slot)
	s.step, s.at = a.step, time.Now()
	acts := chosen.materializeActs()
	if a.tickSlots != nil {
		a.tickSlots[slot] = chosen.e.name
	}
	if a.fieldSources != nil {
		a.fieldSources[slot] = "slot:" + slot
	}
	var frame map[string]any
	if len(acts) == 0 || json.Unmarshal(acts[0], &frame) != nil || frame == nil {
		return line
	}
	s.frame = unflattenFrame(frame)
	return a.latch(slot, state, line)
}

// choose picks the proposal worth most, want times trust, keeping the last
// pick while it is within the hold margin, and reports whether the body was
// unsure: the decider had no answer, or the two best were within the margin.
func (a *agent) choose(slot string, props []*proposal, state map[string]any, line []byte) (*proposal, bool) {
	return a.chooseFrame(slot, props, &frame{m: state}, line)
}

func (a *agent) chooseFrame(slot string, props []*proposal, f *frame, line []byte) (*proposal, bool) {
	subject := f.subject()
	for _, p := range props {
		a.prepareAttempt(p, subject)
		p.trust = a.trustOf(p)
	}
	held := a.control[slotSubject{slot, subject}]
	answer, asked := "", a.decide.asks(len(props))
	if asked {
		answer = a.consult(props, line)
	}
	first, second := topTwo(props)
	pick := first
	if held != "" {
		for _, p := range props {
			if p.e.name == held && pick.worth() <= p.worth()+a.limits.HoldMargin {
				pick = p
			}
		}
	}
	tied := second != nil && second.worth() > 0 && first.worth()-second.worth() <= a.limits.HoldMargin
	switch {
	case !asked && len(props) < 2:
		return pick, false
	case answer == "" && !tied:
		a.sure()
		return pick, false
	}
	a.doubted(answer, []*proposal{first, second}, line)
	return pick, true
}

func proposalBetter(x, y *proposal) bool {
	wx, wy := x.worth(), y.worth()
	if wx != wy {
		return wx > wy
	}
	return x.e.name < y.e.name
}

func topTwo(props []*proposal) (*proposal, *proposal) {
	first := props[0]
	var second *proposal
	for _, p := range props[1:] {
		if proposalBetter(p, first) {
			second, first = first, p
		} else if second == nil || proposalBetter(p, second) {
			second = p
		}
	}
	return first, second
}

// unflattenFrame turns {"a.b": 1} into {"a": {"b": 1}}.
func unflattenFrame(m map[string]any) map[string]any {
	out := make(map[string]any, len(m))
	for k, v := range m {
		parts := strings.Split(k, ".")
		cur := out
		for _, p := range parts[:len(parts)-1] {
			next, ok := cur[p].(map[string]any)
			if !ok {
				next = map[string]any{}
				cur[p] = next
			}
			cur = next
		}
		cur[parts[len(parts)-1]] = v
	}
	return out
}

// slotDue reports whether a slot above the world should run again: it has
// published nothing yet, or one of its reflexes is due by its # every:.
func (a *agent) slotDue(slot string, admitted []string) bool {
	s, now := a.slot(slot), time.Now()
	return s.frame == nil || s.step == 0 || slices.ContainsFunc(admitted, func(name string) bool {
		every := a.graph[name].every
		return every == span{} || every.steps > 0 && a.step-s.step >= every.steps || every.dur > 0 && now.Sub(s.at) >= every.dur
	})
}
