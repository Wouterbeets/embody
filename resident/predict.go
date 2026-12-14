package resident

import (
	"bytes"
	"cmp"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"strconv"
)

// Predict is a reflex's forecast: these fields will be near these values Horizon states from now.
type Predict struct {
	Expect  map[string]float64
	Tol     map[string]float64
	Horizon int
}

func clampHorizon(h float64) int {
	return min(max(int(math.Round(h)), 1), 500)
}

var ErrWrapped = errors.New(`an embody.act payload is one act, such as {"a":"block"}, not {"acts":[...]}: print one embody.act line per act, or reply {"acts":[...]} without the embody.act wrapper`)

// Wrapped reports whether an embody.act payload carries a list of acts where one act belongs.
func Wrapped(payload json.RawMessage) bool {
	var obj map[string]json.RawMessage
	if json.Unmarshal(payload, &obj) != nil {
		return false
	}
	_, ok := obj["acts"]
	return ok
}

// Reply is what a reflex proposed for one state.
type Reply struct {
	Acts    []json.RawMessage
	Want    float64
	HasWant bool
	Expect  json.RawMessage
	Predict *Predict
	Wake    string
}

// ParseLine reads one reply line: {"acts":[…]}, an embody.act event, or a bare act,
// with want, expect, predict and wake_mind beside it.
func ParseLine(reflex string, raw []byte) (Reply, error) {
	var r Reply
	if len(raw) == 0 {
		return r, nil
	}
	if bytes.Contains(raw, []byte(`"acts"`)) || bytes.Contains(raw, []byte(`"embody.act"`)) {
		if rep, ok, err := parseStructuredLine(reflex, raw); ok || err != nil {
			return rep, err
		}
	}
	var obj map[string]json.RawMessage
	if err := json.Unmarshal(raw, &obj); err != nil {
		return r, fmt.Errorf("resident %s invalid json: %w", reflex, err)
	}
	stripped := false
	take := func(key string) json.RawMessage {
		v, ok := obj[key]
		if ok {
			delete(obj, key)
			stripped = true
		}
		return v
	}
	r.Predict, r.Wake = parsePredict(take("predict")), text(take("wake_mind"))
	if w := take("want"); w != nil && string(w) != "null" {
		if json.Unmarshal(w, &r.Want) != nil {
			return r, fmt.Errorf("resident %s: want is %s, not a number from 0 to 1", reflex, w)
		}
		r.HasWant = true
	}
	r.Expect = take("expect")
	payload, acts := obj["payload"], obj["acts"]
	switch {
	case payload != nil && text(obj["name"]) == "embody.act":
		if Wrapped(payload) {
			return r, fmt.Errorf("resident %s: %w", reflex, ErrWrapped)
		}
		r.Acts = []json.RawMessage{payload}
	case acts != nil:
		if err := json.Unmarshal(acts, &r.Acts); err != nil {
			return r, fmt.Errorf("resident %s bad acts: %w", reflex, err)
		}
	case len(obj) > 0:
		if !stripped {
			r.Acts = []json.RawMessage{bytes.Clone(raw)}
		} else {
			act, _ := json.Marshal(obj) // fields that were just read as JSON
			r.Acts = []json.RawMessage{act}
		}
	}
	return r, nil
}

func parseStructuredLine(reflex string, raw []byte) (Reply, bool, error) {
	var msg struct {
		Name    string          `json:"name"`
		Payload json.RawMessage `json:"payload"`
		Acts    json.RawMessage `json:"acts"`
		Want    json.RawMessage `json:"want"`
		Expect  json.RawMessage `json:"expect"`
		Predict json.RawMessage `json:"predict"`
		Wake    json.RawMessage `json:"wake_mind"`
	}
	if err := json.Unmarshal(raw, &msg); err != nil {
		return Reply{}, false, fmt.Errorf("resident %s invalid json: %w", reflex, err)
	}
	if msg.Acts == nil && !(msg.Payload != nil && msg.Name == "embody.act") {
		return Reply{}, false, nil
	}
	var r Reply
	if msg.Predict != nil {
		r.Predict = parsePredict(msg.Predict)
	}
	if msg.Wake != nil {
		r.Wake = text(msg.Wake)
	}
	if msg.Want != nil && string(msg.Want) != "null" {
		if json.Unmarshal(msg.Want, &r.Want) != nil {
			return r, true, fmt.Errorf("resident %s: want is %s, not a number from 0 to 1", reflex, msg.Want)
		}
		r.HasWant = true
	}
	r.Expect = msg.Expect
	if msg.Payload != nil && msg.Name == "embody.act" {
		if Wrapped(msg.Payload) {
			return r, true, fmt.Errorf("resident %s: %w", reflex, ErrWrapped)
		}
		r.Acts = []json.RawMessage{msg.Payload}
		return r, true, nil
	}
	if err := json.Unmarshal(msg.Acts, &r.Acts); err != nil {
		return r, true, fmt.Errorf("resident %s bad acts: %w", reflex, err)
	}
	return r, true, nil
}

