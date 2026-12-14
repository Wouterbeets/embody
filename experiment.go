package main

import (
	"cmp"
	"encoding/json"
	"fmt"
	"slices"
	"strings"
)

// An experiment observes the installed controller. It never grants control,
// changes limits, or automatically reinstalls a revision.
type experiment struct {
	name, skill          string
	start, until, target int
	score                skillScore
	condition            string
	guards               []guard
	snap                 map[string]float64
}

func skillsVerb(args []string) error {
	req := ctlRequest{Op: opSkills}
	for i := 0; i < len(args); i++ {
		switch args[i] {
		case "--json":
			req.JSON = true
		case "--reflex":
			v, err := nextVal(args, &i, "--reflex")
			if err != nil {
				return err
			}
			req.Reflex = v
		case "--help", "-h":
			return helpCmd([]string{"skills"})
		default:
			return fmt.Errorf("skills: use [--reflex NAME] [--json]")
		}
	}
	return ctlCall(req)
}

func sleepVerb(args []string) error {
	if len(args) > 0 && (args[0] == "--help" || args[0] == "-h") {
		return helpCmd([]string{"sleep"})
	}
	if len(args) == 0 || !strings.HasPrefix(args[0], "--") {
		return ctlCall(ctlRequest{Op: opSleep, Note: strings.Join(args, " ")})
	}
	return waitVerb(ctlRequest{Op: opSleep}, args)
}

func experimentVerb(args []string) error {
	if args[0] == "--help" || args[0] == "-h" {
		return helpCmd([]string{"skills"})
	}
	return waitVerb(ctlRequest{Op: opExperiment, Reflex: args[0]}, args[1:])
}

func waitVerb(req ctlRequest, args []string) error {
	for i := 0; i < len(args); i++ {
		var err error
		switch flag := args[i]; flag {
		case "--reflex":
			if req.Reflex != "" {
				return fmt.Errorf("reflex already specified")
			}
			req.Reflex, err = nextVal(args, &i, flag)
		case "--until":
			req.Until, err = nextVal(args, &i, flag)
			if strings.TrimSpace(req.Until) == "" {
				return fmt.Errorf("--until needs guards")
			}
		case "--skill":
			req.Skill, err = nextVal(args, &i, flag)
		case "--attempts":
			req.Attempts, err = nextInt(args, &i, flag)
		case "--for":
			req.For, err = nextInt(args, &i, flag)
		default:
			return fmt.Errorf("%s: unexpected %q; see embody help skills", req.Op, flag)
		}
		if err != nil {
			return err
		}
	}
	if req.For == 0 {
		return fmt.Errorf("%s: --for STEPS is required even with --attempts", req.Op)
	}
	return ctlCall(req)
}

func (e *experiment) progress(step int) string {
	if e.name == "" {
		return fmt.Sprintf("sleep: %d steps left; until %s", max(0, e.until-step), cmp.Or(e.condition, "deadline"))
	}
	return fmt.Sprintf("%s; %d steps left, target=%d", e.score.summary(), max(0, e.until-step), e.target)
}

// Only coalesce voluntary reports by the measured controller and periodic
// reminders. Never hide a failure, surprise, operator or world notification.
func (e *experiment) routine(n notice) bool {
	return e.name != "" && n.source == e.name && n.cause == causeAsked || n.source == "_timer" && n.cause == causeClock
}

func (a *agent) startExperiment(req ctlRequest) ctlResponse {
	if a.experiment != nil || a.mind == nil || !a.enforcing() {
		return ctlResponse{Message: "experiment needs an awake mind, enforced bets and no other experiment"}
	}
	if req.For <= 0 || req.For > 10_000_000 || req.Attempts < 0 || req.Skill != "" && !validLabel(req.Skill) {
		return ctlResponse{Message: "use --for 1..10000000 steps, optional --attempts N and --skill LABEL"}
	}
	e := &experiment{name: req.Reflex, skill: req.Skill, start: a.step, until: a.step + req.For, target: req.Attempts, condition: req.Until}
	switch {
	case e.name != "":
		edge := a.graph[e.name]
		if edge == nil || !edge.onMenu() {
			return ctlResponse{Message: "no such live reflex: " + e.name + "; run embody apply first"}
		}
		if e.condition != "" {
			return ctlResponse{Message: "choose --until or --reflex"}
		}
		e.score = skillScore{Reflex: e.name, Skill: cmp.Or(e.skill, "*"), Rev: edge.rev}
	case req.Op != opSleep || e.target != 0 || e.skill != "":
		return ctlResponse{Message: "attempts and skills need a live reflex"}
	case e.condition != "":
		guards, err := parseUntil(e.condition)
		if err != nil {
			return ctlResponse{Message: err.Error()}
		}
		e.guards = guards
		var state map[string]any
		if json.Unmarshal(a.lastPostState, &state) == nil {
			e.snap = (&expectation{rules: guards}).snapshot(state)
		}
	}
	for _, n := range a.later {
		if !e.routine(n) {
			return ctlResponse{Message: "pending wake: " + n.why + "; handle it before experimenting"}
		}
	}
	s := a.mind
	s.mu.Lock()
	already := s.slept
	s.mu.Unlock()
	if already {
		return ctlResponse{Message: "mind is already sleeping"}
	}
	resp := a.sleep(e.progress(a.step), "embody "+string(req.Op)+" (same arguments)")
	s.mu.Lock()
	slept := s.slept
	s.mu.Unlock()
	if !slept {
		return resp
	}
	a.later = slices.DeleteFunc(a.later, e.routine)
	a.experiment = e
	return ctlResponse{OK: true, Message: "sleeping; " + e.progress(a.step)}
}

func (a *agent) closeExperiment(reason string) string {
	e := a.experiment
	a.experiment = nil
	if e.name == "" {
		return fmt.Sprintf("sleep %s after %d steps; until %s", reason, a.step-e.start, cmp.Or(e.condition, "deadline"))
	}
	msg := fmt.Sprintf("experiment %s after %d steps: %s; inspect with embody skills", reason, a.step-e.start, e.score.summary())
	a.keepScores()
	a.note("embody.experiment", map[string]any{"reason": reason, "start": e.start, "step": a.step, "result": e.score})
	return msg
}

func (a *agent) checkExperiment(f *frame, line []byte) {
	e := a.experiment
	if e == nil {
		return
	}
	reason := "deadline"
	switch {
	case len(e.guards) > 0 && holdsAllFrame(e.guards, f, e.snap):
		reason = "condition met"
	case e.target > 0 && e.score.Kept+e.score.Missed+e.score.Neutral >= e.target:
		reason = "complete"
	case a.step < e.until:
		return
	}
	a.callFrom(notice{"_experiment", causeAsked, a.closeExperiment(reason), line, ""}, true)
}
