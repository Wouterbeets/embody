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

func (c *bioCell) perturb(channels map[string]*membrane, key string, value, limit float64, noise float64) float64 {
	m := channels[key]
	if m == nil {
		m = &membrane{weights: make([]float64, len(c.features))}
		channels[key] = m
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

	inMem  map[string]*membrane
	outMem map[string]*membrane
}

type cellTrace struct {
	sens, acute, target float64
	prev, field         []float64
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

// tissue is the Right Hemisphere: an anonymous bioelectric gap field with
// membrane-only modulation and between-tick harmony evolution.
type tissue struct {
	inputPaths, outputPaths []string
	cfg                     fieldConfig
	rng                     *rand.Rand
	cells                   map[string]*bioCell
	order                   []string
	ring                    []traceFrame
	ringCap                 int
	evoCursor               int
	stats                   tissueStats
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
	t := &tissue{
		cfg:         cfg,
		inputPaths:  slices.Sorted(maps.Keys(cfg.Inputs)),
		outputPaths: slices.Sorted(maps.Keys(cfg.Outputs)),
		rng:         rand.New(rand.NewSource(cfg.Seed)), //nolint:gosec // deterministic simulation rng, not cryptographic
		cells:       map[string]*bioCell{},
		ringCap:     64,
	}
	t.syncGraph(g)
	return t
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
		if e.sense || e.on != "" || e.isTree {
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
	}
}

// beginTick freezes the t-1 hum snapshot and computes every cell's local
// proximity-and-resonance neighborhood field before any reflex runs.
func (t *tissue) beginTick(trustFn func(string) float64, withdrawnFn func(string) bool) {
	if !t.active() {
		return
	}
	for _, name := range t.order {
		c := t.cells[name]
		c.withdrawn = withdrawnFn(name)
		c.prevTrust = 0
		if !c.withdrawn {
			c.prevTrust = clampVal(trustFn(name), 0, 1)
		}
		c.prevReach = t.cfg.Lambda * (1 + 1.5*c.acute)
		c.lastSens, c.lastWant, c.sampled = 0, 0, false
		c.changes = c.changes[:0]
		clear(c.field)
		c.fieldW, c.fieldSurprise = 0, 0
	}
	var sumW, sumAmp float64
	for _, name := range t.order {
		c := t.cells[name]
		if !t.cfg.Cut {
			t.computeFieldFor(c)
		}
		copy(c.features, c.field)
		c.features[t.cfg.Dim] = math.Tanh(c.fieldSurprise)
		c.features[t.cfg.Dim+1] = 1
		sumW += c.fieldW
		sumAmp += c.prevAmp
	}
	if n := float64(len(t.order)); n > 0 {
		t.stats.MeanCoupling = sumW / n
		t.stats.MeanAmp = sumAmp / n
	}
}

func (t *tissue) computeFieldFor(c *bioCell) {
	if c.prevTrust <= 0 {
		return
	}
	d := t.cfg.Dim
	var totalW, sumSurp float64
	for _, otherName := range t.order {
		if otherName == c.name {
			continue
		}
		o := t.cells[otherName]
		if c.slot != "world" && o.slot == c.slot {
			continue
		}
		w := t.pairWeight(c, o)
		if w <= 1e-9 {
			continue
		}

		totalW += w
		sumSurp += w * o.acute
		for k := range d {
			c.field[k] += w * o.prevHum[k]
		}
	}
	denom := 1 + totalW
	for k := range d {
		c.field[k] /= denom
	}
	c.fieldW = totalW
	c.fieldSurprise = sumSurp / denom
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
func (t *tissue) noise(c *bioCell, channel string) float64 {
	if t.cfg.Fuzz == 0 {
		return 0
	}
	h := fnv.New64a()
	_, _ = h.Write([]byte(channel))
	x := c.seed ^ h.Sum64() ^ uint64(t.stats.Ticks)*0x9e3779b97f4a7c15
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
	dw := t.cfg.MaxWant * math.Tanh(c.bWant+dot(c.wWant, c.features)+t.noise(c, "want"))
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
	var frame traceFrame
	if t.cfg.EvoSteps > 0 && len(t.order) > 1 {
		frame.cells = make(map[string]cellTrace, len(t.order))
	}
	for _, name := range t.order {
		c := t.cells[name]
		if frame.cells != nil {
			frame.cells[name] = cellTrace{sens: c.lastSens, acute: c.acute, prev: slices.Clone(c.prevHum), field: slices.Clone(c.field), active: c.sampled && !c.withdrawn, connected: c.fieldW > 0, target: math.Tanh(c.fieldSurprise)}
		}
		t.stepHum(c)
		c.prevHum, c.nextHum = c.nextHum, c.prevHum
		c.prevAmp = c.nextAmp
		if !c.sampled {
			c.prevAmp = 0
		}
		c.acute *= 0.55
	}
	if frame.cells != nil {
		t.pushTrace(frame)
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

func (t *tissue) pushTrace(f traceFrame) {
	if len(t.ring) < t.ringCap {
		t.ring = append(t.ring, f)
		return
	}
	copy(t.ring, t.ring[1:])
	t.ring[len(t.ring)-1] = f
}

// One sender per scheduled tick. Trials are synchronous and bounded.
func (t *tissue) evolveHarmony() {
	name := t.order[t.evoCursor%len(t.order)]
	t.evoCursor++
	c := t.cells[name]
	baseScore := t.harmonyScore(name, c.send)
	best := c.send
	bestScore := baseScore
	for range t.cfg.EvoSteps {
		t.stats.EvoTrials++
		cand := t.mutateSender(c.send)
		if sc := t.harmonyScore(name, cand); sc > bestScore+1e-6 {
			best, bestScore = cand, sc
		}
	}
	if bestScore > baseScore+1e-6 {
		c.send = best
		t.stats.EvoAccepted++
	}
}

func (t *tissue) mutateSender(p senderParams) senderParams {
	m := cloneSender(p)
	m.Recur = clampVal(m.Recur+0.08*t.rng.NormFloat64(), 0.2, 0.92)
	m.Omega = clampVal(m.Omega+0.12*t.rng.NormFloat64(), -1.5, 1.5)
	m.Couple = clampVal(m.Couple+0.08*t.rng.NormFloat64(), -0.8, 0.8)
	for i := range m.Sense {
		m.Sense[i] = clampVal(m.Sense[i]+0.15*t.rng.NormFloat64(), -2.0, 2.0)
		m.Surprise[i] = clampVal(m.Surprise[i]+0.15*t.rng.NormFloat64(), -2.0, 2.0)
	}
	return m
}

// Score the first sender coordinate as a prediction of the next measured
// neighborhood surprise. The target uses recorded physical neighbors and is
// fixed across trials. This is a proxy, evaluated separately from task utility.
func (t *tissue) harmonyScore(name string, p senderParams) float64 {
	hum := slices.Clone(t.ring[0].cells[name].prev)
	next := make([]float64, len(hum))
	var loss float64
	var count int
	for i := 0; i+1 < len(t.ring); i++ {
		cur, following := t.ring[i].cells[name], t.ring[i+1].cells[name]
		computeNextHum(next, hum, cur.field, cur.sens, cur.acute, p)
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
	for _, key := range t.inputPaths {
		path := strings.Split(key, ".")
		v, _ := resident.Lookup(state, path)
		if _, ok := v.(bool); ok {
			continue
		}
		n, ok := resident.Number(v)
		if !ok {
			continue
		}
		sum += math.Tanh(n / t.cfg.Inputs[key])
		count++
		if n == 0 || t.cfg.MaxIn == 0 {
			continue
		}
		adjusted := c.perturb(c.inMem, key, n, t.cfg.MaxIn, t.noise(c, "in/"+key))
		if adjusted != n && !math.IsInf(adjusted, 0) {
			if !changed {
				mod = maps.Clone(state)
			}
			mod[path[0]] = replaceNumber(mod[path[0]], path[1:], adjusted)
			changed = true
		}
	}
	if count > 0 {
		c.lastSens = sum / float64(count)
	}
	return mod, changed
}

func (t *tissue) adjustAct(c *bioCell, raw json.RawMessage) json.RawMessage {
	var obj map[string]json.RawMessage
	if json.Unmarshal(raw, &obj) != nil {
		return raw
	}
	arrays := map[string][]json.RawMessage{}
	changed := false
	for _, key := range t.outputPaths {
		if v, ok := obj[key]; ok {
			if b := t.adjustValue(c, key, v); b != nil {
				obj[key] = b
				changed = true
			}
			continue
		}
		root, idx, _ := strings.Cut(key, ".")
		j, err := strconv.Atoi(idx)
		if err != nil || j < 0 {
			continue
		}
		items, ok := arrays[root]
		if !ok {
			_ = json.Unmarshal(obj[root], &items)
			arrays[root] = items
		}
		if j < len(items) {
			if b := t.adjustValue(c, key, items[j]); b != nil {
				items[j] = b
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

func (t *tissue) adjustValue(c *bioCell, key string, v json.RawMessage) json.RawMessage {
	var n float64
	if json.Unmarshal(v, &n) != nil || n == 0 {
		return nil
	}
	amp := t.cfg.Outputs[key]
	val := clampVal(c.perturb(c.outMem, key, n, t.cfg.MaxOut, t.noise(c, "out/"+key)), -amp, amp)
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
