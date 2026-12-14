//go:build embody_field

package main

import (
	"encoding/json"
	"fmt"
	"hash/fnv"
	"maps"
	"math"
	"math/rand"
	"slices"
	"strconv"
	"strings"

	"github.com/wouterbeets/embody/resident"
)

// fieldConfig is the operator configuration for optional cross-reflex learning.
type fieldConfig struct {
	Inputs    map[string]float64 `json:"inputs"`
	Outputs   map[string]float64 `json:"outputs"`
	Persist   bool               `json:"persist"`
	EvoEvery  int                `json:"evo_every"`
	Enabled   bool               `json:"enabled"`
	Cut       bool               `json:"cut"`
	Dim       int                `json:"dim"`
	Lambda    float64            `json:"lambda"`
	Sigma     float64            `json:"sigma"`
	Fuzz      float64            `json:"fuzz"`
	MaxWant   float64            `json:"max_want"`
	MaxIn     float64            `json:"max_in"`
	MaxOut    float64            `json:"max_out"`
	LearnRate float64            `json:"learn_rate"`
	EvoSteps  int                `json:"evo_steps"`
	Seed      int64              `json:"seed"`
}

// Set defaults before JSON decoding. Explicit zeros disable individual channels.
func defaultFieldConfig() fieldConfig {
	return fieldConfig{Dim: 4, Lambda: 1, Fuzz: 0.03, MaxWant: 0.35, MaxIn: 0.15, MaxOut: 0.25, LearnRate: 0.08, Seed: 42, EvoEvery: 8}
}

func (c fieldConfig) validate() error {
	if c.Dim < 1 || c.Dim > 16 || c.Lambda <= 0 || c.Sigma < 0 || c.EvoSteps < 0 || c.EvoSteps > 64 || c.EvoEvery < 1 {
		return fmt.Errorf("invalid field geometry or evolution settings")
	}
	return c.validateChannels()
}
func (c fieldConfig) validateChannels() error {
	for k, v := range map[string]float64{"max_in": c.MaxIn, "max_out": c.MaxOut, "max_want": c.MaxWant, "fuzz": c.Fuzz, "learn_rate": c.LearnRate} {
		if v < 0 || v > 1 {
			return fmt.Errorf("field.%s must be in [0,1]", k)
		}
	}
	for _, paths := range []map[string]float64{c.Inputs, c.Outputs} {
		for path, scale := range paths {
			if path == "" || scale <= 0 {
				return fmt.Errorf("field channel %q needs a name and a positive scale", path)
			}
		}
	}
	return nil
}

// Store the exact perturbations and features of a choice, independent of
// the number of subject changes or intervening proposals before settlement.
type perturbation struct {
	mem   *membrane
	noise float64
}
type fieldCredit struct {
	features []float64
	want     bool
	changes  []perturbation
}
type membrane struct{ weights []float64 }

func (c *bioCell) perturbAt(mems []*membrane, channels map[string]*membrane, idx int, key string, value, limit, noise float64) float64 {
	m := mems[idx]
	if m == nil {
		m = channels[key]
		if m == nil {
			m = &membrane{weights: make([]float64, len(c.features))}
			channels[key] = m
		}
		mems[idx] = m
	}
	c.changes = append(c.changes, perturbation{m, noise})
	return value * (1 + limit*math.Tanh(dot(m.weights, c.features)+noise))
}

// senderParams govern how a cell hums into the gap field and tunes resonance.
type senderParams struct {
	Recur    float64   `json:"recur"`
	Omega    float64   `json:"omega"`
	Couple   float64   `json:"couple"`
	Sigma    float64   `json:"sigma"`
	Sense    []float64 `json:"sense"`
	Surprise []float64 `json:"surprise"`
}

func cloneSender(p senderParams) senderParams {
	return senderParams{
		Recur:    p.Recur,
		Omega:    p.Omega,
		Couple:   p.Couple,
		Sigma:    p.Sigma,
		Sense:    slices.Clone(p.Sense),
		Surprise: slices.Clone(p.Surprise),
	}
}

type bioCell struct {
	name      string
	slot      string
	pos       []float64
	prevHum   []float64
	nextHum   []float64
	prevAmp   float64
	nextAmp   float64
	prevReach float64
	prevTrust float64
	acute     float64
	avgReward float64
	withdrawn bool

	field         []float64
	fieldW        float64
	fieldSurprise float64

	lastSens float64
	lastWant float64

	send     senderParams
	wWant    []float64
	features []float64
	changes  []perturbation
	sampled  bool
	seed     uint64
	bWant    float64

	inMem   map[string]*membrane
	outMem  map[string]*membrane
	inMems  []*membrane
	outMems []*membrane
	ringBuf []cellTrace
}

