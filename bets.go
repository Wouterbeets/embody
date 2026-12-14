package main

import (
	"cmp"
	"encoding/json"
	"fmt"
	"maps"
	"math"
	"slices"
	"strconv"
	"strings"
	"time"
)

// reflexState is what the loop remembers about one reflex between states.
type reflexState struct {
	precisionStep int
	prior         float64
	score         score
	scored        bool      // the score changed since it was last written to the log
	withdrawn     bool      // off the menu, its fallback standing in
	rearmStep     int       // when withdrawn: back on at this step, if not 0,
	rearmAt       time.Time // and not before this time, if set
	strikes       int
	unbet         int    // consecutive betless acts under require_bets
	held          cause  // why it would have been withdrawn, had it a fallback
	asked         string // the reason it last gave for waking the mind
	asking        bool   // it gave one on this state
	told          told
	lastBet       *betOutcome
	lastBetVal    betOutcome
	forecasts     int    // its bets waiting in agent.due
	recent        string // its last settled bets, oldest first: K kept, M missed
	probing       bool   // re-armed on trial: one act, then off until its bets settle
	trial         int    // which trial, so a bet from an earlier one is not taken for it
}

type betOutcome struct {
	Kept     bool   `json:"kept"`
	Expected string `json:"expected"`
	Step     int    `json:"step"`
}

// slotState is what the loop remembers about one slot between states.
type slotState struct {
	frame    map[string]any // what the slot last published
	step     int            // when it last ran,
	at       time.Time      // by both clocks
	fallback bool           // a stand-in holds it
	signal   float64        // accumulated surprise on this slot
	signalAt time.Time      // when signal was last updated
	inflight bool           // an async refresh is currently running
	betArmed bool           // wake immediately when the slot's open bet settles
}

type score struct {
	Kept, Missed, Unbet, Wanted, Chosen, Void int
}

func (s score) precision() float64 {
	return float64(s.Kept+9) / float64(s.Kept+s.Missed+10)
}

// told is what a reflex hears about the last choice it took part in.
type told struct {
	step   int
	chosen string
	mine   bool
}

// A bet is an expectation a reflex staked on a subject when it was chosen.
type bet struct {
	reflex, subject string
	x               *expectation
	due             deadline
	state           []byte             // the state it was made on, for the decider
	snap            map[string]float64 // where its @0 guards measure from
	horizonSec      float64
	made            int
	expires         int
	credit          *fieldCredit
	held            bool              // it held already when it was made, so keeping it proves nothing
	probe           int               // the trial it was staked on, if its reflex was on trial
	seen            []byte            // the state it was staked on, for the case file
	acts            []json.RawMessage // what the reflex sent with it
	at              time.Time         // when it was staked
}

// A deadline is when an owed bet falls due.
//
//sumtype:decl
type deadline interface{ isDeadline() }

type (
	byStep int       // at this step, on a state about the bet's subject
	byTime time.Time // at this time, on whatever state comes then
)

func (byStep) isDeadline() {}
func (byTime) isDeadline() {}

// overdue reports whether a bet's deadline has passed on this state.
func (b *bet) overdue(step int, here bool) bool {
	switch due := b.due.(type) {
	case byStep:
		return here && step >= int(due)
	case byTime:
		return time.Now().After(time.Time(due))
	}
	return false
}

// owedKey names a bet a reflex owes on a subject: one per claim, so a reflex
// can owe several things at once, and staking the same claim again does not
// restart its clock.
type owedKey struct {
	reflex, subject string
	hold            bool
	claim           string
}

// missKey names a run of misses: a reflex's bets on a subject, forecasts and
// invariants apart.
type missKey struct {
	reflex, subject string
	fast, hold      bool
}

type slotSubject struct{ slot, subject string }

type surprise struct {
	bits  map[string]map[missKey]float64
	total map[string]float64
}

func newSurprise() surprise {
	return surprise{bits: map[string]map[missKey]float64{}, total: map[string]float64{}}
}

func (s surprise) of(reflex string) float64 { return s.total[reflex] }
func (s surprise) at(k missKey) float64     { return s.bits[k.reflex][k] }

