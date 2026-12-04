package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"strings"

	"embody/resident"
)

const settledCap = 1024

type decider struct {
	path     string
	resident bool
	settled  []json.RawMessage
}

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
	return &decider{path: path, resident: headerSays(path, "# resident: jsonl"), settled: []json.RawMessage{}}
}

func (d *decider) asks(proposals int) bool {
	return d != nil && proposals > 0 && (proposals > 1 || d.resident)
}

func (d *decider) keep(line []byte) []byte {
	if d == nil || !d.resident {
		return nil
	}
	return bytes.Clone(line)
}

func (d *decider) settle(reflex, subject string, kept bool, made []byte, step int) {
	if d == nil || !d.resident {
		return
	}
	s := map[string]any{"reflex": reflex, "kept": kept, "step": step}
	if subject != "" {
		s["subject"] = subject
	}
	if json.Valid(made) {
		s["state"] = json.RawMessage(made)
	}
	b, _ := json.Marshal(s)
	if d.settled = append(d.settled, b); len(d.settled) > settledCap {
		d.settled = d.settled[len(d.settled)-settledCap:]
	}
}

func (a *agent) sure() {
	a.doubt.record.Kept++
	a.doubt.bits, a.doubt.run = 0, 0
}

func (a *agent) doubted(answer string, tie []*proposal, line []byte) {
	d := &a.doubt
	bits := -math.Log2(1 - d.record.precision())
	if d.run == 0 {
		p := map[string]any{"bits": math.Round(bits*10) / 10, "state": json.RawMessage(line), "step": a.step}
		if answer != "" {
			p["answer"] = answer
		} else {
			p["tie"] = []string{tie[0].e.name, tie[1].e.name}
		}
		a.note("embody.unsure", p)
	}
	d.record.Missed++
	d.bits += bits
	d.run++
	if d.bits < a.limits.Surprise {
		return
	}
	tally := fmt.Sprintf("they carried %.1f bits of surprise (the body chose clearly on %d states and was unsure on %d)", d.bits, d.record.Kept, d.record.Missed)
	if answer != "" {
		a.callFrom("_decide", "unsure", fmt.Sprintf("the decider did not recognise %d states in a row (its last answer: %s); %s", d.run, answer, tally), line, true)
	} else {
		a.callFrom("_unsure", "unsure", fmt.Sprintf("the body could not choose on %d states in a row: %s (%.2f) and %s (%.2f) were within hold_margin %.2f of each other; %s", d.run, tie[0].e.name, tie[0].worth(), tie[1].e.name, tie[1].worth(), a.limits.HoldMargin, tally), line, true)
	}
	d.bits = 0
}

type offer struct {
	Reflex string         `json:"reflex"`
	Want   float64        `json:"want"`
	Expect []*expectation `json:"expect,omitempty"`
}

func (a *agent) trusts(props []*proposal, line []byte) (map[string]float64, bool, string) {
	raw, err := a.ask(props, line)
	if err != nil {
		return nil, false, err.Error()
	}
	raw = bytes.TrimSpace(raw)
	if len(raw) == 0 {
		return nil, false, "nothing"
	}
	var r struct {
		Trust map[string]float64
		Pick  string
	}
	if raw[0] != '{' {
		r.Pick = string(raw)
	} else if json.Unmarshal(raw, &r) != nil {
		return nil, false, fmt.Sprintf("%s, not {\"trust\": {…}}", resident.Tail(raw, 200))
	}
	trust := map[string]float64{}
	for _, p := range props {
		name := p.e.name
		if r.Pick != "" {
			trust[name] = 0
			if name == r.Pick {
				trust[name] = 1
			}
		} else if t, ok := r.Trust[name]; ok && !math.IsNaN(t) {
			trust[name] = min(max(t, 0), 1)
		}
	}
	if r.Pick != "" && trust[r.Pick] != 1 {
		return nil, false, r.Pick
	}
	if len(trust) == 0 {
		return nil, false, resident.Tail(raw, 200)
	}
	return trust, true, ""
}

func (a *agent) ask(props []*proposal, line []byte) ([]byte, error) {
	d := a.decide
	offers := make([]offer, len(props))
	menu := make([]string, len(props))
	for i, p := range props {
		offers[i] = offer{Reflex: p.e.name, Want: p.want, Expect: p.expects}
		menu[i] = p.e.name
	}
	req, err := json.Marshal(map[string]any{"proposals": offers, "menu": menu, "state": json.RawMessage(line), "settled": d.settled})
	if err != nil {
		return nil, fmt.Errorf("decide: write the request: %w", err)
	}
	if d.resident {
		raw, err := a.pool.Ask("_decide", resident.Target{Path: d.path, Protocol: "jsonl"}, req)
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