type cellTrace struct {
	sens, acute, target float64
	prev, field         []float64
	prevBuf, fieldBuf   [16]float64
	active, connected   bool
}

type traceFrame struct {
	cells map[string]cellTrace
}

type tissueStats struct {
	Ticks        int
	EvoTrials    int
	EvoAccepted  int
	MeanAmp      float64
	MeanCoupling float64
}

type inPathSpec struct {
	key   string
	root  string
	parts []string
	steps []resident.PathStep
	scale float64
	hash  uint64
}

type outPathSpec struct {
	key  string
	root string
	idx  int // >= 0 if dotted array path like "u.0"
	amp  float64
	hash uint64
}

func fnv64aStr(s string) uint64 {
	h := fnv.New64a()
	_, _ = h.Write([]byte(s))
	return h.Sum64()
}

// tissue is the Right Hemisphere: an anonymous bioelectric gap field with
// membrane-only modulation and between-tick harmony evolution.
type tissue struct {
	inputPaths, outputPaths []string
	inSpecs                 []inPathSpec
	outSpecs                []outPathSpec
	hasArrayOut             bool
	wantHash                uint64
	cfg                     fieldConfig
	rng                     *rand.Rand
	cells                   map[string]*bioCell
	order                   []string
	ordered                 []*bioCell
	ring                    []traceFrame
	ringCap                 int
	evoCursor               int
	stats                   tissueStats
	actDoc                  resident.State
}

func newTissue(cfg fieldConfig, g map[string]*edge) *tissue {
	if cfg.Dim == 0 {
		cfg.Dim = 4
	}
	if cfg.Lambda == 0 {
		cfg.Lambda = 1
	}
	if cfg.EvoEvery == 0 {
		cfg.EvoEvery = 1
	}
	inPaths := slices.Sorted(maps.Keys(cfg.Inputs))
	outPaths := slices.Sorted(maps.Keys(cfg.Outputs))
	inSpecs := make([]inPathSpec, len(inPaths))
	for i, k := range inPaths {
		parts := strings.Split(k, ".")
		inSpecs[i] = inPathSpec{
			key:   k,
			root:  parts[0],
			parts: parts,
			steps: resident.CompilePath(k),
			scale: cfg.Inputs[k],
			hash:  fnv64aStr("in/" + k),
		}
	}
	outSpecs := make([]outPathSpec, len(outPaths))
	hasArrayOut := false
	for i, k := range outPaths {
		root, rest, hasDot := strings.Cut(k, ".")
		idx := -1
		if hasDot {
			if j, err := strconv.Atoi(rest); err == nil && j >= 0 {
				idx = j
				hasArrayOut = true
			}
		}
		outSpecs[i] = outPathSpec{
			key:  k,
			root: root,
			idx:  idx,
			amp:  cfg.Outputs[k],
			hash: fnv64aStr("out/" + k),
		}
	}
	t := &tissue{
		cfg:         cfg,
		inputPaths:  inPaths,
		outputPaths: outPaths,
		inSpecs:     inSpecs,
		outSpecs:    outSpecs,
		hasArrayOut: hasArrayOut,
		wantHash:    fnv64aStr("want"),
		rng:         rand.New(rand.NewSource(cfg.Seed)), //nolint:gosec // deterministic simulation rng, not cryptographic
		cells:       map[string]*bioCell{},
		ringCap:     64,
	}
	t.syncGraph(g)
	return t
}

func (t *tissue) clearRing() {
	t.ring = nil
	for _, c := range t.cells {
		c.ringBuf = c.ringBuf[:0]
	}
}

func (t *tissue) active() bool { return t != nil && t.cfg.Enabled }

func (t *tissue) featDim() int { return t.cfg.Dim + 2 }

// syncGraph reconciles cells with the installed graph while preserving the
// learned hums and membrane weights of surviving cells across mind installs.
func (t *tissue) syncGraph(g map[string]*edge) {
	if !t.active() {
		return
	}
	keep := map[string]bool{}
	for _, name := range slices.Sorted(maps.Keys(g)) {
		e := g[name]
		if e.sense || e.on != "" {
			continue
		}
		keep[name] = true
		if c := t.cells[name]; c != nil {
			c.pos = slices.Clone(e.pos)
			c.slot = e.slot()
			continue
		}
		t.cells[name] = t.newCell(name, e.slot(), e.pos)
	}
	for name := range t.cells {
		if !keep[name] {
			delete(t.cells, name)
		}
	}
	t.order = slices.Sorted(maps.Keys(t.cells))
	t.ordered = make([]*bioCell, len(t.order))
	for i, name := range t.order {
		t.ordered[i] = t.cells[name]
	}
}

