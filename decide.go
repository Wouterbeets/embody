package main

import (
	"bytes"
	"cmp"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"

	"github.com/wouterbeets/embody/resident"
)

const settledCap = 1024

// decider is the agent's own program for choosing among proposals, if it has one.
type decider struct {
	path     string
	resident bool
	settled  []settled
}

// settled tells a resident decider how a bet it saw being made came out.
type settled struct {
	Kept    bool            `json:"kept"`
	Reflex  string          `json:"reflex"`
	State   json.RawMessage `json:"state,omitempty"`
	Step    int             `json:"step"`
	Subject string          `json:"subject,omitempty"`
}

// doubt is how often the body could not choose, and how much that surprises it.
type doubt struct {
	record score
	bits   float64
	run    int
}

func openDecider(dir string) *decider {
	path := filepath.Join(dir, "decide")
	if !exists(path) {
		return nil
	}
	return &decider{path: path, resident: headerSays(path, "# resident: jsonl"), settled: []settled{}}
}

func (d *decider) asks(proposals int) bool {
	return d != nil && proposals > 0 && (proposals > 1 || d.resident)
}

// keep copies the state a bet is made on, when there is a decider to tell how it came out.
func (d *decider) keep(line []byte) []byte {
	if d == nil || !d.resident {
		return nil
	}
	return bytes.Clone(line)
}

func (d *decider) settle(b *bet, kept bool, step int) {
	if d == nil || !d.resident {
		return
	}
	s := settled{Kept: kept, Reflex: b.reflex, Step: step, Subject: b.subject}
	if json.Valid(b.state) {
		s.State = b.state
	}
	if d.settled = append(d.settled, s); len(d.settled) > settledCap {
		d.settled = d.settled[len(d.settled)-settledCap:]
	}
}

func (a *agent) sure() {
	a.doubt.record.Kept++
	a.doubt.bits, a.doubt.run = 0, 0
}

// doubted counts a choice the body was unsure of: the decider gave an answer
// that could not be used, or the two best proposals tied. Enough doubt in a
// row wakes the mind.
func (a *agent) doubted(answer string, ranked []*proposal, line []byte) {
	d := &a.doubt
	bits := -math.Log2(1 - d.record.precision())
	if d.run == 0 {
		p := map[string]any{"bits": math.Round(bits*10) / 10, "state": json.RawMessage(line), "step": a.step}
		if answer != "" {
			p["answer"] = answer
		} else {
			p["tie"] = []string{ranked[0].e.name, ranked[1].e.name}
		}
		a.note("embody.unsure", p)
	}
	d.record.Missed++
	d.bits += bits
	d.run++
	if d.bits < a.limits.Surprise {
		return
	}
	n := notice{"_decide", causeUnsure, fmt.Sprintf("the decider did not recognise the state (last answer: %s)", answer), line, ""}
	if answer == "" {
		first, second := ranked[0].e.name, ranked[1].e.name
		n = notice{"_unsure", causeUnsure, fmt.Sprintf("the body could not choose between %s and %s (within hold_margin %.2f)", min(first, second), max(first, second), a.limits.HoldMargin), line, ""}
	}
	a.callFrom(n, true)
	d.bits = 0
}

// offer is a proposal as the decider is shown it.
type offer struct {
	Reflex string         `json:"reflex"`
	Want   float64        `json:"want"`
	Expect []*expectation `json:"expect,omitempty"`
}

// question is what the decider is asked.
type question struct {
	Menu      []string        `json:"menu"`
	Proposals []offer         `json:"proposals"`
	Settled   []settled       `json:"settled"`
	State     json.RawMessage `json:"state"`
}

// verdict is what a decider answers: how far to trust each proposal, or the
// name of the one it picks.
type verdict struct {
	Trust map[string]float64 `json:"trust"`
	Pick  string             `json:"pick"`
}

// weigh sets the trust of the proposals the verdict speaks of, and reports
// whether it spoke of any of them.
func (v verdict) weigh(props []*proposal) bool {
	if v.Pick != "" {
		v.Trust = map[string]float64{v.Pick: 1}
		if !slices.ContainsFunc(props, func(p *proposal) bool { return p.e.name == v.Pick }) {
			return false
		}
	}
	spoke := false
	for _, p := range props {
		if t, ok := v.Trust[p.e.name]; ok || v.Pick != "" {
			p.trust, spoke = min(max(t, 0), 1), true
		}
	}
	return spoke
}

// consult asks the decider and takes its trust in the proposals. It returns
// "" when that worked, and else what the decider said instead of an answer.
func (a *agent) consult(props []*proposal, line []byte) string {
	raw, err := a.ask(props, line)
	if err != nil {
		return err.Error()
	}
	raw = bytes.TrimSpace(raw)
	var v verdict
	switch {
	case len(raw) == 0:
		return "nothing"
	case raw[0] != '{':
		v.Pick = string(raw)
	case json.Unmarshal(raw, &v) != nil:
		return fmt.Sprintf("%s, not {\"trust\": {…}}", resident.Tail(raw, 200))
	}
	if !v.weigh(props) {
		return cmp.Or(v.Pick, resident.Tail(raw, 200))
	}
	return ""
}

// ask puts the proposals to the decider: a resident one over its pipe, with
// the bets settled since it was last asked, or a fresh process.
func (a *agent) ask(props []*proposal, line []byte) ([]byte, error) {
	d := a.decide
	q := question{State: line, Settled: d.settled}
	for _, p := range props {
		expects := p.expects
		if p.shm != nil && p.shm.HasPredict {
			expects = append(slices.Clip(expects), predictExpectation(p.shm.ExtractPredict())...)
		}
		q.Proposals = append(q.Proposals, offer{Reflex: p.e.name, Want: p.want, Expect: expects})
		q.Menu = append(q.Menu, p.e.name)
	}
	req, err := json.Marshal(q)
	if err != nil {
		return nil, fmt.Errorf("decide: write the request: %w", err)
	}
	if d.resident {
		raw, err := a.pool.Ask("_decide", resident.Target{Path: d.path, Protocol: resident.JSONL}, req)
		if err != nil {
			return nil, fmt.Errorf("decide: %w", err)
		}
		d.settled = d.settled[:0]
		return raw, nil
	}
	c := exec.Command(d.path)
	c.Dir = a.dir
	c.Env = append(os.Environ(), "SELF_HOME="+a.home)
	c.Stdin = strings.NewReader(string(req) + "\n")
	out, err := c.Output()
	if err != nil {
		return nil, fmt.Errorf("decide: %w", err)
	}
	return out, nil
}