func (s surprise) add(k missKey, bits float64) float64 {
	m := s.bits[k.reflex]
	if m == nil {
		m = map[missKey]float64{}
		s.bits[k.reflex] = m
	}
	m[k] += bits
	s.total[k.reflex] += bits
	return m[k]
}

func (s surprise) drop(k missKey) {
	m := s.bits[k.reflex]
	v, ok := m[k]
	if !ok {
		return
	}
	if delete(m, k); len(m) == 0 {
		s.forget(k.reflex)
		return
	}
	s.total[k.reflex] -= v
}

func (s surprise) forget(reflex string) {
	delete(s.bits, reflex)
	delete(s.total, reflex)
}

type missRun struct {
	Subject string  `json:"subject"`
	Fast    bool    `json:"fast,omitempty"`
	Hold    bool    `json:"hold,omitempty"`
	Bits    float64 `json:"bits"`
}

func (s surprise) runs(reflex string) []missRun {
	var out []missRun
	for k, b := range s.bits[reflex] {
		out = append(out, missRun{k.subject, k.fast, k.hold, b})
	}
	return out
}

func (s surprise) restore(reflex string, runs []missRun, total float64) {
	s.forget(reflex)
	for _, r := range runs {
		s.add(missKey{reflex, r.Subject, r.Fast, r.Hold}, r.Bits)
	}
	if len(runs) > 0 {
		s.total[reflex] = total
	}
}

func at[V any](m map[string]*V, key string) *V {
	v := m[key]
	if v == nil {
		v = new(V)
		m[key] = v
	}
	return v
}

func (a *agent) reflex(name string) *reflexState { return at(a.reflexes, name) }
func (a *agent) slot(name string) *slotState     { return at(a.slotStates, name) }

func (a *agent) slotOf(name string) string {
	if e := a.graph[name]; e != nil && (e.owns != "" || e.treeSlot != "") {
		return e.slot()
	}
	if s := treePipeSlot(a.graph, name); s != "" {
		return s
	}
	return "world"
}

func (a *agent) syncMindSignal() {
	peak := 0.0
	for _, s := range a.slotStates {
		if s.signal > peak {
			peak = s.signal
		}
	}
	a.mindSignal = peak
}

// score is a reflex's score, about to change.
func (a *agent) score(name string) *score {
	r := a.reflex(name)
	r.scored = true
	return &r.score
}

func (a *agent) enforcing() bool { return a.limits.BetPolicy != betsObserveOnly }

func (a *agent) trustOf(p *proposal) float64 {
	if a.enforcing() && a.limits.RequireBets && !p.hasExpects() && !a.isFallbackTarget(p.e.name) {
		return 0.15
	}
	return a.historyTrust(p.e.name)
}

func (a *agent) isFallbackTarget(name string) bool {
	return a.cache().fallbackTargets[name]
}

func (a *agent) historyTrust(name string) float64 {
	if !a.enforcing() {
		return 1
	}
	s := a.reflex(name).score
	t := s.precision()
	if a.limits.RequireBets {
		t = float64(s.Kept+1) / float64(s.Kept+s.Missed+2)
	}
	return t * math.Exp2(-a.misses.of(name)/max(a.limits.Surprise, 1))
}

func fallsBackTo(g map[string]*edge, name string) bool {
	for _, e := range g {
		if e.fallback == name {
			return true
		}
	}
	return treeIsFallbackTarget(g, name)
}

const (
	signalHorizon   = 0.5
	minSignalWeight = 0.01
	maxSignalWeight = 4.0
	signalHalfLife  = 60 * time.Second
	rearmSteps      = 10
	rearmDur        = 2 * time.Second
)

func decaySlotSignal(s *slotState, now time.Time) {
	if s.signal <= 0 {
		s.signal, s.signalAt = 0, time.Time{}
		return
	}
	if !s.signalAt.IsZero() {
		if dt := now.Sub(s.signalAt); dt > 0 {
			s.signal *= math.Exp2(-dt.Seconds() / signalHalfLife.Seconds())
		}
	}
	if s.signal < minSignalWeight {
		s.signal, s.signalAt = 0, time.Time{}
		return
	}
	s.signalAt = now
}