func (t *tissue) newCell(name, slot string, pos []float64) *bioCell {
	h := fnv.New64a()
	_, _ = h.Write([]byte(name))
	seed := h.Sum64() ^ uint64(t.cfg.Seed)
	rng := rand.New(rand.NewSource(int64(seed))) // deterministic cell initialization
	d, fdim := t.cfg.Dim, t.featDim()
	hum := make([]float64, d)
	ws := make([]float64, d)
	wu := make([]float64, d)
	for i := range d {
		hum[i] = rng.NormFloat64() * 0.25
		ws[i] = rng.NormFloat64() * 0.4
		wu[i] = rng.NormFloat64() * 0.6
	}
	return &bioCell{
		name:      name,
		slot:      slot,
		pos:       slices.Clone(pos),
		prevHum:   hum,
		nextHum:   make([]float64, d),
		prevAmp:   0.03,
		nextAmp:   0.03,
		prevReach: t.cfg.Lambda,
		prevTrust: 0.9,
		field:     make([]float64, d),

		send: senderParams{
			Recur:    0.65,
			Omega:    0.15 + 0.1*rng.NormFloat64(),
			Couple:   0.25,
			Sigma:    t.cfg.Sigma,
			Sense:    ws,
			Surprise: wu,
		},
		wWant:    make([]float64, fdim),
		seed:     seed,
		features: make([]float64, fdim),
		inMem:    map[string]*membrane{},
		outMem:   map[string]*membrane{},
		inMems:   make([]*membrane, len(t.inSpecs)),
		outMems:  make([]*membrane, len(t.outSpecs)),
	}
}

// beginTick freezes the t-1 hum snapshot and computes every cell's local
// proximity-and-resonance neighborhood field before any reflex runs.
func (t *tissue) beginTick(trustFn func(string) float64, withdrawnFn func(string) bool) {
	if !t.active() {
		return
	}
	for _, c := range t.ordered {
		c.withdrawn = withdrawnFn(c.name)
		c.prevTrust = 0
		if !c.withdrawn {
			c.prevTrust = clampVal(trustFn(c.name), 0, 1)
		}
		c.prevReach = t.cfg.Lambda * (1 + 1.5*c.acute)
		c.lastSens, c.lastWant, c.sampled = 0, 0, false
		c.changes = c.changes[:0]
		clear(c.field)
		c.fieldW, c.fieldSurprise = 0, 0
	}
	if !t.cfg.Cut {
		t.computeFields()
	}
	var sumW, sumAmp float64
	d := t.cfg.Dim
	for _, c := range t.ordered {
		if !t.cfg.Cut && c.fieldW > 0 {
			inv := 1 / (1 + c.fieldW)
			for k := range d {
				c.field[k] *= inv
			}
			c.fieldSurprise *= inv
		}
		copy(c.features, c.field)
		c.features[d] = math.Tanh(c.fieldSurprise)
		c.features[d+1] = 1
		sumW += c.fieldW
		sumAmp += c.prevAmp
	}
	if n := float64(len(t.ordered)); n > 0 {
		t.stats.MeanCoupling = sumW / n
		t.stats.MeanAmp = sumAmp / n
	}
}

func (t *tissue) computeFields() {
	d := t.cfg.Dim
	cells := t.ordered
	n := len(cells)
	for i := range n {
		a := cells[i]
		if a.prevTrust <= 0 {
			continue
		}
		for j := i + 1; j < n; j++ {
			b := cells[j]
			if b.prevTrust <= 0 || (a.slot != "world" && b.slot == a.slot) {
				continue
			}
			t.accumulatePair(a, b, d)
		}
	}
}

