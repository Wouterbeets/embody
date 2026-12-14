package main

import (
	"bytes"
	"cmp"
	"encoding/json"
	"fmt"
	"maps"
	"math"
	"slices"
	"strings"
	"time"
)

const historyCap = 256

// tickFrame is one recorded tick in the loop's in-memory flight recorder.
type tickFrame struct {
	Step     int               `json:"step"`
	At       time.Time         `json:"at"`
	RawState json.RawMessage   `json:"raw_state,omitempty"`
	State    json.RawMessage   `json:"state,omitempty"`
	Pick     string            `json:"pick"`
	Proposed int               `json:"proposed"`
	Unsure   bool              `json:"unsure,omitempty"`
	Failed   bool              `json:"failed,omitempty"`
	Acts     []json.RawMessage `json:"acts,omitempty"`
	ReflexUs float64           `json:"reflex_us"`
	StepUs   float64           `json:"step_us"`
	Slots    map[string]string `json:"slots,omitempty"`
}

func (a *agent) recordFrame(f tickFrame) {
	if a.history == nil {
		a.history = make([]tickFrame, historyCap)
	}
	a.history[a.histHead] = f
	a.histHead = (a.histHead + 1) % historyCap
	if a.histLen < historyCap {
		a.histLen++
	}
}

func (a *agent) recentFrames(n int) []tickFrame {
	if a.histLen == 0 {
		return nil
	}
	if n <= 0 || n > a.histLen {
		n = a.histLen
	}
	out := make([]tickFrame, 0, n)
	start := (a.histHead - n + historyCap) % historyCap
	for i := range n {
		out = append(out, a.history[(start+i)%historyCap])
	}
	return out
}

func (a *agent) estimateHz() float64 {
	if a.histLen < 2 {
		if a.tick() > 0 {
			return 1.0 / a.tick()
		}
		return 0
	}
	frames := a.recentFrames(min(a.histLen, 50))
	dt := frames[len(frames)-1].At.Sub(frames[0].At).Seconds()
	if dt <= 0 {
		return 0
	}
	return float64(len(frames)-1) / dt
}

type statusReport struct {
	Experiment string         `json:"experiment,omitempty"`
	Step       int            `json:"step"`
	TickHz     float64        `json:"tick_hz"`
	UptimeSec  int            `json:"uptime_sec"`
	Installs   int            `json:"installs"`
	MindSignal float64        `json:"mind_signal"`
	BodyDir    string         `json:"body_dir"`
	LiveDir    string         `json:"live_dir"`
	Limits     limitsSummary  `json:"limits"`
	Slots      []slotReport   `json:"slots"`
	Reflexes   []reflexReport `json:"reflexes"`
}

type limitsSummary struct {
	PerStep     int      `json:"per_step,omitempty"`
	PerDay      int      `json:"per_day,omitempty"`
	RequireBets bool     `json:"require_bets,omitempty"`
	BetPolicy   string   `json:"bet_policy"`
	Surprise    float64  `json:"surprise"`
	Strikes     int      `json:"strikes"`
	HoldMargin  float64  `json:"hold_margin"`
	Protected   []string `json:"protected,omitempty"`
}

type slotReport struct {
	Name       string   `json:"name"`
	Async      bool     `json:"async,omitempty"`
	Winner     string   `json:"winner,omitempty"`
	OnFallback bool     `json:"on_fallback,omitempty"`
	Signal     float64  `json:"signal,omitempty"`
	FrameKeys  []string `json:"frame_keys,omitempty"`
}

type reflexReport struct {
	Name      string  `json:"name"`
	Slot      string  `json:"slot"`
	Kind      string  `json:"kind"`
	Status    string  `json:"status"`
	Failure   string  `json:"failure,omitempty"`
	Strikes   int     `json:"strikes,omitempty"`
	OpenBets  int     `json:"open_bets,omitempty"`
	Kept      int     `json:"kept"`
	Missed    int     `json:"missed"`
	Unbet     int     `json:"unbet"`
	Precision float64 `json:"precision"`
	Wanted    int     `json:"wanted"`
	Chosen    int     `json:"chosen"`
	Void      int     `json:"void"`
	Recent    string  `json:"recent,omitempty"`
}

