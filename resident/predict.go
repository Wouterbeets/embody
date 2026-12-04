package resident

import (
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"strings"
)

type Predict struct {
	Reflex  string
	Expect  map[string]float64
	Tol     map[string]float64
	Horizon int
}

func (p *Predict) Check(state map[string]any) (field string, expected, actual, errVal, tol float64, ok bool) {
	if p == nil || len(p.Expect) == 0 {
		return "", 0, 0, 0, 0, true
	}
	for k, want := range p.Expect {
		got := lookup(state, splitPath(k))
		if math.IsNaN(got) {
			continue
		}
		t := p.tolerance(k)
		diff := math.Abs(got - want)
		if diff > t {
			return k, want, got, diff, t, false
		}
	}
	return "", 0, 0, 0, 0, true
}

func clampHorizon(h int) int {
	return min(max(h, 1), 500)
}

var ErrWrapped = errors.New(`an embody.act payload is one act, such as {"a":"block"}, not {"acts":[...]}: print one embody.act line per act, or reply {"acts":[...]} without the embody.act wrapper`)

func Wrapped(payload json.RawMessage) bool {
	var obj map[string]json.RawMessage
	if json.Unmarshal(payload, &obj) != nil {
		return false
	}
	_, ok := obj["acts"]
	return ok
}

type Reply struct {
	Acts    []json.RawMessage
	Want    float64
	HasWant bool
	Expect  json.RawMessage
	Predict *Predict
	Wake    string
}

func ParseLine(reflex string, raw []byte) (Reply, error) {
	var r Reply
	if len(raw) == 0 {
		return r, nil
	}
	var obj map[string]json.RawMessage
	if err := json.Unmarshal(raw, &obj); err != nil {
		return r, fmt.Errorf("resident %s invalid json: %w", reflex, err)
	}
	if pRaw, ok := obj["predict"]; ok {
		r.Predict = parsePredict(reflex, pRaw)
		delete(obj, "predict")
	}
	if wRaw, ok := obj["wake_mind"]; ok {
		var w string
		if json.Unmarshal(wRaw, &w) == nil {
			r.Wake = w
		}
		delete(obj, "wake_mind")
	}
	if wRaw, ok := obj["want"]; ok {
		if string(wRaw) != "null" {
			if err := json.Unmarshal(wRaw, &r.Want); err != nil {
				return r, fmt.Errorf("resident %s: want is %s, not a number from 0 to 1", reflex, wRaw)
			}
			r.HasWant = true
		}
		delete(obj, "want")
	}
	if xRaw, ok := obj["expect"]; ok {
		r.Expect = xRaw
		delete(obj, "expect")
	}
	if nameRaw, ok := obj["name"]; ok {
		var evName string
		if json.Unmarshal(nameRaw, &evName) == nil && evName == "embody.act" {
			if payload, has := obj["payload"]; has {
				if Wrapped(payload) {
					return r, fmt.Errorf("resident %s: %w", reflex, ErrWrapped)
				}
				r.Acts = []json.RawMessage{payload}
				return r, nil
			}
		}
	}
	if actsRaw, ok := obj["acts"]; ok {
		if string(actsRaw) != "null" {
			if err := json.Unmarshal(actsRaw, &r.Acts); err != nil {
				return r, fmt.Errorf("resident %s bad acts: %w", reflex, err)
			}
		}
		return r, nil
	}
	if len(obj) == 0 {
		return r, nil
	}
	clean, err := json.Marshal(obj)
	if err != nil {
		return r, fmt.Errorf("resident %s marshal action: %w", reflex, err)
	}
	r.Acts = []json.RawMessage{clean}
	return r, nil
}

func parsePredict(reflex string, raw json.RawMessage) *Predict {
	var structured struct {
		Expect  map[string]float64 `json:"expect"`
		Tol     map[string]float64 `json:"tol"`
		Horizon int                `json:"horizon"`
		Within  int                `json:"within"`
	}
	if json.Unmarshal(raw, &structured) == nil && len(structured.Expect) > 0 {
		if structured.Tol == nil {
			structured.Tol = map[string]float64{}
		}
		h := structured.Horizon
		if h <= 0 {
			h = structured.Within
		}
		return &Predict{Reflex: reflex, Expect: structured.Expect, Tol: structured.Tol, Horizon: clampHorizon(h)}
	}
	var flat map[string]float64
	if json.Unmarshal(raw, &flat) == nil && len(flat) > 0 {
		tol := map[string]float64{}
		if t, ok := flat["tol"]; ok {
			tol["*"] = t
			delete(flat, "tol")
		}
		h := 1
		if hv, ok := flat["horizon"]; ok {
			h = int(math.Round(hv))
			delete(flat, "horizon")
		} else if hv, ok := flat["within"]; ok {
			h = int(math.Round(hv))
			delete(flat, "within")
		}
		if len(flat) > 0 {
			return &Predict{Reflex: reflex, Expect: flat, Tol: tol, Horizon: clampHorizon(h)}
		}
	}
	return nil
}

func fromRecord(reflex string, names []string, vals []float64) (Reply, error) {
	var r Reply
	act := map[string]float64{}
	var pred *Predict
	for i, n := range names {
		v := vals[i]
		if n == "want" {
			if !math.IsNaN(v) {
				r.Want, r.HasWant = v, true
			}
			continue
		}
		rest, isPred := strings.CutPrefix(n, "predict.")
		if !isPred {
			if !math.IsNaN(v) {
				act[n] = v
			}
			continue
		}
		if pred == nil {
			pred = &Predict{Reflex: reflex, Expect: map[string]float64{}, Tol: map[string]float64{}, Horizon: 1}
		}
		switch {
		case rest == "horizon":
			pred.Horizon = clampHorizon(int(math.Round(v)))
		case strings.HasPrefix(rest, "expect."):
			if !math.IsNaN(v) {
				pred.Expect[strings.TrimPrefix(rest, "expect.")] = v
			}
		case strings.HasPrefix(rest, "tol."):
			pred.Tol[strings.TrimPrefix(rest, "tol.")] = v
		}
	}
	if pred != nil && len(pred.Expect) == 0 {
		pred = nil
	}
	r.Predict = pred
	raw, err := json.Marshal(act)
	if err != nil {
		return r, fmt.Errorf("resident %s marshal action: %w", reflex, err)
	}
	r.Acts = []json.RawMessage{raw}
	return r, nil
}

func (p *Predict) Holds(state map[string]any) bool {
	if p == nil || len(p.Expect) == 0 {
		return false
	}
	for k, want := range p.Expect {
		got := lookup(state, splitPath(k))
		if math.IsNaN(got) {
			return false
		}
		if math.Abs(got-want) > p.tolerance(k) {
			return false
		}
	}
	return true
}

func (p *Predict) tolerance(k string) float64 {
	if t := p.Tol[k]; t > 0 {
		return t
	}
	if t := p.Tol["*"]; t > 0 {
		return t
	}
	return 0.25
}
