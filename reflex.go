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
}

func (p *proposal) worth() float64 { return p.want * p.trust }

func (a *agent) target(e *edge) resident.Target {
	return resident.Target{Path: a.path(e.name), Rev: e.rev, Protocol: e.resident}
}

// once runs a command for one line of input and returns what it printed.
func (a *agent) once(name string, state []byte) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), time.Minute)
	defer cancel()
	c := exec.CommandContext(ctx, a.path(name))
	c.WaitDelay = time.Second
	c.Dir = a.playground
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

// act asks a reflex what it would do in this state.
func (a *agent) act(e *edge, state map[string]any, line []byte) (resident.Reply, error) {
	if e.resident != resident.OneShot {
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

// withField adds a field to a JSON object without parsing it.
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

// propose turns a reflex's reply into a proposal: how much it wants the
// state, by its reply or its header, and the bets it stakes on its acts.
func (a *agent) propose(e *edge, state map[string]any, line []byte) (*proposal, error) {
	modState, modLine := a.tissue.modulateInput(e.name, state, line, e.resident == resident.SHM)
	r, err := a.act(e, modState, a.input(e, modState, modLine))
	if err != nil {
		return nil, fmt.Errorf("ask for a proposal: %w", err)
	}
	p := &proposal{e: e, acts: r.Acts, wake: r.Wake, expects: slices.Clip(e.expectations)}
	switch {
	case r.HasWant && !(r.Want >= 0 && r.Want <= 1):
		return nil, fmt.Errorf("reflex: %s: want %g is not from 0 to 1", e.name, r.Want)
	case r.HasWant:
		p.want = r.Want
	case len(e.when) > 0 || len(r.Acts) > 0:
		p.want = e.want
	}
	p.want = a.tissue.modulateWant(e.name, p.want)
	if r.Expect != nil {
		if p.expects, err = parseExpect(r.Expect); err != nil {
			return nil, fmt.Errorf("reflex: %s: %w", e.name, err)
		}
	}
	p.expects = append(p.expects, predictExpectation(r.Predict)...)
	return p, nil
}

// input is the state as one reflex gets it: with an "embody" field that says
// how the last choice went for it, which slots run on a fallback, and how
// close the body is to waking the mind.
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
	if rs.lastBet != nil {
		em["last_bet"] = rs.lastBet
	}
	switch {
	case e.resident == resident.SHM:
		state["embody"] = em
	case t.step > 0 || rs.lastBet != nil || len(fallbacks) > 0 || a.mindSignal > 0:
		return withField(line, "embody", em)
	}
	return line
}

// proposals asks each admitted reflex for its proposal. One that fails is
// withdrawn, and its fallback asked in its place.
func (a *agent) proposals(admitted []string, state map[string]any, line []byte) ([]*proposal, []byte, bool) {
	if own, had := state["embody"]; had {
		defer func() { state["embody"] = own }()
	} else {
		defer delete(state, "embody")
	}
	var props []*proposal
	failed, asked := false, map[string]bool{}
	for _, name := range admitted {
		for e := a.graph[name]; e != nil && !asked[e.name]; {
			asked[e.name] = true
			if e.tree != nil {
				tprops, nextLine, tfailed := a.evalTreeRoot(e, state, line)
				props, line, failed = append(props, tprops...), nextLine, failed || tfailed
				break
			}
			p, err := a.propose(e, state, line)
			if err == nil {
				if r := a.reflex(e.name); r.held == causeFailed {
					r.held = ""
				}
				props = append(props, p)
				break
			}
			failed = true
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

func (a *agent) plan(slot string, state map[string]any, line []byte) ([]byte, slotPlan) {
	admitted := a.menuForSlot(slot, state)
	if !isWorldSlot(slot) && !a.slotDue(slot, admitted) {
		return line, slotPlan{slot: slot}
	}
	props, line, failed := a.proposals(admitted, state, line)
	return line, slotPlan{slot: slot, props: props, failed: failed}
}

func (a *agent) rank(p *slotPlan, state map[string]any, line []byte) {
	for _, q := range p.props {
		if q.want > 0 && !a.off(q.e.name) {
			p.wanting = append(p.wanting, q)
			a.score(q.e.name).Wanted++
		}
	}
	if len(p.wanting) > 0 {
		p.chosen, p.unsure = a.choose(p.slot, p.wanting, state, line)
	}
}

func (a *agent) runInternal(slot string, state map[string]any, line []byte) []byte {
	admitted := a.menuForSlot(slot, state)
	if a.hasAsync(admitted) {
		if a.asyncSlotDue(slot, admitted) {
			a.launchAsyncSlot(slot, admitted, state, line)
		}
		return a.latch(slot, state, line)
	}
	line, p := a.plan(slot, state, line)
	a.rank(&p, state, line)
	if p.chosen == nil {
		line = a.latch(slot, state, line)
	} else {
		line = a.publish(slot, p.chosen, state, line)
		a.accept(&p, state, line)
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
	chosen, slot := plan.chosen, plan.slot
	pick := chosen.e.name
	for _, p := range plan.wanting {
		if p != chosen {
			a.voidFor(p.e.name, subjectOf(state))
		}
	}
	a.score(pick).Chosen++
	a.control[slotSubject{slot, subjectOf(state)}] = pick
	if !fallsBackTo(a.graph, pick) {
		a.slot(slot).fallback = false
	}
	for _, x := range chosen.expects {
		a.owe(pick, x, state, line, chosen.acts)
	}
	if len(chosen.expects) > 0 {
		a.reflex(pick).unbet = 0
	} else {
		a.score(pick).Unbet++
		if len(chosen.acts) > 0 {
			a.noteUnbet(pick, line)
		}
	}
}

func (a *agent) noteUnbet(name string, line []byte) {
	if !a.limits.RequireBets || fallsBackTo(a.graph, name) || a.limits.Stall <= 0 {
		return
	}
	r := a.reflex(name)
	if r.unbet++; r.unbet == a.limits.Stall {
		a.callFrom(notice{
			source: name,
			cause:  causeAsked,
			why:    fmt.Sprintf("the reflex %s acted %d times in a row without a bet, and require_bets is on: give its proposal an expect, a hold or a predict, so the world can settle it", name, a.limits.Stall),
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
	if a.tickSlots != nil {
		a.tickSlots[slot] = chosen.e.name
	}
	if a.fieldSources != nil {
		a.fieldSources[slot] = "slot:" + slot
	}
	var frame map[string]any
	if len(chosen.acts) == 0 || json.Unmarshal(chosen.acts[0], &frame) != nil || frame == nil {
		return line
	}
	s.frame = unflattenFrame(frame)
	return a.latch(slot, state, line)
}

// choose picks the proposal worth most, want times trust, keeping the last
// pick while it is within the hold margin, and reports whether the body was
// unsure: the decider had no answer, or the two best were within the margin.
func (a *agent) choose(slot string, props []*proposal, state map[string]any, line []byte) (*proposal, bool) {
	for _, p := range props {
		p.trust = a.trustOf(p)
	}
	answer, asked := "", a.decide.asks(len(props))
	if asked {
		answer = a.consult(props, line)
	}
	ranked := slices.Clone(props)
	slices.SortFunc(ranked, func(x, y *proposal) int {
		return cmp.Or(cmp.Compare(y.worth(), x.worth()), strings.Compare(x.e.name, y.e.name))
	})
	pick := ranked[0]
	for _, p := range props {
		if p.e.name == a.control[slotSubject{slot, subjectOf(state)}] && pick.worth() <= p.worth()+a.limits.HoldMargin {
			pick = p
		}
	}
	tied := len(ranked) > 1 && ranked[1].worth() > 0 && ranked[0].worth()-ranked[1].worth() <= a.limits.HoldMargin
	switch {
	case !asked && len(props) < 2:
		return pick, false
	case answer == "" && !tied:
		a.sure()
		return pick, false
	}
	a.doubted(answer, ranked, line)
	return pick, true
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
