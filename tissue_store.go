//go:build embody_field

package main

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
)

// Only learned parameters survive a restart. Pending outcomes, observations
// and per-run RNG state belong to the old world session.
type learnedCell struct {
	Rev     string               `json:"revision"`
	Bias    float64              `json:"bias"`
	Want    []float64            `json:"want"`
	Reward  float64              `json:"reward"`
	Sender  senderParams         `json:"sender"`
	Inputs  map[string][]float64 `json:"inputs"`
	Outputs map[string][]float64 `json:"outputs"`
}

func (a *agent) weightsPath() string {
	cfg, _ := json.Marshal(a.tissue.cfg)
	return filepath.Join(a.runs, fmt.Sprintf("field-%x.json", sha256.Sum256(cfg)))
}

func (a *agent) loadField() error {
	if !a.tissue.active() || !a.tissue.cfg.Persist || !a.enforcing() {
		return nil
	}
	b, err := os.ReadFile(a.weightsPath())
	if os.IsNotExist(err) {
		return nil
	}
	if err != nil {
		return fmt.Errorf("read field weights: %w", err)
	}
	var stored map[string]learnedCell
	if err = json.Unmarshal(b, &stored); err != nil {
		return fmt.Errorf("decode field weights: %w", err)
	}
	for name, c := range a.tissue.cells {
		data, ok := stored[name]
		if ok && data.Rev == a.graph[name].rev {
			if !c.restore(data) {
				return fmt.Errorf("invalid field weights for %q", name)
			}
		}
	}
	return nil
}

func (c *bioCell) restore(data learnedCell) bool {
	d := len(c.prevHum)
	if len(data.Want) != len(c.wWant) || len(data.Sender.Sense) != d || len(data.Sender.Surprise) != d {
		return false
	}
	for k, w := range data.Inputs {
		if len(w) != len(c.features) {
			return false
		}
		c.inMem[k] = &membrane{weights: w}
	}
	for k, w := range data.Outputs {
		if len(w) != len(c.features) {
			return false
		}
		c.outMem[k] = &membrane{weights: w}
	}
	c.send, c.avgReward, c.wWant, c.bWant = data.Sender, data.Reward, data.Want, data.Bias
	return true
}

func (a *agent) saveField() error {
	if !a.tissue.active() || !a.tissue.cfg.Persist || !a.enforcing() {
		return nil
	}
	stored := map[string]learnedCell{}
	for name, c := range a.tissue.cells {
		data := learnedCell{Rev: a.graph[name].rev, Bias: c.bWant, Want: c.wWant, Reward: c.avgReward, Sender: c.send, Inputs: map[string][]float64{}, Outputs: map[string][]float64{}}
		for k, m := range c.inMem {
			data.Inputs[k] = m.weights
		}
		for k, m := range c.outMem {
			data.Outputs[k] = m.weights
		}
		stored[name] = data
	}
	return writeFieldFile(a.weightsPath(), stored)
}

func writeFieldFile(path string, v any) error {
	data, err := json.Marshal(v)
	if err != nil {
		return fmt.Errorf("encode field data: %w", err)
	}
	file, err := os.CreateTemp(filepath.Dir(path), ".field-*")
	if err != nil {
		return fmt.Errorf("create field file: %w", err)
	}
	defer os.Remove(file.Name())
	_, err = file.Write(data)
	if e := file.Close(); err == nil {
		err = e
	}
	if err == nil {
		err = os.Rename(file.Name(), path)
	}
	if err != nil {
		return fmt.Errorf("save field file: %w", err)
	}
	return nil
}

func (a *agent) fieldSummary() map[string]any {
	snap := a.tissue.snapshot()
	if snap != nil {
		if err := writeFieldFile(filepath.Join(a.runs, "tissue_summary.json"), snap); err != nil {
			fmt.Fprintln(os.Stderr, "embody:", err)
		}
	}
	return snap
}
