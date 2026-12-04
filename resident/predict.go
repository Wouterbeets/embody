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

func ParseLine(reflex string, raw []byte) ([]json.RawMessage, *Predict, string, error) {
	if len(raw) == 0 {
		return nil, nil, "", nil
	}
	var obj map[string]json.RawMessage
	if err := json.Unmarshal(raw, &obj); err != nil {
		return nil, nil, "", fmt.Errorf("resident %s invalid json: %w", reflex, err)
	}
	var pred *Predict
	if pRaw, ok := obj["predict"]; ok {
		pred = parsePredict(reflex, pRaw)
		delete(obj, "predict")
	}
	var wake string
	if wRaw, ok := obj["wake_mind"]; ok {
		var w string
		if json.Unmarshal(wRaw, &w) == nil {
			wake = w
		}
		delete(obj, "wake_mind")
	}
	if nameRaw, ok := obj["name"]; ok {
		var evName string
		if json.Unmarshal(nameRaw, &evName) == nil && evName == "embody.act" {
			if payload, has := obj["payload"]; has {
				if Wrapped(payload) {
					return nil, pred, wake, fmt.Errorf("resident %s: %w", reflex, ErrWrapped)
				}
				return []json.RawMessage{payload}, pred, wake, nil
			}
		}
	}
	if actsRaw, ok := obj["acts"]; ok {
		var acts []json.RawMessage
		if err := json.Unmarshal(actsRaw, &acts); err != nil {
			return nil, pred, wake, fmt.Errorf("resident %s bad acts: %w", reflex, err)
		}
		return acts, pred, wake, nil
	}
	if len(obj) == 0 {
		return nil, pred, wake, nil
	}
	clean, err := json.Marshal(obj)
	if err != nil {
		return nil, pred, wake, fmt.Errorf("resident %s marshal action: %w", reflex, err)
	}
	return []json.RawMessage{clean}, pred, wake, nil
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

func fromRecord(reflex string, names []string, vals []float64) (json.RawMessage, *Predict, error) {
	act := map[string]float64{}
	var pred *Predict
	for i, n := range names {
		v := vals[i]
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
	raw, err := json.Marshal(act)
	if err != nil {
		return nil, pred, fmt.Errorf("resident %s marshal action: %w", reflex, err)
	}
	return raw, pred, nil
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
