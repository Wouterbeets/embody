package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"

	"embody/resident"
)

const settledCap = 1024

type decider struct {
	path     string
	resident bool
	record   score
	bits     float64
	run      int
	settled  []json.RawMessage
}

func openDecider(dir string) *decider {
	path := filepath.Join(dir, "decide")
	if !exists(path) {
		return nil
	}
	return &decider{path: path, resident: headerSays(path, "# resident: jsonl"), settled: []json.RawMessage{}}
}

func (d *decider) asks(menu []string) bool {
	return d != nil && (len(menu) > 1 || d.resident)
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

func (a *agent) choose(menu []string, line []byte) string {
	d := a.decide
	answer, err := a.ask(menu, line)
	if err != nil {
		answer = err.Error()
	} else if slices.Contains(menu, answer) {
		d.record.Kept++
		d.bits, d.run = 0, 0
		return answer
	} else if answer == "" {
		answer = "nothing"
	}
	bits := -math.Log2(1 - d.record.precision())
	if d.run == 0 {
		a.note("embody.unsure", map[string]any{"answer": answer, "menu": menu, "bits": math.Round(bits*10) / 10, "state": json.RawMessage(line), "step": a.step})
	}
	d.record.Missed++
	d.bits += bits
	d.run++
	if d.bits >= a.limits.Surprise {
		a.callFrom("_decide", "unsure", fmt.Sprintf("the decider did not recognise %d states in a row (its last answer: %s); they carried %.1f bits of surprise (it chose on %d states and abstained on %d)", d.run, answer, d.bits, d.record.Kept, d.record.Missed), line, true)
		d.bits = 0
	}
	return ""
}

func (a *agent) ask(menu []string, line []byte) (string, error) {
	d := a.decide
	if d.resident {
		req, _ := json.Marshal(map[string]any{"menu": menu, "state": json.RawMessage(line), "settled": d.settled})
		raw, err := a.pool.Ask("_decide", resident.Target{Path: d.path, Protocol: "jsonl"}, req)
		if err != nil {
			return "", fmt.Errorf("decide: %w", err)
		}
		d.settled = d.settled[:0]
		var r struct{ Pick string }
		if len(raw) > 0 && json.Unmarshal(raw, &r) != nil {
			return "", fmt.Errorf("decide answered %s, not {\"pick\": …}", resident.Tail(raw, 200))
		}
		return r.Pick, nil
	}
	c := exec.Command(d.path)
	c.Dir = a.dir
	c.Env = append(os.Environ(), "SELF_HOME="+a.home)
	c.Stdin = strings.NewReader(strings.Join(menu, "\n") + "\n" + string(line) + "\n")
	out, err := c.Output()
	if err != nil {
		return "", fmt.Errorf("decide: %w", err)
	}
	return strings.TrimSpace(string(out)), nil
}