func (a *agent) buildStatus() statusReport {
	now := time.Now()
	openBets := a.countOpenBets()
	rep := statusReport{
		Step:       a.step,
		TickHz:     math.Round(a.estimateHz()*10) / 10,
		UptimeSec:  int(now.Sub(a.startedAt).Seconds()),
		Installs:   a.installs,
		MindSignal: math.Round(a.mindSignal*100) / 100,
		BodyDir:    a.body,
		LiveDir:    a.home,
		Limits: limitsSummary{
			PerStep: a.limits.PerStep, PerDay: a.limits.PerDay,
			RequireBets: a.limits.RequireBets, BetPolicy: a.limits.BetPolicy,
			Surprise: a.limits.Surprise, Strikes: a.limits.Strikes,
			HoldMargin: a.limits.HoldMargin, Protected: a.limits.Protected,
		},
	}
	if a.experiment != nil {
		rep.Experiment = a.experiment.progress(a.step)
	}
	for _, slot := range a.slots {
		rep.Slots = append(rep.Slots, a.buildSlotReport(slot))
	}
	for _, name := range slices.Sorted(maps.Keys(a.graph)) {
		rep.Reflexes = append(rep.Reflexes, a.buildReflexReport(name, openBets[name], now))
	}
	return rep
}

func (a *agent) buildSlotReport(slot string) slotReport {
	st := a.slotStates[slot]
	sr := slotReport{Name: slot}
	for _, e := range a.graph {
		if e.slot() == slot && e.async {
			sr.Async = true
			break
		}
	}
	if a.histLen > 0 {
		last := a.recentFrames(1)[0]
		if slot == "world" {
			sr.Winner = last.Pick
		} else if w, ok := last.Slots[slot]; ok {
			sr.Winner = w
		}
	}
	if st != nil {
		sr.OnFallback = st.fallback
		sr.Signal = math.Round(st.signal*100) / 100
		if st.frame != nil {
			sr.FrameKeys = slices.Sorted(maps.Keys(st.frame))
		}
	}
	return sr
}

func (a *agent) buildReflexReport(name string, openBets int, now time.Time) reflexReport {
	e := a.graph[name]
	r := a.reflex(name)
	s := r.score
	kind := edgeKind(e)
	return reflexReport{
		Name: name, Slot: e.slot(), Kind: kind, Status: a.reflexStatus(name, r, now),
		Strikes: r.strikes, OpenBets: openBets, Failure: r.failure,
		Kept: s.Kept, Missed: s.Missed, Unbet: s.Unbet,
		Precision: math.Round(s.precision()*1000) / 1000,
		Wanted:    s.Wanted, Chosen: s.Chosen, Void: s.Void, Recent: r.recent,
	}
}

func edgeKind(e *edge) string {
	switch {
	case e.sense:
		return "sense"
	case e.on != "":
		return "on:" + e.on
	case e.resident != "":
		return string(e.resident)
	default:
		return "oneshot"
	}
}

func (a *agent) reflexStatus(name string, r *reflexState, now time.Time) string {
	var tags []string
	if slices.Contains(a.limits.Protected, name) {
		tags = append(tags, "protected")
	}
	switch {
	case r.withdrawn:
		tags = append(tags, withdrawLabel(r, a.step, a.limits.Strikes, now))
	case r.probing:
		tags = append(tags, "probing")
	case r.held != "":
		tags = append(tags, "held:"+string(r.held))
	default:
		tags = append(tags, "active")
	}
	return strings.Join(tags, ",")
}

func withdrawLabel(r *reflexState, step, maxStrikes int, now time.Time) string {
	if maxStrikes > 0 && r.strikes >= maxStrikes {
		return fmt.Sprintf("withdrawn(%d/%d,permanent)", r.strikes, maxStrikes)
	}
	var wait []string
	if r.rearmStep > step {
		wait = append(wait, fmt.Sprintf("%d steps", r.rearmStep-step))
	}
	if !r.rearmAt.IsZero() && r.rearmAt.After(now) {
		wait = append(wait, r.rearmAt.Sub(now).Round(time.Second).String())
	}
	if len(wait) == 0 {
		return fmt.Sprintf("withdrawn(%d/%d)", r.strikes, maxStrikes)
	}
	return fmt.Sprintf("withdrawn(%d/%d,rearm:%s)", r.strikes, maxStrikes, strings.Join(wait, "/"))
}

