package main

import (
	"cmp"
	"fmt"
	"slices"
)

// An experiment observes the installed controller. It never grants control,
// changes limits, or automatically reinstalls a revision.
type experiment struct {
	name, skill          string
	start, until, target int
	score                skillScore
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

func experimentVerb(args []string) error {
	if args[0] == "--help" || args[0] == "-h" {
		return helpCmd([]string{"skills"})
	}
	req := ctlRequest{Op: opExperiment, Reflex: args[0]}
	for i := 1; i < len(args); i++ {
		var err error
		switch flag := args[i]; flag {
		case "--skill":
			req.Skill, err = nextVal(args, &i, flag)
		case "--attempts":
			req.Attempts, err = nextInt(args, &i, flag)
		case "--for":
			req.For, err = nextInt(args, &i, flag)
		default:
			return fmt.Errorf("experiment: unexpected %q; see embody help skills", flag)
		}
		if err != nil {
			return err
		}
	}
	if req.For == 0 {
		return fmt.Errorf("experiment: --for STEPS is required even with --attempts")
	}
	return ctlCall(req)
}

func (e *experiment) progress(step int) string {
	return fmt.Sprintf("%s; %d steps left, target=%d", e.score.summary(), max(0, e.until-step), e.target)
}

// Only coalesce voluntary reports by the measured controller and periodic
// reminders. Never hide a failure, surprise, operator or world notification.
func (e *experiment) routine(n notice) bool {
	return n.source == e.name && n.cause == causeAsked || n.source == "_timer" && n.cause == causeClock
}

func (a *agent) startExperiment(req ctlRequest) ctlResponse {
	if a.experiment != nil || a.mind == nil || !a.enforcing() {
		return ctlResponse{Message: "experiment needs an awake mind, enforced bets and no other experiment"}
	}
	if req.For <= 0 || req.For > 10_000_000 || req.Attempts < 0 || req.Skill != "" && !validLabel(req.Skill) {
		return ctlResponse{Message: "use --for 1..10000000 steps, optional --attempts N and --skill LABEL"}
	}
	edge := a.graph[req.Reflex]
	if edge == nil || !edge.onMenu() {
		return ctlResponse{Message: "no such live reflex: " + req.Reflex + "; run embody apply first"}
	}
	e := &experiment{name: req.Reflex, skill: req.Skill, start: a.step, until: a.step + req.For, target: req.Attempts, score: skillScore{Reflex: req.Reflex, Skill: cmp.Or(req.Skill, "*"), Rev: edge.rev}}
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
	resp := a.sleep("experiment: "+e.progress(a.step), "embody experiment (same arguments)")
	s.mu.Lock()
	slept := s.slept
	s.mu.Unlock()
	if !slept {
		return resp
	}
	a.later = slices.DeleteFunc(a.later, e.routine)
	a.experiment = e
	return ctlResponse{OK: true, Message: "sleeping; experiment: " + e.progress(a.step)}
}

func (a *agent) closeExperiment(reason string) string {
	e := a.experiment
	a.experiment = nil
	msg := fmt.Sprintf("experiment %s after %d steps: %s; inspect with embody skills", reason, a.step-e.start, e.score.summary())
	a.keepScores()
	a.note("embody.experiment", map[string]any{"reason": reason, "start": e.start, "step": a.step, "result": e.score})
	return msg
}

func (a *agent) checkExperiment(line []byte) {
	e := a.experiment
	if e == nil {
		return
	}
	reason := "deadline"
	if e.target > 0 && e.score.Kept+e.score.Missed+e.score.Neutral >= e.target {
		reason = "complete"
	} else if a.step < e.until {
		return
	}
	a.callFrom(notice{"_experiment", causeAsked, a.closeExperiment(reason), line, ""}, true)
}