// tick is the seconds between states: what the world says, else limits.json.
func (a *agent) tick() float64 {
	if a.dt > 0 {
		return a.dt
	}
	return a.limits.DT
}

// signalWeight scales a miss by how far ahead the bet looked, where the world has a timescale.
func (a *agent) signalWeight(horizonSec float64) float64 {
	if a.tick() <= 0 {
		return 1
	}
	return min(max(horizonSec/signalHorizon, minSignalWeight), maxSignalWeight)
}

// standIn is the fallback that can take a reflex's place now, if it has one.
func (a *agent) standIn(name string) *edge {
	e := a.graph[name]
	if e == nil {
		return nil
	}
	if fb := a.graph[e.fallback]; fb != nil && fb.name != name && !a.off(fb.name) {
		return fb
	}
	return nil
}

// scheduleRearm sets when a withdrawn reflex comes back: twice as long for each strike.
func (a *agent) scheduleRearm(name string, strikes int) {
	mult := 1 << min(max(strikes-1, 0), 16)
	after := a.limits.RearmAfter
	if after == (span{}) {
		after = span{rearmSteps, rearmDur}
	}
	r := a.reflex(name)
	if after.steps > 0 {
		r.rearmStep = a.step + after.steps*mult
	}
	if after.dur > 0 {
		r.rearmAt = time.Now().Add(after.dur * time.Duration(mult))
	}
}

// off reports whether a reflex is off the menu: withdrawn, or on trial with
// its probe still open.
func (a *agent) off(name string) bool {
	r := a.reflexes[name]
	return r != nil && (r.withdrawn || r.probing && a.probeOpen(name, r.trial))
}

// probeOpen reports whether a reflex has a bet open from the given trial.
func (a *agent) probeOpen(name string, trial int) bool {
	mine := func(b *bet) bool { return b.reflex == name && b.probe == trial }
	for _, b := range a.owed {
		if mine(b) {
			return true
		}
	}
	for _, bets := range a.due {
		for i := range bets {
			if mine(&bets[i]) {
				return true
			}
		}
	}
	for _, bets := range a.parked {
		for i := range bets {
			if mine(&bets[i]) {
				return true
			}
		}
	}
	return false
}

// protected reports whether a reflex is an async slot the limits keep on.
func (a *agent) protected(name string) bool {
	e := a.graph[name]
	return e != nil && e.async && slices.Contains(a.limits.Protected, name)
}

// rearmCheck puts withdrawn reflexes back on the menu once their wait is
// over, on trial: the first act it bets on is a probe, and until that bet
// settles the fallback stands in again. A kept probe ends the trial; a lost
// one withdraws it at once, with another strike.
func (a *agent) rearmCheck() {
	var now time.Time
	for name, r := range a.reflexes {
		if !r.withdrawn || r.rearmStep == 0 && r.rearmAt.IsZero() || a.step < r.rearmStep {
			continue
		}
		if !r.rearmAt.IsZero() {
			if now.IsZero() {
				now = time.Now()
			}
			if now.Before(r.rearmAt) {
				continue
			}
		}
		r.withdrawn, r.rearmStep, r.rearmAt, r.scored = false, 0, time.Time{}, true
		r.probing = !a.protected(name)
		r.trial++
		a.misses.forget(name)
		slot := "world"
		if e := a.graph[name]; e != nil {
			slot = e.slot()
			a.slot(slot).step, a.slot(slot).at = 0, time.Time{}
		}
		a.note("embody.rearmed", map[string]any{"reflex": name, "slot": slot, "strikes": r.strikes, "probe": r.probing, "step": a.step})
	}
}

