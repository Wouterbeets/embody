//go:build !embody_field

package main

import (
	"encoding/json"
	"errors"
)

type fieldConfig struct {
	Enabled bool `json:"enabled"`
	Cut     bool `json:"-"`
}
type tissue struct{ cfg fieldConfig }
type fieldCredit struct{}

func defaultFieldConfig() fieldConfig { return fieldConfig{} }
func (c fieldConfig) validate() error {
	if c.Enabled {
		return errors.New("field.enabled requires a build with -tags embody_field")
	}
	return nil
}
func newTissue(fieldConfig, map[string]*edge) *tissue             { return &tissue{} }
func (*tissue) active() bool                                      { return false }
func (*tissue) swap([]string, map[string]*edge)                   {}
func (*tissue) beginTick(func(string) float64, func(string) bool) {}
func (*tissue) endTick()                                          {}
func (*tissue) modulateInput(_ string, state map[string]any, line []byte, _ bool) (map[string]any, []byte) {
	return state, line
}
func (*tissue) modulateWant(_ string, w float64) float64                        { return w }
func (*tissue) modulateActs(_ string, acts []json.RawMessage) []json.RawMessage { return acts }
func (*tissue) capture(string) *fieldCredit                                     { return nil }
func (*tissue) reinforce(string, *fieldCredit, bool, float64)                   {}
func (*agent) loadField() error                                                 { return nil }
func (*agent) saveField() error                                                 { return nil }
func (*agent) fieldSummary() map[string]any                                     { return nil }
