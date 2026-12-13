package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"slices"
	"time"

	"github.com/wouterbeets/embody/resident"
)

type asyncJob struct {
	name     string
	rev      string
	target   resident.Target
	line     []byte
	resident resident.Protocol
}

type asyncOutcome struct {
	name  string
	rev   string
	reply resident.Reply
	err   error
}

func (a *agent) hasAsync(admitted []string) bool {
	return slices.ContainsFunc(admitted, func(name string) bool {
		e := a.graph[name]
		return e != nil && e.async
	})
}

// hasOpenBet reports whether any admitted reflex currently holds an unsettled bet.
func (a *agent) hasOpenBet(admitted []string) bool {
	for _, name := range admitted {
		if a.reflex(name).forecasts > 0 {
			return true
		}
		for k := range a.owed {
			if k.reflex == name {
				return true
			}
		}
	}
	return false
}

// asyncSlotDue lets an async slot choose its own next wake via its macro bet:
// while its bet is open it stays latched; the moment the bet settles (kept or
// missed) it wakes immediately. Without an open bet, # every: acts as fallback.
func (a *agent) asyncSlotDue(slot string, admitted []string) bool {
	s := a.slot(slot)
	if s.inflight {
		return false
	}
	if a.hasOpenBet(admitted) {
		return false
	}
	if s.betArmed {
		s.betArmed = false
		return true
	}
	return a.slotDue(slot, admitted)
}

// launchAsyncSlot runs a slow non-world slot in the background without blocking
// the live control loop, latching the previous frame until the reply arrives.
func (a *agent) launchAsyncSlot(slot string, admitted []string, state map[string]any, line []byte) {
	if own, had := state["embody"]; had {
		defer func() { state["embody"] = own }()
	} else {
		defer delete(state, "embody")
	}
	a.slot(slot).inflight = true
	snapLine := bytes.Clone(line)
	jobs := make([]asyncJob, 0, len(admitted))
	for _, name := range admitted {
		e := a.graph[name]
		if e == nil || e.tree != nil {
			continue
		}
		inLine := bytes.Clone(a.input(e, state, snapLine))
		jobs = append(jobs, asyncJob{
			name:     e.name,
			rev:      e.rev,
			target:   a.target(e),
			line:     inLine,
			resident: e.resident,
		})
	}
	go func() {
		outcomes := make([]asyncOutcome, 0, len(jobs))
		for _, job := range jobs {
			rep, err := a.runAsyncJob(job)
			outcomes = append(outcomes, asyncOutcome{name: job.name, rev: job.rev, reply: rep, err: err})
		}
		select {
		case a.inbox <- func() { a.finishAsyncSlot(slot, outcomes, snapLine) }:
		case <-a.done:
		}
	}()
}

func (a *agent) runAsyncJob(job asyncJob) (resident.Reply, error) {
	if job.resident != resident.OneShot {
		var st map[string]any
		if job.resident == resident.SHM {
			_ = json.Unmarshal(job.line, &st)
		}
		r, _, err := a.pool.Act(job.name, job.target, st, job.line)
		if err != nil {
			return r, fmt.Errorf("resident reflex: %w", err)
		}
		return r, nil
	}
	out, err := a.once(job.name, job.line)
	if err != nil {
		return resident.Reply{}, fmt.Errorf("reflex: %w", err)
	}
	r, err := parseOut(job.name, out)
	if err != nil {
		return r, fmt.Errorf("reflex: %s: %w", job.name, err)
	}
	return r, nil
}

func (a *agent) finishAsyncSlot(slot string, outcomes []asyncOutcome, snapLine []byte) {
	s := a.slot(slot)
	s.inflight = false
	s.step, s.at = a.step, time.Now()
	var snapState map[string]any
	if json.Unmarshal(snapLine, &snapState) != nil {
		snapState = map[string]any{}
	}
	p := slotPlan{slot: slot}
	for _, o := range outcomes {
		e := a.graph[o.name]
		if e == nil || e.rev != o.rev {
			continue
		}
		if o.err != nil {
			p.failed = true
			a.withdraw(e.name, causeFailed, o.err.Error(), snapLine, 0, "")
			continue
		}
		prop, err := a.replyProposal(e, o.reply)
		if err != nil {
			p.failed = true
			a.withdraw(e.name, causeFailed, err.Error(), snapLine, 0, "")
			continue
		}
		if r := a.reflex(e.name); r.held == causeFailed {
			r.held = ""
		}
		p.props = append(p.props, prop)
	}
	a.rank(&p, snapState, snapLine)
	if p.chosen != nil {
		a.publish(slot, p.chosen, snapState, snapLine)
		a.accept(&p, snapState, snapLine)
		s.betArmed = a.hasOpenBet([]string{p.chosen.e.name})
	}
	a.tell(&p, snapLine)
	a.flush()
}

func (a *agent) replyProposal(e *edge, r resident.Reply) (*proposal, error) {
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
	p.expects = append(p.expects, predictExpectation(r.Predict)...)
	return p, nil
}