// withdraw takes a reflex off the menu in favour of its fallback, for a
// while or after enough strikes for good, and tells the mind when it should
// know. A reflex with no fallback stays on, and the mind is told once.
func (a *agent) withdraw(name string, why cause, detail string, line []byte, signal float64, evidence string) {
	r := a.reflex(name)
	if a.standIn(name) == nil && !treeHasFallback(a.graph, name) {
		if r.held == "" {
			r.held = why
			a.record("embody.held", map[string]any{"reflex": name, "impasse": why, "why": detail, "step": a.step})
			a.callFrom(notice{name, why, fmt.Sprintf("the reflex %s would have been taken off the menu, but it has no fallback, so it stays on: %s", name, detail), line, evidence}, true)
		}
		return
	}
	slot := a.slotOf(name)
	r.withdrawn, r.rearmStep, r.rearmAt, r.probing = true, 0, time.Time{}, false
	r.strikes++
	a.pool.Drop(name)
	st := a.slot(slot)
	now := time.Now()
	decaySlotSignal(st, now)
	st.fallback, st.step, st.at = true, 0, time.Time{}
	st.signal += signal
	st.signalAt = now
	a.syncMindSignal()
	last := a.limits.Strikes > 0 && r.strikes >= a.limits.Strikes
	escalate := why != causeSurprised || st.signal >= cmp.Or(max(a.limits.MindSignal, 0), a.limits.Surprise) || last
	a.record("embody.withdrawn", map[string]any{"reflex": name, "slot": slot, "impasse": why, "why": detail, "strikes": r.strikes, "rearm": !last, "step": a.step})
	until := fmt.Sprintf("after %d strikes it stays off until it is installed again", r.strikes)
	if !last {
		until = "it comes back on after a while"
		a.scheduleRearm(name, r.strikes)
	}
	if escalate {
		st.signal, st.signalAt = 0, time.Time{}
		a.syncMindSignal()
		a.callFrom(notice{name, why, fmt.Sprintf("the reflex %s was taken off the menu, %s: %s", name, until, detail), line, evidence}, true)
	}
}

// voidFor drops the bets a reflex has open on a subject: it was outscored
// there, so the world will not say whether they would have held.
func (a *agent) voidFor(reflex, subject string) {
	n := len(a.owed)
	maps.DeleteFunc(a.owed, func(k owedKey, _ *bet) bool { return k.reflex == reflex && k.subject == subject })
	n -= len(a.owed)
	if r := a.reflex(reflex); r.forecasts > 0 {
		if bets := a.parked[subject]; len(bets) > 0 {
			left := slices.DeleteFunc(bets, func(b bet) bool { return b.reflex == reflex })
			gone := len(bets) - len(left)
			r.forecasts -= gone
			n += gone
			if len(left) == 0 {
				delete(a.parked, subject)
			} else {
				a.parked[subject] = left
			}
		}
		for step, bets := range a.due {
			left := slices.DeleteFunc(bets, func(b bet) bool { return b.reflex == reflex && b.subject == subject })
			gone := len(bets) - len(left)
			a.due[step], n, r.forecasts = left, n+gone, r.forecasts-gone
		}
	}
	if n > 0 {
		a.score(reflex).Void += n
	}
}

// settle scores a bet that fell due. Keeping one heals a strike and quiets
// the signal to the mind, unless the bet held already when it was made.
func (a *agent) settle(b *bet, kept bool, expected string, fast bool, line []byte) {
	r, s, key := a.reflex(b.reflex), a.score(b.reflex), missKey{b.reflex, b.subject, fast, b.x.Hold}
	r.lastBetVal = betOutcome{Kept: kept, Expected: expected, Step: a.step}
	r.lastBet = &r.lastBetVal
	// Unordered hold/outcome bets share a prior. Forecasts are an ordered
	// stream of separate observations, including deferred subjects.
	if !fast && (r.precisionStep != a.step || r.prior == 0) {
		r.precisionStep, r.prior = a.step, s.precision()
	}
	if a.enforcing() {
		a.decide.settle(b, kept, a.step)
	}
	if !kept {
		r.remember(false)
		a.miss(b, key, expected, line)
		return
	}
	if b.held {
		s.Unbet++
		return
	}
	r.remember(true)
	a.misses.drop(key)
	if r.held == causeSurprised {
		r.held = ""
	}
	s.Kept++
	r.strikes = max(r.strikes-1, 0)
	if r.probing && b.probe == r.trial && !a.probeOpen(b.reflex, r.trial) {
		r.probing = false
		a.note("embody.requalified", map[string]any{"reflex": b.reflex, "trial": r.trial, "step": a.step})
	}
	if a.enforcing() {
		a.tissue.reinforce(b.reflex, b.credit, true, 0)
	}
	decaySlotSignal(a.slot(a.slotOf(b.reflex)), time.Now())
	a.syncMindSignal()
}