func (t *tissue) accumulatePair(a, b *bioCell, d int) {
	if a.prevAmp <= 0 && b.prevAmp <= 0 {
		return
	}
	reach := max(a.prevReach, b.prevReach)
	dist2 := sqDist(a.pos, b.pos)
	kSpace := math.Exp(-dist2 / (2 * reach * reach))
	sigA, sigB := max(a.send.Sigma, 0), max(b.send.Sigma, 0)
	kResA, kResB := 1.0, 1.0
	if sigA > 0 || sigB > 0 {
		hDist2 := sqDist(a.prevHum, b.prevHum)
		if sigA > 0 {
			kResA = math.Exp(-hDist2 / (2 * sigA * sigA))
		}
		if sigB == sigA {
			kResB = kResA
		} else if sigB > 0 {
			kResB = math.Exp(-hDist2 / (2 * sigB * sigB))
		}
	}
	trustAB := a.prevTrust * b.prevTrust * kSpace
	if b.prevAmp > 0 {
		if w := trustAB * b.prevAmp * kResA; w > 1e-9 {
			a.fieldW += w
			a.fieldSurprise += w * b.acute
			for k := range d {
				a.field[k] += w * b.prevHum[k]
			}
		}
	}
	if a.prevAmp > 0 {
		if w := trustAB * a.prevAmp * kResB; w > 1e-9 {
			b.fieldW += w
			b.fieldSurprise += w * a.acute
			for k := range d {
				b.field[k] += w * a.prevHum[k]
			}
		}
	}
}

func (t *tissue) pairWeight(a, b *bioCell) float64 {
	if a.prevTrust <= 0 || b.prevTrust <= 0 || b.prevAmp <= 0 {
		return 0
	}
	reach := max(a.prevReach, b.prevReach)
	dist2 := sqDist(a.pos, b.pos)
	kSpace := math.Exp(-dist2 / (2 * reach * reach))
	kRes := 1.0
	if sig := max(a.send.Sigma, 0); sig > 0 {
		kRes = math.Exp(-sqDist(a.prevHum, b.prevHum) / (2 * sig * sig))
	}
	return a.prevTrust * b.prevTrust * b.prevAmp * kSpace * kRes
}

// Counter-based noise keeps channels paired across cuts, missing observations,
// changes in proposal order, and different numbers of evolution trials.
func (t *tissue) noiseHash(c *bioCell, chHash uint64) float64 {
	if t.cfg.Fuzz == 0 {
		return 0
	}
	x := c.seed ^ chHash ^ uint64(t.stats.Ticks)*0x9e3779b97f4a7c15
	x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9
	x = (x ^ (x >> 27)) * 0x94d049bb133111eb
	x ^= x >> 31
	// Box-Muller on two disjoint halves of the mixed word. Rare large draws
	// allow a continuous policy to discover a distant success threshold.
	u := (float64(uint32(x)) + 0.5) * 0x1p-32
	v := float64(x>>32) * 0x1p-32
	return t.cfg.Fuzz * math.Sqrt(-2*math.Log(u)) * math.Cos(2*math.Pi*v)
}

// replaceNumber copies only the ancestors of a known numeric path.
func replaceNumber(v any, path []string, n float64) any {
	if len(path) == 0 {
		return n
	}
	switch x := v.(type) {
	case map[string]any:
		out := maps.Clone(x)
		out[path[0]] = replaceNumber(x[path[0]], path[1:], n)
		return out
	case []any:
		i, _ := strconv.Atoi(path[0])
		out := slices.Clone(x)
		out[i] = replaceNumber(x[i], path[1:], n)
		return out
	}
	return v
}

func (t *tissue) modulateInput(name string, state map[string]any, line []byte, isSHM bool) (map[string]any, []byte) {
	if !t.active() {
		return state, line
	}
	c := t.cells[name]
	if c == nil || c.withdrawn {
		return state, line
	}
	c.sampled = true
	mod, changed := t.adjustInputs(c, state)
	if !changed || isSHM {
		return mod, line
	}
	b, err := json.Marshal(mod)
	if err != nil {
		return state, line
	}
	return mod, b
}

func (t *tissue) modulateWant(name string, want float64) float64 {
	if !t.active() {
		return want
	}
	c := t.cells[name]
	if c == nil || c.withdrawn {
		return want
	}
	c.sampled = true
	c.lastWant = want
	if t.cfg.MaxWant == 0 || want <= 0 {
		return want
	}
	dw := t.cfg.MaxWant * math.Tanh(c.bWant+dot(c.wWant, c.features)+t.noiseHash(c, t.wantHash))
	c.lastWant = clampVal(want+dw, 0.001, 1)
	return c.lastWant
}