// text is the JSON string in raw, or "" when raw is anything else.
func text(raw json.RawMessage) string {
	var s string
	_ = json.Unmarshal(raw, &s) // not a string: s stays empty
	return s
}

// parsePredict reads {"expect": {…}, "tol": {…}, "horizon": n} or the older flat
// {"field": value, "tol": t, "horizon": n}; within is accepted for horizon.
func parsePredict(raw json.RawMessage) *Predict {
	var s struct {
		Expect  map[string]float64 `json:"expect"`
		Tol     map[string]float64 `json:"tol"`
		Horizon int                `json:"horizon"`
		Within  int                `json:"within"`
	}
	if json.Unmarshal(raw, &s) == nil && len(s.Expect) > 0 {
		return &Predict{Expect: s.Expect, Tol: s.Tol, Horizon: clampHorizon(float64(cmp.Or(max(s.Horizon, 0), s.Within)))}
	}
	var flat map[string]float64
	if json.Unmarshal(raw, &flat) != nil {
		return nil
	}
	p := &Predict{Expect: flat, Tol: map[string]float64{}, Horizon: 1}
	if t, ok := flat["tol"]; ok {
		p.Tol["*"] = t
		delete(flat, "tol")
	}
	if h, ok := flat["horizon"]; ok {
		p.Horizon = clampHorizon(h)
	} else if h, ok := flat["within"]; ok {
		p.Horizon = clampHorizon(h)
	}
	delete(flat, "horizon")
	delete(flat, "within")
	if len(flat) == 0 {
		return nil
	}
	return p
}

// proposal reads a record of floats: want, the act's fields, and predict.expect.*, predict.tol.*, predict.horizon.
func (rec record) proposal(reflex string) (Reply, error) {
	l := buildShmOutLayout(rec.names)
	return shmReply{names: rec.names, vals: rec.vals, layout: &l}.proposal(reflex)
}

func (rec shmReply) proposal(reflex string) (Reply, error) {
	var r Reply
	l, vals := rec.layout, rec.vals
	if l.wantIdx >= 0 && !math.IsNaN(vals[l.wantIdx]) {
		r.Want, r.HasWant = vals[l.wantIdx], true
	}
	buf := make([]byte, 0, l.actCap)
	buf = append(buf, '{')
	first := true
	for _, f := range l.acts {
		v := vals[f.idx]
		if math.IsNaN(v) {
			continue
		}
		if math.IsInf(v, 0) {
			return r, fmt.Errorf("resident %s marshal action: json: unsupported value: %v", reflex, v)
		}
		if !first {
			buf = append(buf, ',')
		}
		first = false
		buf = append(buf, f.jsonKey...)
		buf = appendJSONFloat(buf, v)
	}
	buf = append(buf, '}')
	r.Acts = []json.RawMessage{buf}
	r.Predict = l.extractPredict(vals)
	return r, nil
}

func (l *shmOutLayout) extractPredict(vals []float64) *Predict {
	hasExpect := false
	for _, f := range l.predExpects {
		if !math.IsNaN(vals[f.idx]) {
			hasExpect = true
			break
		}
	}
	if !hasExpect {
		return nil
	}
	pred := &Predict{
		Expect:  make(map[string]float64, len(l.predExpects)),
		Tol:     make(map[string]float64, len(l.predTols)),
		Horizon: 1,
	}
	for _, f := range l.predExpects {
		if v := vals[f.idx]; !math.IsNaN(v) {
			pred.Expect[f.name] = v
		}
	}
	for _, f := range l.predTols {
		if v := vals[f.idx]; !math.IsNaN(v) {
			pred.Tol[f.name] = v
		}
	}
	if l.horizonIdx >= 0 {
		if v := vals[l.horizonIdx]; !math.IsNaN(v) {
			pred.Horizon = clampHorizon(v)
		}
	}
	return pred
}