func (a *agent) countOpenBets() map[string]int {
	counts := map[string]int{}
	for _, b := range a.owed {
		counts[b.reflex]++
	}
	for _, bets := range a.due {
		for _, b := range bets {
			counts[b.reflex]++
		}
	}
	for _, bets := range a.parked {
		for _, b := range bets {
			counts[b.reflex]++
		}
	}
	return counts
}

func (a *agent) inspectStatus(asJSON bool) ctlResponse {
	rep := a.buildStatus()
	if asJSON {
		b, _ := json.MarshalIndent(rep, "", "  ")
		return ctlResponse{OK: true, Message: string(b)}
	}
	return ctlResponse{OK: true, Message: formatStatus(rep)}
}

func formatStatus(rep statusReport) string {
	var b strings.Builder
	fmt.Fprintf(&b, "step=%d  rate=%.1fHz  uptime=%ds  installs=%d  signal=%.2f  policy=%s\n",
		rep.Step, rep.TickHz, rep.UptimeSec, rep.Installs, rep.MindSignal, rep.Limits.BetPolicy)
	fmt.Fprintf(&b, "workspace=%s  live=%s\n", rep.BodyDir, rep.LiveDir)
	if rep.Experiment != "" {
		fmt.Fprintf(&b, "experiment: %s\n", rep.Experiment)
	}
	if len(rep.Limits.Protected) > 0 {
		fmt.Fprintf(&b, "protected=%s\n", strings.Join(rep.Limits.Protected, ", "))
	}
	if len(rep.Slots) > 0 {
		b.WriteString("\nslots:\n")
		for _, s := range rep.Slots {
			flags := ""
			if s.Async {
				flags += " [async]"
			}
			if s.OnFallback {
				flags += " [fallback]"
			}
			keys := ""
			if len(s.FrameKeys) > 0 {
				keys = " keys=[" + strings.Join(s.FrameKeys, ",") + "]"
			}
			fmt.Fprintf(&b, "  %-14s winner=%-18s signal=%.2f%s%s\n", s.Name, cmp.Or(s.Winner, "-"), s.Signal, flags, keys)
		}
	}
	b.WriteString("\nreflexes:\n")
	fmt.Fprintf(&b, "  %-18s %-10s %-8s %-24s %6s %6s %6s %5s %7s %7s %4s\n",
		"NAME", "SLOT", "KIND", "STATUS", "KEPT", "MISS", "UNBET", "PREC", "WANTED", "CHOSEN", "OPEN")
	for _, r := range rep.Reflexes {
		fmt.Fprintf(&b, "  %-18s %-10s %-8s %-24s %6d %6d %6d %5.3f %7d %7d %4d\n",
			r.Name, r.Slot, r.Kind, r.Status, r.Kept, r.Missed, r.Unbet, r.Precision, r.Wanted, r.Chosen, r.OpenBets)
		if r.Failure != "" {
			fmt.Fprintf(&b, "    %q\n", r.Failure)
		}
	}
	return strings.TrimRight(b.String(), "\n")
}

func (a *agent) inspectState(mode string, since int) ctlResponse {
	raw := a.lastPostState
	if mode == "raw" || len(raw) == 0 {
		raw = a.lastState
	}
	if len(raw) == 0 {
		return ctlResponse{OK: true, Message: "{}"}
	}
	var buf bytes.Buffer
	switch mode {
	case "raw":
		if err := json.Compact(&buf, raw); err != nil {
			return ctlResponse{Message: err.Error()}
		}
		return ctlResponse{OK: true, Message: buf.String()}
	case "schema":
		return ctlResponse{OK: true, Message: a.formatSchema(raw)}
	case "diff":
		return ctlResponse{OK: true, Message: a.formatStateDiff(since)}
	default:
		if json.Indent(&buf, raw, "", "  ") == nil {
			return ctlResponse{OK: true, Message: buf.String()}
		}
		return ctlResponse{OK: true, Message: string(raw)}
	}
}

func (a *agent) formatSchema(line []byte) string {
	flat := flatten(line)
	var b strings.Builder
	fmt.Fprintf(&b, "step=%d  fields=%d\n", a.step, len(flat))
	fmt.Fprintf(&b, "  %-28s %-8s %-18s %s\n", "FIELD", "TYPE", "SOURCE", "VALUE")
	for _, k := range slices.Sorted(maps.Keys(flat)) {
		root, _, _ := strings.Cut(k, ".")
		src := cmp.Or(a.fieldSources[root], "world")
		fmt.Fprintf(&b, "  %-28s %-8s %-18s %s\n", k, valueType(flat[k]), src, show(flat, k))
	}
	return strings.TrimRight(b.String(), "\n")
}