// Only operator-declared continuous outputs are eligible. RawMessage keeps
// unrelated integer IDs lossless. u.0 denotes either a flat key or an array item.
func (t *tissue) modulateActs(name string, acts []json.RawMessage) []json.RawMessage {
	if !t.active() || t.cfg.MaxOut == 0 || len(acts) == 0 || len(t.outputPaths) == 0 {
		return acts
	}
	c := t.cells[name]
	if c == nil || c.withdrawn {
		return acts
	}
	out := slices.Clone(acts)
	for i, raw := range acts {
		out[i] = t.adjustAct(c, raw)
	}
	return out
}

// snapshot returns operator-side diagnostics of the Right Hemisphere.
func (t *tissue) snapshot() map[string]any {
	if !t.active() {
		return nil
	}
	cells := make(map[string]any, len(t.order))
	for _, name := range t.order {
		c := t.cells[name]
		cells[name] = map[string]any{
			"slot":      c.slot,
			"b_want":    math.Round(c.bWant*1000) / 1000,
			"w_want_l2": math.Round(math.Sqrt(dot(c.wWant, c.wWant))*1000) / 1000,
			"in_keys":   len(c.inMem),
			"out_keys":  len(c.outMem),
			"amp":       math.Round(c.prevAmp*1000) / 1000,
		}
	}
	return map[string]any{
		"cut":           t.cfg.Cut,
		"ticks":         t.stats.Ticks,
		"evo_trials":    t.stats.EvoTrials,
		"evo_accepted":  t.stats.EvoAccepted,
		"mean_amp":      math.Round(t.stats.MeanAmp*1000) / 1000,
		"mean_coupling": math.Round(t.stats.MeanCoupling*1000) / 1000,
		"cells":         cells,
	}
}

func (t *tissue) capture(name string) *fieldCredit {
	if !t.active() || t.cfg.LearnRate == 0 {
		return nil
	}
	c := t.cells[name]
	if c == nil || !c.sampled {
		return nil
	}
	return &fieldCredit{features: slices.Clone(c.features), want: c.lastWant > 0 && t.cfg.MaxWant > 0, changes: slices.Clone(c.changes)}
}

func (t *tissue) reinforce(name string, credit *fieldCredit, kept bool, bits float64) {
	if !t.active() {
		return
	}
	c := t.cells[name]
	if c == nil {
		return
	}
	reward := 0.25
	if kept {
		c.acute *= 0.2
	} else {
		reward = -clampVal(bits, 0.5, 4)
		c.acute = min(c.acute-0.6*reward, 3)
	}
	if credit == nil {
		return
	}
	adv := reward - c.avgReward
	c.avgReward += 0.1 * adv
	if credit.want {
		step := t.cfg.LearnRate * reward
		c.bWant = clampVal(0.998*c.bWant+0.25*step, -1.2, 1.2)
		for i, f := range credit.features[:len(credit.features)-1] {
			c.wWant[i] = clampVal(0.998*c.wWant[i]+step*f, -3, 3)
		}
	}
	for _, change := range credit.changes {
		weights := change.mem.weights
		for i, f := range credit.features {
			weights[i] = clampVal(0.998*weights[i]+t.cfg.LearnRate*adv*change.noise*f, -3, 3)
		}
	}
}

// Replay is optional. Record pre-transition inputs so the first frame is
// consumed exactly once, including when the window rolls over.
func (t *tissue) endTick() {
	if !t.active() {
		return
	}
	t.stats.Ticks++
	record := t.cfg.EvoSteps > 0 && len(t.ordered) > 1
	var frame traceFrame
	recycled := false
	if record {
		if len(t.ring) == t.ringCap {
			frame = t.ring[0]
			copy(t.ring, t.ring[1:])
			recycled = true
		} else {
			frame.cells = make(map[string]cellTrace, len(t.ordered))
		}
	}
	d := t.cfg.Dim
	for _, c := range t.ordered {
		if record {
			var prev, field []float64
			if recycled {
				old := frame.cells[c.name]
				prev, field = old.prev, old.field
			}
			if len(prev) != d {
				prev = make([]float64, d)
			}
			if len(field) != d {
				field = make([]float64, d)
			}
			copy(prev, c.prevHum)
			copy(field, c.field)
			ct := cellTrace{
				sens:      c.lastSens,
				acute:     c.acute,
				prev:      prev,
				field:     field,
				active:    c.sampled && !c.withdrawn,
				connected: c.fieldW > 0,
				target:    math.Tanh(c.fieldSurprise),
			}
			copy(ct.prevBuf[:d], c.prevHum)
			copy(ct.fieldBuf[:d], c.field)
			frame.cells[c.name] = ct
			if len(c.ringBuf) < t.ringCap {
				c.ringBuf = append(c.ringBuf, ct)
			} else {
				copy(c.ringBuf, c.ringBuf[1:])
				c.ringBuf[len(c.ringBuf)-1] = ct
			}
		}
		t.stepHum(c)
		c.prevHum, c.nextHum = c.nextHum, c.prevHum
		c.prevAmp = c.nextAmp
		if !c.sampled {
			c.prevAmp = 0
		}
		c.acute *= 0.55
	}
	if record {
		if len(t.ring) < t.ringCap {
			t.ring = append(t.ring, frame)
		} else {
			t.ring[len(t.ring)-1] = frame
		}
		if len(t.ring) >= 8 && t.stats.Ticks%t.cfg.EvoEvery == 0 {
			t.evolveHarmony()
		}
	}
}