func (r *reflexState) missPrecision(step int, forecast bool) float64 {
	if forecast || r.prior == 0 || r.precisionStep != step {
		return r.score.precision()
	}
	return r.prior
}

// miss charges a lost bet: bits of surprise by how sure the reflex had been,
// and enough of them in a row on one subject withdraws it.
func (a *agent) miss(b *bet, key missKey, expected string, line []byte) {
	r, s := a.reflex(b.reflex), a.score(b.reflex)
	prior := r.missPrecision(a.step, key.fast)
	bits, w := -math.Log2(1-prior), a.signalWeight(b.horizonSec)
	if !b.held {
		s.Missed++
	}
	if a.enforcing() {
		a.tissue.reinforce(b.reflex, b.credit, false, bits)
	}
	if a.misses.at(key) == 0 && !key.fast {
		p := map[string]any{"reflex": b.reflex, "subject": b.subject, "expected": expected, "bits": math.Round(bits*10) / 10, "signal": math.Round(bits*w*100) / 100, "state": json.RawMessage(line), "step": a.step}
		if !a.enforcing() {
			p["shadow"] = true
		}
		a.note("embody.surprised", p)
	}
	a.charge(b, key, a.misses.add(key, bits), w, expected, line)
}

// charge withdraws a reflex whose run of misses reached the surprise limit,
// or whose probe after re-arming lost, and tells the mind the case.
func (a *agent) charge(b *bet, key missKey, run, w float64, expected string, line []byte) {
	r := a.reflex(b.reflex)
	probe := r.probing && b.probe == r.trial
	if run < a.limits.Surprise && !probe || r.withdrawn || !a.enforcing() {
		return
	}
	if a.protected(b.reflex) {
		a.misses.drop(key)
		return
	}
	why := fmt.Sprintf("it expected %s and the world did not do that", expected)
	if probe {
		why = "its probe after re-arming lost: " + why
	}
	a.withdraw(b.reflex, causeSurprised, why, line, run*w, a.caseOf(b, expected, line))
	if r.withdrawn {
		a.misses.drop(key)
	}
}

// keepScores writes the scores that changed to the log, where the ledger view reads them.
func (a *agent) keepScores() {
	for name, r := range a.reflexes {
		if e, s := a.graph[name], r.score; e != nil && r.scored {
			p := map[string]any{"reflex": name, "rev": e.rev, "kept": s.Kept, "missed": s.Missed, "unbet": s.Unbet, "wanted": s.Wanted, "chosen": s.Chosen, "void": s.Void}
			if runs := a.misses.runs(name); len(runs) > 0 {
				p["surprise"], p["runs"] = a.misses.of(name), runs
			}
			a.note("embody.scored", p)
		}
		r.scored = false
	}
}