func valueType(v any) string {
	switch v.(type) {
	case float64, int, int64:
		return "number"
	case bool:
		return "bool"
	case string:
		return "string"
	case nil:
		return "null"
	default:
		return "other"
	}
}

func (a *agent) formatStateDiff(since int) string {
	if since <= 0 {
		since = 10
	}
	frames := a.recentFrames(since + 1)
	if len(frames) < 2 {
		return "need at least 2 recorded ticks to diff state"
	}
	first, last := frames[0], frames[len(frames)-1]
	before, after := flatten(first.State), flatten(last.State)
	changed, more := changedFields(before, after, nil)
	if len(changed) == 0 {
		return fmt.Sprintf("step %d -> %d: no field changes", first.Step, last.Step)
	}
	var b strings.Builder
	fmt.Fprintf(&b, "step %d -> %d (%s -> %s):\n", first.Step, last.Step, clock(first.At), clock(last.At))
	for _, k := range changed {
		fmt.Fprintf(&b, "  %s: %s -> %s\n", k, show(before, k), show(after, k))
	}
	if more > 0 {
		fmt.Fprintf(&b, "  (and %d more)\n", more)
	}
	return strings.TrimRight(b.String(), "\n")
}

type betReport struct {
	ID          string            `json:"id,omitempty"`
	Skill       string            `json:"skill,omitempty"`
	Reflex      string            `json:"reflex"`
	Subject     string            `json:"subject,omitempty"`
	Kind        string            `json:"kind"`
	Claim       string            `json:"claim"`
	MadeStep    int               `json:"made_step"`
	AgeSteps    int               `json:"age_steps"`
	Remaining   string            `json:"remaining"`
	AlreadyHeld bool              `json:"already_held,omitempty"`
	Fields      map[string]string `json:"fields,omitempty"`
}

func (a *agent) inspectBets(reflexFilter string, asJSON bool) ctlResponse {
	now := time.Now()
	curLine := a.lastPostState
	if len(curLine) == 0 {
		curLine = a.lastState
	}
	cur := flatten(curLine)
	var list []betReport
	for _, k := range slices.SortedFunc(maps.Keys(a.owed), owedOrder) {
		b := a.owed[k]
		if reflexFilter != "" && b.reflex != reflexFilter {
			continue
		}
		list = append(list, a.describeBet(b, cur, now, false))
	}
	for _, step := range slices.Sorted(maps.Keys(a.due)) {
		for i := range a.due[step] {
			b := &a.due[step][i]
			if reflexFilter != "" && b.reflex != reflexFilter {
				continue
			}
			list = append(list, a.describeBet(b, cur, now, true))
		}
	}
	if asJSON {
		out, _ := json.MarshalIndent(list, "", "  ")
		return ctlResponse{OK: true, Message: string(out)}
	}
	return ctlResponse{OK: true, Message: a.formatBets(list, reflexFilter)}
}

func (a *agent) describeBet(b *bet, cur map[string]any, now time.Time, forecast bool) betReport {
	kind := b.x.timing()
	before := flatten(b.seen)
	fields := map[string]string{}
	for _, k := range b.x.fields() {
		fields[k] = show(before, k) + " -> " + show(cur, k)
	}
	return betReport{
		ID: b.x.ID, Skill: b.x.Skill, Reflex: b.reflex, Subject: b.subject, Kind: kind, Claim: b.x.String(),
		MadeStep: b.made, AgeSteps: a.step - b.made, Remaining: betRemaining(b, a.step, now, forecast),
		AlreadyHeld: b.held, Fields: fields,
	}
}

func betRemaining(b *bet, step int, now time.Time, forecast bool) string {
	if forecast {
		return fmt.Sprintf("%d steps", max(b.made+b.x.At-step, 0))
	}
	switch d := b.due.(type) {
	case byStep:
		return fmt.Sprintf("%d steps", max(int(d)-step, 0))
	case byTime:
		rem := time.Time(d).Sub(now).Round(time.Millisecond)
		if rem < 0 {
			return "overdue"
		}
		return rem.String()
	}
	return "?"
}