func (t *tissue) stepHum(c *bioCell) {
	computeNextHum(c.nextHum, c.prevHum, c.field, c.lastSens, c.acute, c.send)
	c.nextAmp = min(0.03+1.2*c.acute, 2)
	if c.withdrawn {
		c.nextAmp = 0
	}
}

func computeNextHum(dst, prev, field []float64, sens, acute float64, p senderParams) {
	copy(dst, prev)
	if len(prev) >= 2 {
		sn, cs := math.Sincos(p.Omega)
		dst[0], dst[1] = cs*prev[0]-sn*prev[1], sn*prev[0]+cs*prev[1]
	}
	sv, av := math.Tanh(sens), math.Tanh(acute)
	for k, x := range dst {
		dst[k] = math.Tanh(p.Recur*x + p.Sense[k]*sv + p.Surprise[k]*av + p.Couple*field[k])
	}
}

// One sender per scheduled tick. Trials are synchronous and bounded.
func (t *tissue) evolveHarmony() {
	c := t.ordered[t.evoCursor%len(t.ordered)]
	t.evoCursor++
	baseScore := t.harmonyScoreCell(c, c.send)
	best := c.send
	bestScore := baseScore
	d := len(c.send.Sense)
	var senseBuf, surpBuf [16]float64
	cand := senderParams{Sense: senseBuf[:d], Surprise: surpBuf[:d]}
	for range t.cfg.EvoSteps {
		t.stats.EvoTrials++
		t.mutateSenderInto(&cand, c.send)
		if sc := t.harmonyScoreCell(c, cand); sc > bestScore+1e-6 {
			best, bestScore = cloneSender(cand), sc
		}
	}
	if bestScore > baseScore+1e-6 {
		c.send = best
		t.stats.EvoAccepted++
	}
}

func (t *tissue) mutateSenderInto(dst *senderParams, p senderParams) {
	dst.Recur = clampVal(p.Recur+0.08*t.rng.NormFloat64(), 0.2, 0.92)
	dst.Omega = clampVal(p.Omega+0.12*t.rng.NormFloat64(), -1.5, 1.5)
	dst.Couple = clampVal(p.Couple+0.08*t.rng.NormFloat64(), -0.8, 0.8)
	dst.Sigma = p.Sigma
	for i := range p.Sense {
		dst.Sense[i] = clampVal(p.Sense[i]+0.15*t.rng.NormFloat64(), -2.0, 2.0)
		dst.Surprise[i] = clampVal(p.Surprise[i]+0.15*t.rng.NormFloat64(), -2.0, 2.0)
	}
}

// Score the first sender coordinate as a prediction of the next measured
// neighborhood surprise. The target uses recorded physical neighbors and is
// fixed across trials. This is a proxy, evaluated separately from task utility.
func (t *tissue) harmonyScore(name string, p senderParams) float64 {
	return t.harmonyScoreCell(t.cells[name], p)
}

func (t *tissue) harmonyScoreCell(c *bioCell, p senderParams) float64 {
	ring := c.ringBuf
	if len(ring) < 2 {
		return 0
	}
	d := t.cfg.Dim
	var humBuf, nextBuf [16]float64
	hum, next := humBuf[:d], nextBuf[:d]
	copy(hum, ring[0].prevBuf[:d])
	var loss float64
	var count int
	for i := 0; i+1 < len(ring); i++ {
		cur, following := &ring[i], &ring[i+1]
		computeNextHum(next, hum, cur.fieldBuf[:d], cur.sens, cur.acute, p)
		hum, next = next, hum
		if !cur.active || !following.connected {
			continue
		}
		delta := hum[0] - following.target
		loss += delta * delta
		count++
	}
	return -loss / float64(max(1, count))
}