// readLedger takes up the scores of the reflexes whose scripts have not changed.
func (a *agent) readLedger() {
	out, _ := self(a.home, nil, "view", "ledger", "runs")
	for _, line := range strings.Split(string(out), "\n") {
		f := strings.Split(line, "\t")
		if e := a.graph[f[0]]; len(f) < 6 || e == nil || e.rev != f[5] {
			continue
		}
		n := make([]int, 9)
		for i := 1; i < min(len(f), 9); i++ {
			n[i], _ = strconv.Atoi(f[i])
		}
		a.reflex(f[0]).score = score{Kept: n[1], Missed: n[2], Unbet: n[3], Wanted: n[6], Chosen: n[7], Void: n[8]}
		if len(f) > 10 {
			var runs []missRun
			total, _ := strconv.ParseFloat(f[9], 64)
			_ = json.Unmarshal([]byte(strings.ReplaceAll(f[10], `\\`, `\`)), &runs)
			a.misses.restore(f[0], runs, total)
		}
	}
}

type pass uint8

const (
	beforePipes pass = iota
	piped
	afterPipes
)

// check settles the bets this state decides: forecasts due now, and owed bets
// that came true, broke, or ran out of time.
func (a *agent) check(state map[string]any, line []byte, p pass) {
	a.checkFrame(&frame{m: state}, line, p)
}

func (a *agent) checkFrame(f *frame, line []byte, p pass) {
	if p == afterPipes && len(a.pipeFed) == 0 {
		return
	}
	if len(a.owed) == 0 && len(a.due) == 0 && len(a.parked) == 0 && len(a.expire) == 0 {
		return
	}
	subject := f.subject()
	a.checkDueFrame(f, subject, line, p)
	if len(a.owed) == 0 {
		return
	}
	if len(a.owed) == 1 {
		for key, b := range a.owed {
			if a.settlesInFrame(p, b.x, f) && (p == beforePipes || b.made != a.step) {
				a.trySettleOwedFrame(key, b, f, subject, line)
			}
		}
		return
	}
	var ready []owedKey
	for key, b := range a.owed {
		if !a.settlesInFrame(p, b.x, f) || p != beforePipes && b.made == a.step {
			continue
		}
		ready = append(ready, key)
	}
	slices.SortFunc(ready, owedOrder)
	for _, key := range ready {
		a.trySettleOwedFrame(key, a.owed[key], f, subject, line)
	}
}

func (a *agent) trySettleOwedFrame(key owedKey, b *bet, f *frame, subject string, line []byte) {
	settled, kept, why := settleOwedFrame(b, f, b.subject == subject, a.step)
	if !settled {
		return
	}
	delete(a.owed, key)
	b.held = b.held || b.x.By > 0 && kept && b.x.vacuousFrame(f)
	a.settle(b, kept, why, false, line)
}

// owedOrder settles a reflex's bets subject by subject, holds first.
func owedOrder(x, y owedKey) int {
	return cmp.Or(strings.Compare(x.reflex, y.reflex), strings.Compare(x.subject, y.subject),
		-cmp.Compare(btoi(x.hold), btoi(y.hold)), strings.Compare(x.claim, y.claim))
}

func (a *agent) checkDueFrame(f *frame, subject string, line []byte, p pass) {
	if p == beforePipes && (len(a.parked) > 0 || len(a.expire) > 0) {
		a.resumeForecasts(subject)
	}
	dueNow := a.due[a.step]
	if len(dueNow) == 0 {
		return
	}
	var wait []bet
	for i := range dueNow {
		b := &dueNow[i]
		if b.subject != subject {
			if a.parked == nil {
				a.parked = map[string][]bet{}
				a.expire = map[int][]string{}
			}
			if w := a.limits.ForecastWait; w > 0 {
				b.expires = a.step + w
				a.expire[b.expires] = append(a.expire[b.expires], b.subject)
			}
			a.parked[b.subject] = append(a.parked[b.subject], *b)
			continue
		}
		if !a.settlesInFrame(p, b.x, f) {
			wait = append(wait, *b)
			continue
		}
		a.reflex(b.reflex).forecasts--
		kept, why := b.x.settleFrame(f, b.snap)
		b.held = b.held || kept && b.x.vacuousFrame(f)
		a.settle(b, kept, why, true, line)
	}
	if len(wait) == 0 || p == afterPipes {
		delete(a.due, a.step)
		if len(wait) == 0 && len(a.betSlicePool) < 16 {
			clear(dueNow)
			a.betSlicePool = append(a.betSlicePool, dueNow[:0])
		}
	} else {
		a.due[a.step] = wait
	}
}

func (a *agent) settlesInFrame(p pass, x *expectation, f *frame) bool {
	if len(a.pipeFed) == 0 {
		return p == beforePipes
	}
	fed, ready := false, true
	read := func(k string) {
		if a.pipeFed[k] {
			fed, ready = true, ready && f.hasKey(k)
		}
	}
	if x.hasNear1 && len(x.near1.Steps) > 0 {
		read(x.near1.Steps[0].Key)
	}
	for k := range x.Near {
		root, _, _ := strings.Cut(k, ".")
		read(root)
	}
	for _, g := range x.rules {
		read(g.root())
	}
	switch p {
	case beforePipes:
		return !fed
	case piped:
		return fed && ready
	case afterPipes:
	}
	return fed
}

func settleOwedFrame(b *bet, f *frame, here bool, step int) (bool, bool, string) {
	if b.x.By > 0 {
		// judged on the first state that carries its fields, else at its deadline
		if here && b.x.evidentFrame(f) || b.overdue(step, here) {
			kept, why := b.x.settleFrame(f, b.snap)
			return true, kept, why
		}
		return false, false, ""
	}
	if here {
		kept, why := b.x.settleFrame(f, b.snap)
		if kept != b.x.Hold { // an expectation came true, or a hold broke
			return true, kept, why
		}
		if b.overdue(step, true) {
			return true, b.x.Hold, cmp.Or(why, b.x.String())
		}
		return false, false, ""
	}
	if b.overdue(step, false) {
		return true, b.x.Hold, b.x.String()
	}
	return false, false, ""
}

func subjectOf(state map[string]any) string {
	s, _ := state["subject"].(string)
	return s
}

// owe stakes an expectation of the chosen reflex: a forecast for the state it
// names, or a bet owed by a deadline, one per claim and subject.
func (a *agent) owe(reflex string, x *expectation, state map[string]any, line []byte, acts []json.RawMessage) {
	a.oweFrame(reflex, x, &frame{m: state}, line, acts)
}

func (a *agent) oweFrame(reflex string, x *expectation, f *frame, line []byte, acts []json.RawMessage) {
	subject := x.subjectFrame(f)
	var key owedKey
	if x.At == 0 {
		key = owedKey{reflex, subject, x.Hold, x.String()}
		if a.owed[key] != nil {
			return
		}
	}
	dt := a.tick()
	if dt <= 0 {
		dt = 1
	}
	b := bet{reflex: reflex, subject: subject, x: x, made: a.step, state: a.decide.keep(line), snap: x.snapshotFrame(f), horizonSec: x.timeframeSec(dt),
		seen: line, acts: acts, at: time.Now()}
	if a.enforcing() {
		b.credit = a.tissue.capture(reflex)
	}
	if r := a.reflex(reflex); r.probing {
		b.probe = r.trial
	}
	holds, _ := x.settleFrame(f, b.snap)
	b.held = (x.At > 0 || !x.Hold) && subject == f.subject() && holds && (x.By == 0 || x.evidentFrame(f))
	if x.At > 0 {
		dueStep := a.step + x.At
		bets := a.due[dueStep]
		if bets == nil && len(a.betSlicePool) > 0 {
			last := len(a.betSlicePool) - 1
			bets = a.betSlicePool[last]
			a.betSlicePool = a.betSlicePool[:last]
		}
		a.due[dueStep] = append(bets, b)
		a.reflex(reflex).forecasts++
		return
	}
	b.due = x.deadline(a.step)
	a.owed[key] = &b
}

// deadline is when a bet owed from step falls due.
func (x *expectation) deadline(step int) deadline {
	switch {
	case x.By > 0:
		return byStep(step + x.By)
	case x.within.steps > 0:
		return byStep(step + x.within.steps)
	case x.within.dur > 0:
		return byTime(time.Now().Add(x.within.dur))
	}
	return byStep(step + 1)
}

func (a *agent) resumeForecasts(subject string) {
	if bets := a.parked[subject]; len(bets) > 0 {
		// Preserve the original deadline queue order. Bets due now precede
		// older deferred batches. Keep placement order within each deadline.
		for len(bets) > 0 {
			i := len(bets) - 1
			due := bets[i].made + bets[i].x.At
			for i > 0 && bets[i-1].made+bets[i-1].x.At == due {
				i--
			}
			a.due[a.step] = append(a.due[a.step], bets[i:]...)
			bets = bets[:i]
		}
		delete(a.parked, subject)
	}
	for _, sub := range a.expire[a.step] {
		bets := a.parked[sub]
		i := 0
		for i < len(bets) && bets[i].expires <= a.step {
			a.reflex(bets[i].reflex).forecasts--
			a.score(bets[i].reflex).Void++
			bets[i] = bet{}
			i++
		}
		if i == len(bets) {
			delete(a.parked, sub)
		} else {
			a.parked[sub] = bets[i:]
		}
	}
	delete(a.expire, a.step)
}
