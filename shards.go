package main

import (
	"encoding/json"
	"maps"
	"slices"
	"strings"

	"github.com/wouterbeets/embody/resident"
)

// The ordinary world slot sends ordered commands. Each world.* slot can
// contribute one object to a separate, atomic frame. Resolve whole fragments
// before charging the budget or letting contributors bet on the frame.
func (a *agent) commitWorldFrame(plans []slotPlan, f *frame, line []byte) slotRun {
	var out slotRun
	var frame worldFrame
	for i := range plans {
		p := &plans[i]
		a.rankFrame(p, f, line)
		out.proposed += len(p.wanting)
		out.failed = out.failed || p.failed
		out.unsure = out.unsure || p.unsure
		a.addWorldPlan(&frame, p, &out)
	}
	if len(frame.parts) > 0 {
		a.sendFrame(&frame, &out)
	}
	if len(plans) == 1 {
		p := &plans[0]
		if p.chosen != nil {
			a.acceptFrame(p, f, line)
			out.pick = p.chosen.e.name
		}
		a.tell(p, line)
		return out
	}
	var picks []string
	for i := range plans {
		p := &plans[i]
		if p.chosen != nil {
			a.acceptFrame(p, f, line)
			picks = append(picks, p.chosen.e.name)
		}
		a.tell(p, line)
	}
	out.pick = strings.Join(picks, ",")
	return out
}

func (a *agent) addFragment(slot string, acts []json.RawMessage, frame map[string]json.RawMessage, owners map[string]string) bool {
	var obj map[string]json.RawMessage
	if len(acts) != 1 || json.Unmarshal(acts[0], &obj) != nil || len(obj) == 0 {
		a.note("embody.conflict", map[string]any{"slot": slot, "why": "world shard requires one nonempty object", "step": a.step})
		return false
	}
	for _, k := range slices.Sorted(maps.Keys(obj)) {
		if prev, exists := owners[k]; exists {
			a.note("embody.conflict", map[string]any{"key": k, "slots": []string{prev, slot}, "step": a.step})
			return false
		}
	}
	for k, v := range obj {
		owners[k] = slot
		frame[k] = v
	}
	return true
}

type worldFrame struct {
	parts  []*slotPlan
	fields map[string]json.RawMessage
	owners map[string]string
}

func (a *agent) addWorldPlan(f *worldFrame, p *slotPlan, out *slotRun) {
	if p.chosen == nil || !p.chosen.hasActs() {
		return
	}
	e := p.chosen.e
	acts := a.tissue.modulateActs(e.name, p.chosen.materializeActs())
	if p.slot == "world" {
		delivered := a.deliver(e, acts)
		out.acts = append(out.acts, delivered...)
		if len(delivered) == 0 {
			p.chosen = nil
		}
		return
	}
	if f.fields == nil {
		f.fields = map[string]json.RawMessage{}
		f.owners = map[string]string{}
	}
	if !a.addFragment(p.slot, acts, f.fields, f.owners) {
		p.chosen = nil
		out.failed = true
		return
	}
	f.parts = append(f.parts, p)
}

func (a *agent) sendFrame(f *worldFrame, out *slotRun) {
	var names []string
	logFrame := false
	for _, p := range f.parts {
		names = append(names, p.chosen.e.name)
		logFrame = logFrame || p.chosen.e.resident == resident.OneShot
	}
	raw, _ := json.Marshal(f.fields)
	act := json.RawMessage(raw)
	ok, counted := a.allowed(act)
	if !ok {
		for _, p := range f.parts {
			p.chosen = nil
		}
		a.note("embody.limited", map[string]any{"reflex": strings.Join(names, ","), "act": act})
		return
	}
	out.acts = append(out.acts, act)
	if logFrame || counted && a.limits.PerDay > 0 {
		a.note("embody.sent", map[string]any{"reflex": strings.Join(names, ","), "act": act, "counted": counted})
	}
}