func dot(a, b []float64) float64 {
	var s float64
	for i := range min(len(a), len(b)) {
		s += a[i] * b[i]
	}
	return s
}

func sqDist(a, b []float64) float64 {
	n := max(len(a), len(b))
	var s float64
	for i := range n {
		var da, db float64
		if i < len(a) {
			da = a[i]
		}
		if i < len(b) {
			db = b[i]
		}
		d := da - db
		s += d * d
	}
	return s
}

func clampVal(v, lo, hi float64) float64 {
	return min(max(v, lo), hi)
}

func (t *tissue) adjustInputs(c *bioCell, state map[string]any) (map[string]any, bool) {
	mod := state
	var sum float64
	count := 0
	changed := false
	var clonedArrRoot string
	var clonedArr []any
	for i := range t.inSpecs {
		sp := &t.inSpecs[i]
		v, ok := lookupInputSpec(state, sp)
		if !ok {
			continue
		}
		if _, isBool := v.(bool); isBool {
			continue
		}
		n, nok := resident.Number(v)
		if !nok {
			continue
		}
		sum += math.Tanh(n / sp.scale)
		count++
		if n == 0 || t.cfg.MaxIn == 0 {
			continue
		}
		adjusted := c.perturbAt(c.inMems, c.inMem, i, sp.key, n, t.cfg.MaxIn, t.noiseHash(c, sp.hash))
		if adjusted == n || math.IsInf(adjusted, 0) {
			continue
		}
		if !changed {
			mod = maps.Clone(state)
			changed = true
		}
		if len(sp.steps) == 1 {
			mod[sp.root] = adjusted
			continue
		}
		if len(sp.steps) == 2 && sp.steps[1].Idx >= 0 {
			if sp.root == clonedArrRoot {
				clonedArr[sp.steps[1].Idx] = adjusted
				continue
			}
			if arr, isArr := mod[sp.root].([]any); isArr && sp.steps[1].Idx < len(arr) {
				clonedArr = slices.Clone(arr)
				clonedArr[sp.steps[1].Idx] = adjusted
				mod[sp.root] = clonedArr
				clonedArrRoot = sp.root
				continue
			}
		}
		mod[sp.root] = replaceNumber(mod[sp.root], sp.parts[1:], adjusted)
	}
	if count > 0 {
		c.lastSens = sum / float64(count)
	}
	return mod, changed
}

func lookupInputSpec(state map[string]any, sp *inPathSpec) (any, bool) {
	if len(sp.steps) == 1 {
		v, ok := state[sp.root]
		return v, ok
	}
	if len(sp.steps) == 2 {
		v, ok := state[sp.root]
		if !ok {
			return nil, false
		}
		if sp.steps[1].Idx >= 0 {
			if arr, isArr := v.([]any); isArr && sp.steps[1].Idx < len(arr) {
				return arr[sp.steps[1].Idx], true
			}
			return nil, false
		}
		if m, isMap := v.(map[string]any); isMap {
			val, found := m[sp.steps[1].Key]
			return val, found
		}
		return nil, false
	}
	return resident.Lookup(state, sp.parts)
}

func (t *tissue) adjustAct(c *bioCell, raw json.RawMessage) json.RawMessage {
	if !t.hasArrayOut && len(t.outSpecs) == 1 {
		if out, handled := t.adjustSingleFlatAct(c, raw, &t.outSpecs[0], 0); handled {
			return out
		}
	}
	var obj map[string]json.RawMessage
	if json.Unmarshal(raw, &obj) != nil {
		return raw
	}
	arrays := map[string][]json.RawMessage{}
	changed := false
	for i := range t.outSpecs {
		sp := &t.outSpecs[i]
		if v, ok := obj[sp.key]; ok {
			if b := t.adjustValueSpec(c, i, sp, v); b != nil {
				obj[sp.key] = b
				changed = true
			}
			continue
		}
		if sp.idx < 0 {
			continue
		}
		items, ok := arrays[sp.root]
		if !ok {
			_ = json.Unmarshal(obj[sp.root], &items)
			arrays[sp.root] = items
		}
		if sp.idx < len(items) {
			if b := t.adjustValueSpec(c, i, sp, items[sp.idx]); b != nil {
				items[sp.idx] = b
				changed = true
			}
		}
	}
	if !changed {
		return raw
	}
	encodeArrays(obj, arrays)
	out, _ := json.Marshal(obj)
	return out
}