// NearItem is a single numeric prediction target without map allocation.
type NearItem struct {
	Key   string
	Steps []PathStep
	Want  float64
	Tol   float64 // <= 0 means default tolerance (0.25)
}

func (l *shmOutLayout) snapshot(reflex string, out []float64, dst *SHMBatchResp) {
	dst.Err = nil
	dst.Want = 0
	dst.HasWant = false
	dst.HasPredict = false
	dst.Horizon = 1
	dst.NearCount = 0
	dst.layout = l
	for _, f := range l.acts {
		if v := out[f.idx]; math.IsInf(v, 0) {
			dst.Err = fmt.Errorf("read the reply of %s: resident %s marshal action: json: unsupported value: %v", reflex, reflex, v)
			return
		}
	}
	if len(out) <= len(dst.valsBuf) {
		dst.vals = dst.valsBuf[:len(out)]
	} else {
		dst.vals = make([]float64, len(out))
	}
	copy(dst.vals, out)
	if l.wantIdx >= 0 && !math.IsNaN(out[l.wantIdx]) {
		dst.Want, dst.HasWant = out[l.wantIdx], true
	}
	starTol := 0.0
	if l.starTolIdx >= 0 {
		if v := out[l.starTolIdx]; !math.IsNaN(v) && v > 0 {
			starTol = v
		}
	}
	for _, f := range l.predExpects {
		v := out[f.idx]
		if math.IsNaN(v) {
			continue
		}
		dst.HasPredict = true
		dst.NearCount++
		if dst.NearCount == 1 {
			tol := starTol
			if f.tolIdx >= 0 {
				if tv := out[f.tolIdx]; !math.IsNaN(tv) && tv > 0 {
					tol = tv
				}
			}
			dst.Near1 = NearItem{Key: f.name, Steps: f.steps, Want: v, Tol: tol}
		}
	}
	if dst.HasPredict && l.horizonIdx >= 0 {
		if v := out[l.horizonIdx]; !math.IsNaN(v) {
			dst.Horizon = clampHorizon(v)
		}
	}
}

// FormatAct appends the SHM action JSON object to buf and returns it.
func (r *SHMBatchResp) FormatAct(buf []byte) []byte {
	l, vals := r.layout, r.vals
	if cap(buf) < l.actCap {
		buf = make([]byte, 0, l.actCap)
	} else {
		buf = buf[:0]
	}
	buf = append(buf, '{')
	first := true
	for _, f := range l.acts {
		v := vals[f.idx]
		if math.IsNaN(v) {
			continue
		}
		if !first {
			buf = append(buf, ',')
		}
		first = false
		buf = append(buf, f.jsonKey...)
		buf = appendJSONFloat(buf, v)
	}
	return append(buf, '}')
}

// ExtractPredict builds the full Predict struct when there are multiple fields or maps are needed.
func (r *SHMBatchResp) ExtractPredict() *Predict {
	if !r.HasPredict {
		return nil
	}
	return r.layout.extractPredict(r.vals)
}

func appendJSONFloat(buf []byte, v float64) []byte {
	abs := math.Abs(v)
	format := byte('f')
	if abs != 0 && (abs < 1e-6 || abs >= 1e21) {
		format = 'e'
	}
	return strconv.AppendFloat(buf, v, format, -1, 64)
}

// Add lays a later line of the same reply over r: acts accumulate, and what
// the line says of want, expect, predict and wake replaces what was said.
func (r *Reply) Add(p Reply) {
	r.Acts = append(r.Acts, p.Acts...)
	r.Wake, r.Predict = cmp.Or(p.Wake, r.Wake), cmp.Or(p.Predict, r.Predict)
	if p.HasWant {
		r.Want, r.HasWant = p.Want, true
	}
	if p.Expect != nil {
		r.Expect = p.Expect
	}
}