func (a *agent) formatBets(list []betReport, reflexFilter string) string {
	var b strings.Builder
	if len(list) == 0 {
		b.WriteString("no open bets\n")
	} else {
		fmt.Fprintf(&b, "open bets (%d):\n", len(list))
		for _, br := range list {
			warn := ""
			if br.ID != "" {
				br.Claim = "[" + br.ID + "] " + br.Claim
			}
			if br.AlreadyHeld {
				warn = " [ALREADY_HELD -> unbet!]"
			}
			fmt.Fprintf(&b, "  %-16s %-6s %-32s age=%d rem=%s%s\n", br.Reflex, br.Kind, br.Claim, br.AgeSteps, br.Remaining, warn)
			for _, k := range slices.Sorted(maps.Keys(br.Fields)) {
				fmt.Fprintf(&b, "    %s: %s\n", k, br.Fields[k])
			}
		}
	}
	a.appendRecentOutcomes(&b, reflexFilter)
	return strings.TrimRight(b.String(), "\n")
}

func (a *agent) appendRecentOutcomes(b *strings.Builder, reflexFilter string) {
	var lines []string
	for _, name := range slices.Sorted(maps.Keys(a.graph)) {
		if reflexFilter != "" && name != reflexFilter {
			continue
		}
		r := a.reflex(name)
		if r.recent == "" && r.lastBet == nil {
			continue
		}
		last := ""
		if r.lastBet != nil {
			verdict := "missed"
			if r.lastBet.Kept {
				verdict = "kept"
			}
			if r.lastBet.Void {
				verdict = "void"
			}
			last = fmt.Sprintf(" last=%s@%d(%s)", verdict, r.lastBet.Step, r.lastBet.Expected)
			if r.lastBet.ID != "" {
				last += " id=" + r.lastBet.ID
			}
		}
		lines = append(lines, fmt.Sprintf("  %-16s [%s]%s", name, r.recent, last))
	}
	if len(lines) > 0 {
		b.WriteString("\nrecent settled (oldest->newest, K=kept M=missed):\n")
		for _, l := range lines {
			b.WriteString(l + "\n")
		}
	}
}

func (a *agent) inspectTrace(n int, reflexFilter string, asJSON bool) ctlResponse {
	if n <= 0 {
		n = 20
	}
	frames := a.recentFrames(historyCap)
	var matched []tickFrame
	for _, f := range frames {
		if reflexFilter != "" && !frameMatchesReflex(f, reflexFilter) {
			continue
		}
		matched = append(matched, tickFrame{
			Step: f.Step, At: f.At, Pick: f.Pick, Proposed: f.Proposed,
			Unsure: f.Unsure, Failed: f.Failed, Acts: f.Acts,
			ReflexUs: f.ReflexUs, StepUs: f.StepUs, Slots: f.Slots,
		})
	}
	if len(matched) > n {
		matched = matched[len(matched)-n:]
	}
	if asJSON {
		out, _ := json.MarshalIndent(matched, "", "  ")
		return ctlResponse{OK: true, Message: string(out)}
	}
	return ctlResponse{OK: true, Message: formatTrace(matched)}
}

func frameMatchesReflex(f tickFrame, name string) bool {
	if f.Pick == name || slices.Contains(strings.Split(f.Pick, ","), name) {
		return true
	}
	for _, w := range f.Slots {
		if w == name {
			return true
		}
	}
	return false
}

func formatTrace(frames []tickFrame) string {
	if len(frames) == 0 {
		return "no matching trace ticks"
	}
	var b strings.Builder
	for _, f := range frames {
		acts := "[]"
		if len(f.Acts) > 0 {
			raw, _ := json.Marshal(f.Acts)
			acts = string(raw)
			if len(acts) > 100 {
				acts = acts[:100] + "…"
			}
		}
		flags := ""
		if f.Unsure {
			flags += " UNSURE"
		}
		if f.Failed {
			flags += " FAILED"
		}
		fmt.Fprintf(&b, "#%-6d %s  pick=%-16s prop=%d  %.0f/%.0fus%s  acts=%s\n",
			f.Step, clock(f.At), cmp.Or(f.Pick, "(none)"), f.Proposed, f.ReflexUs, f.StepUs, flags, acts)
	}
	return strings.TrimRight(b.String(), "\n")
}