// adjustSingleFlatAct patches a single top-level numeric output directly in raw JSON.
func (t *tissue) adjustSingleFlatAct(c *bioCell, raw json.RawMessage, sp *outPathSpec, idx int) (json.RawMessage, bool) {
	if t.actDoc.Parse(raw) != nil {
		return raw, true
	}
	v, ok := t.actDoc.LookupKey(sp.key)
	if !ok || v.Kind != resident.ValNum || v.Num == 0 {
		return raw, true
	}
	val := clampVal(c.perturbAt(c.outMems, c.outMem, idx, sp.key, v.Num, t.cfg.MaxOut, t.noiseHash(c, sp.hash)), -sp.amp, sp.amp)
	if val == v.Num {
		return raw, true
	}
	// Find exact byte range of the value in simple flat JSON object {"u":1}.
	start, end, found := findTopLevelFieldValue(raw, sp.key)
	if !found {
		return nil, false
	}
	var numBuf [32]byte
	nb := strconv.AppendFloat(numBuf[:0], val, 'g', -1, 64)
	out := make([]byte, 0, len(raw)-(end-start)+len(nb))
	out = append(out, raw[:start]...)
	out = append(out, nb...)
	out = append(out, raw[end:]...)
	return out, true
}

func findTopLevelFieldValue(raw []byte, key string) (int, int, bool) {
	i := 0
	for i < len(raw) && (raw[i] == ' ' || raw[i] == '\t' || raw[i] == '\n' || raw[i] == '\r') {
		i++
	}
	if i >= len(raw) || raw[i] != '{' {
		return 0, 0, false
	}
	i++
	depth := 0
	for i < len(raw) {
		for i < len(raw) && (raw[i] == ' ' || raw[i] == '\t' || raw[i] == '\n' || raw[i] == '\r' || raw[i] == ',') {
			i++
		}
		if i >= len(raw) || raw[i] == '}' {
			return 0, 0, false
		}
		if raw[i] != '"' {
			return 0, 0, false
		}
		ks := i + 1
		i++
		for i < len(raw) && raw[i] != '"' {
			if raw[i] == '\\' {
				return 0, 0, false
			}
			i++
		}
		if i >= len(raw) {
			return 0, 0, false
		}
		k := raw[ks:i]
		i++ // '"'
		for i < len(raw) && (raw[i] == ' ' || raw[i] == '\t' || raw[i] == '\n' || raw[i] == '\r') {
			i++
		}
		if i >= len(raw) || raw[i] != ':' {
			return 0, 0, false
		}
		i++
		for i < len(raw) && (raw[i] == ' ' || raw[i] == '\t' || raw[i] == '\n' || raw[i] == '\r') {
			i++
		}
		vs := i
		for i < len(raw) {
			c := raw[i]
			if c == '"' {
				i++
				for i < len(raw) && raw[i] != '"' {
					if raw[i] == '\\' {
						i++
					}
					i++
				}
				i++
				continue
			}
			if c == '{' || c == '[' {
				depth++
			} else if c == '}' || c == ']' {
				if depth == 0 {
					break
				}
				depth--
			} else if c == ',' && depth == 0 {
				break
			}
			i++
		}
		ve := i
		for ve > vs && (raw[ve-1] == ' ' || raw[ve-1] == '\t' || raw[ve-1] == '\n' || raw[ve-1] == '\r') {
			ve--
		}
		if len(k) == len(key) && string(k) == key {
			return vs, ve, true
		}
	}
	return 0, 0, false
}

func (t *tissue) adjustValueSpec(c *bioCell, idx int, sp *outPathSpec, v json.RawMessage) json.RawMessage {
	var n float64
	if json.Unmarshal(v, &n) != nil || n == 0 {
		return nil
	}
	val := clampVal(c.perturbAt(c.outMems, c.outMem, idx, sp.key, n, t.cfg.MaxOut, t.noiseHash(c, sp.hash)), -sp.amp, sp.amp)
	if val == n {
		return nil
	}
	return strconv.AppendFloat(nil, val, 'g', -1, 64)
}

func encodeArrays(obj map[string]json.RawMessage, arrays map[string][]json.RawMessage) {
	for k, x := range arrays {
		if x != nil {
			obj[k], _ = json.Marshal(x)
		}
	}
}

func (t *tissue) swap(names []string, g map[string]*edge) {
	if t.active() && len(names) > 0 {
		for _, name := range names {
			delete(t.cells, name)
		}
		t.clearRing()
	}
	t.syncGraph(g)
}
