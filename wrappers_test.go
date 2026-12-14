package main

import "encoding/json"

func (a *agent) check(state map[string]any, line []byte) {
	a.checkFrame(&frame{m: state}, line)
}

func (a *agent) owe(reflex string, x *expectation, state map[string]any, line []byte, acts []json.RawMessage) {
	a.oweFrame(reflex, x, &frame{m: state}, line, acts)
}

func (a *agent) advance(state map[string]any, line []byte) slotRun {
	return a.advanceFrame(frame{m: state}, line)
}
