package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"slices"
	"strings"
	"time"
)

const (
	maxProbeTicks   = 200
	probeWaitWindow = 20 * time.Second
)

type liveProbe struct {
	acts    []json.RawMessage
	total   int
	left    int
	until   []guard
	snap    map[string]float64
	before  []byte
	limited int
	hit     bool
	done    chan probeResult
}

type probeResult struct {
	Ticks   int
	Limited int
	Hit     bool
	Before  []byte
	After   []byte
	Err     string
}

func (a *agent) runProbe(req ctlRequest) ctlResponse {
	acts, err := parseProbeActs(req.Act)
	if err != nil {
		return ctlResponse{Message: "probe: " + err.Error()}
	}
	ticks := req.For
	if ticks <= 0 {
		ticks = 1
	}
	if ticks > maxProbeTicks {
		ticks = maxProbeTicks
	}
	until, err := parseProbeUntil(req.Until)
	if err != nil {
		return ctlResponse{Message: "probe: " + err.Error()}
	}
	done := make(chan probeResult, 1)
	var rejected string
	if !a.do(func() {
		if a.probe != nil {
			rejected = "another probe is already running"
			return
		}
		a.probe = &liveProbe{acts: acts, total: ticks, left: ticks, until: until, done: done}
	}) {
		return shuttingDown
	}
	if rejected != "" {
		return ctlResponse{Message: "probe: " + rejected}
	}
	select {
	case res := <-done:
		return formatProbeResult(res)
	case <-time.After(probeWaitWindow):
		a.do(func() { a.probe = nil })
		return ctlResponse{Message: fmt.Sprintf("probe timed out after %v waiting for world ticks", probeWaitWindow)}
	case <-a.done:
		return shuttingDown
	}
}

func parseProbeActs(raw string) ([]json.RawMessage, error) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return nil, fmt.Errorf("--act '<json>' is required")
	}
	if raw[0] == '[' {
		var acts []json.RawMessage
		if err := json.Unmarshal([]byte(raw), &acts); err != nil {
			return nil, fmt.Errorf("parse --act array: %w", err)
		}
		return acts, nil
	}
	var obj map[string]any
	if err := json.Unmarshal([]byte(raw), &obj); err != nil {
		return nil, fmt.Errorf("parse --act object: %w", err)
	}
	return []json.RawMessage{json.RawMessage(raw)}, nil
}

func parseProbeUntil(raw string) ([]guard, error) {
	fields := strings.Fields(raw)
	for _, tok := range fields {
		if err := validateGuard(tok, true); err != nil {
			return nil, fmt.Errorf("--until: %w", err)
		}
	}
	return parseGuards(true, fields...), nil
}

// stepProbe intercepts ticks while a bounded live probe is active, obeying all
// operator limits and returning control to normal reflexes as soon as it finishes.
func (a *agent) stepProbe(state map[string]any, line []byte) (slotRun, bool) {
	p := a.probe
	if p == nil {
		return slotRun{}, false
	}
	if len(p.before) == 0 {
		p.before = bytes.Clone(line)
		p.snap = (&expectation{rules: p.until}).snapshot(state)
	}
	sent := p.total - p.left
	if sent > 0 && len(p.until) > 0 && holdsAll(p.until, state, p.snap) {
		p.hit = true
		a.finishProbe(line)
		return slotRun{}, false
	}
	if p.left <= 0 {
		a.finishProbe(line)
		return slotRun{}, false
	}
	p.left--
	var delivered []json.RawMessage
	for _, act := range p.acts {
		ok, counted := a.allowed(act)
		if !ok {
			p.limited++
			a.note("embody.limited", map[string]any{"reflex": "_probe", "act": act})
			continue
		}
		delivered = append(delivered, act)
		if counted && a.limits.PerDay > 0 {
			a.note("embody.sent", map[string]any{"reflex": "_probe", "act": act, "counted": counted})
		}
	}
	return slotRun{pick: "_probe", proposed: 1, acts: delivered}, true
}

func (a *agent) finishProbe(after []byte) {
	p := a.probe
	if p == nil {
		return
	}
	a.probe = nil
	res := probeResult{
		Ticks:   p.total - p.left,
		Limited: p.limited,
		Hit:     p.hit,
		Before:  p.before,
		After:   bytes.Clone(after),
	}
	select {
	case p.done <- res:
	default:
	}
}

func formatProbeResult(res probeResult) ctlResponse {
	if res.Err != "" {
		return ctlResponse{Message: "probe: " + res.Err}
	}
	before, after := flatten(res.Before), flatten(res.After)
	changed, more := changedFields(before, after, nil)
	var b strings.Builder
	fmt.Fprintf(&b, "probe completed: ticks=%d", res.Ticks)
	if res.Hit {
		b.WriteString(" until=HIT")
	}
	if res.Limited > 0 {
		fmt.Fprintf(&b, " limited=%d", res.Limited)
	}
	b.WriteString("\n")
	if len(changed) == 0 {
		b.WriteString("no state fields changed")
	} else {
		b.WriteString("state changes (largest first):\n")
		for _, k := range changed {
			fmt.Fprintf(&b, "  %s: %s -> %s\n", k, show(before, k), show(after, k))
		}
		if more > 0 {
			fmt.Fprintf(&b, "  (and %d more)\n", more)
		}
	}
	return ctlResponse{OK: true, Message: strings.TrimRight(b.String(), "\n")}
}

// cancelProbe aborts any active probe cleanly on loop shutdown.
func (a *agent) cancelProbe() {
	if a.probe == nil {
		return
	}
	p := a.probe
	a.probe = nil
	select {
	case p.done <- probeResult{Err: "world ended during probe", Ticks: p.total - p.left, Before: p.before, After: slices.Clone(a.lastPostState)}:
	default:
	}
}
