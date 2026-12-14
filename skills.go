package main

import (
	"bytes"
	"cmp"
	"encoding/json"
	"fmt"
	"slices"
	"strings"
)

func validLabel(s string) bool {
	if len(s) == 0 || len(s) > 96 {
		return false
	}
	for _, c := range s {
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || strings.ContainsRune("._:-", c)) {
			return false
		}
	}
	return true
}

// The empty claim is reserved for one continuous activity per reflex/subject.
// The ID identifies an invocation; the skill is stable across invocations.
func attemptKey(name, subject string) owedKey { return owedKey{name, subject, false, ""} }

func (a *agent) prepareAttempt(p *proposal, subject string) {
	name := p.e.name
	p.covered = a.openAttempts > 0 && a.owed[attemptKey(name, subject)] != nil
	if len(p.expects) == 0 || p.expects[0].ID == "" {
		return
	}
	if p.covered || a.reflex(name).finished[subject].ID == p.expects[0].ID {
		// Do not reward a repeated, already settled ID as a new promise.
		p.expects = nil
	}
}

func (a *agent) voidAttempt(name, subject string) {
	key := attemptKey(name, subject)
	if b := a.owed[key]; b != nil && b.x.ID != "" {
		delete(a.owed, key)
		r := a.reflex(name)
		r.lastBetVal = betOutcome{Void: true, Step: a.step, Expected: b.x.String()}
		r.lastBet = &r.lastBetVal
		a.finishAttempt(b, r.lastBet)
		a.score(name).Void++
	}
}

func (a *agent) cancelAttempts(name string) {
	for k, b := range a.owed {
		if k.reflex == name && b.x.ID != "" {
			a.voidAttempt(name, k.subject)
		}
	}
}

// A world controller must keep winning to own the outcome. Internal slots
// may legitimately latch their previous action between updates.
func (a *agent) checkOwnership(f *frame) {
	if a.openAttempts == 0 {
		return
	}
	subject := f.subject()
	for k, b := range a.owed {
		if b.x.ID != "" && k.subject == subject && isWorldSlot(a.slotOf(k.reflex)) && b.lastControl != a.step {
			a.voidAttempt(k.reflex, subject)
		}
	}
}

type skillKey struct{ name, skill string }

type skillScore struct {
	Reflex  string `json:"reflex"`
	Skill   string `json:"skill"`
	Rev     string `json:"rev"`
	Kept    int    `json:"kept"`
	Missed  int    `json:"missed"`
	Neutral int    `json:"neutral"`
	Void    int    `json:"void"`
	Last    string `json:"last"`
	Steps   int    `json:"steps"`
	dirty   bool
}

func (s *skillScore) add(result string, steps int) {
	s.Last, s.Steps, s.dirty = result, steps, true
	switch result {
	case "void":
		s.Void++
	case "neutral":
		s.Neutral++
	case "kept":
		s.Kept++
	case "missed":
		s.Missed++
	}
}

func (s skillScore) summary() string {
	return fmt.Sprintf("%s %s@%s kept=%d missed=%d neutral=%d void=%d last=%s (%d steps)", s.Reflex, s.Skill, s.Rev, s.Kept, s.Missed, s.Neutral, s.Void, s.Last, s.Steps)
}

// Do not let a settlement for subject A advance subject B's planner.
func (r *reflexState) feedback(state map[string]any, line []byte) *betOutcome {
	if r.lastBet == nil || r.lastBet.ID == "" {
		return r.lastBet
	}
	subject := subjectOf(state)
	if state == nil && bytes.Contains(line, []byte(`"subject"`)) {
		var frame struct {
			Subject string `json:"subject"`
		}
		if err := json.Unmarshal(line, &frame); err != nil {
			return nil
		}
		subject = frame.Subject
	}
	if r.lastBet.Subject == subject {
		return r.lastBet
	}
	if last, ok := r.finished[subject]; ok {
		return &last
	}
	return nil
}

func (a *agent) finishAttempt(b *bet, out *betOutcome) {
	a.openAttempts--
	r := a.reflex(b.reflex)
	if r.trialAttempt == b {
		r.trialAttempt = nil
	}
	if r.finished == nil {
		r.finished = make(map[string]betOutcome)
	}
	out.ID, out.Skill, out.Subject, out.Made = b.x.ID, cmp.Or(b.x.Skill, b.reflex), b.subject, b.made
	r.finished[b.subject] = *out
	result := "missed"
	switch {
	case out.Void:
		result = "void"
	case out.Kept && b.held:
		result = "neutral"
	case out.Kept:
		result = "kept"
	}
	rev := ""
	if e := a.graph[b.reflex]; e != nil {
		rev = e.rev
	}
	s := a.skillRow(skillScore{Reflex: b.reflex, Skill: out.Skill, Rev: rev})
	s.add(result, a.step-b.made)
	if e := a.experiment; e != nil && b.made > e.start && e.name == b.reflex && (e.skill == "" || e.skill == out.Skill) {
		e.score.add(result, a.step-b.made)
	}
}

// Keep the last eight revisions of each skill in memory. Checkpoints are
// cumulative, not per-tick events; restarts replace rather than sum them.
func (a *agent) skillRow(row skillScore) *skillScore {
	if a.skills == nil {
		a.skills = make(map[skillKey][]*skillScore)
	}
	key := skillKey{row.Reflex, row.Skill}
	rows := a.skills[key]
	if len(rows) > 0 && rows[len(rows)-1].Rev == row.Rev {
		return rows[len(rows)-1]
	}
	if len(rows) == 8 {
		rows = rows[1:]
	}
	a.skills[key] = append(rows, &row)
	return &row
}

func (a *agent) readSkills() error {
	return eachLocalEvent(a.home, `"embody.skill"`, func(e logEvent) {
		if s := e.Payload.SkillScore; e.Name == "embody.skill" && s != nil {
			*a.skillRow(*s) = *s
		}
	})
}

func (a *agent) keepSkills() {
	for _, rows := range a.skills {
		for _, row := range rows {
			if row.dirty {
				a.note("embody.skill", map[string]any{"skill_score": row})
				row.dirty = false
			}
		}
	}
}

func (a *agent) inspectSkills(name string, asJSON bool) ctlResponse {
	list := []skillScore{}
	for key, rows := range a.skills {
		if name == "" || key.name == name {
			for _, row := range rows {
				list = append(list, *row)
			}
		}
	}
	slices.SortStableFunc(list, func(x, y skillScore) int {
		return cmp.Or(strings.Compare(x.Reflex, y.Reflex), strings.Compare(x.Skill, y.Skill))
	})
	if asJSON {
		raw, _ := json.MarshalIndent(list, "", "  ")
		return ctlResponse{OK: true, Message: string(raw)}
	}
	var lines []string
	for i, row := range list {
		line := row.summary()
		if i > 0 {
			prev := list[i-1]
			n, m := row.Kept+row.Missed, prev.Kept+prev.Missed
			if row.Reflex == prev.Reflex && row.Skill == prev.Skill && n > 0 && m > 0 {
				delta := float64(row.Kept)/float64(n) - float64(prev.Kept)/float64(m)
				line += fmt.Sprintf(" kept rate vs previous: %+.1f pp", 100*delta)
			}
		}
		lines = append(lines, line)
	}
	return ctlResponse{OK: true, Message: cmp.Or(strings.Join(lines, "\n"), "no settled attempts; see embody help skills")}
}
