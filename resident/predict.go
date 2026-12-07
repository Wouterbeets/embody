package resident

import (
	"cmp"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"strings"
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
	var obj map[string]json.RawMessage
	if len(raw) == 0 {
		return r, nil
	}
	if err := json.Unmarshal(raw, &obj); err != nil {
		return r, fmt.Errorf("resident %s invalid json: %w", reflex, err)
	}
	take := func(key string) json.RawMessage {
		v := obj[key]
		delete(obj, key)
		return v
	}
	if p := take("predict"); p != nil {
		r.Predict = parsePredict(p)
	}
	r.Wake = text(take("wake_mind"))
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
		act, err := json.Marshal(obj)
		if err != nil {
			return r, fmt.Errorf("resident %s marshal action: %w", reflex, err)
		}
		r.Acts = []json.RawMessage{act}
	}
	return r, nil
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
	key := "within"
	if _, ok := flat["horizon"]; ok {
		key = "horizon"
	}
	if h, ok := flat[key]; ok {
		p.Horizon = clampHorizon(h)
		delete(flat, key)
	}
	if len(flat) == 0 {
		return nil
	}
	return p
}

// proposal reads a record of floats: want, the act's fields, and predict.expect.*, predict.tol.*, predict.horizon.
func (rec record) proposal(reflex string) (Reply, error) {
	var r Reply
	act := map[string]float64{}
	pred := Predict{Expect: map[string]float64{}, Tol: map[string]float64{}, Horizon: 1}
	for i, n := range rec.names {
		v := rec.vals[i]
		field, predicts := strings.CutPrefix(n, "predict.")
		expect, expects := strings.CutPrefix(field, "expect.")
		tol, tols := strings.CutPrefix(field, "tol.")
		switch unset := math.IsNaN(v); {
		case predicts && tols:
			pred.Tol[tol] = v
		case unset: // a field the resident left alone
		case n == "want":
			r.Want, r.HasWant = v, true
		case !predicts:
			act[n] = v
		case field == "horizon":
			pred.Horizon = clampHorizon(v)
		case expects:
			pred.Expect[expect] = v
		}
	}
	if len(pred.Expect) > 0 {
		r.Predict = &pred
	}
	raw, err := json.Marshal(act)
	if err != nil {
		return r, fmt.Errorf("resident %s marshal action: %w", reflex, err)
	}
	r.Acts = []json.RawMessage{raw}
	return r, nil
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
