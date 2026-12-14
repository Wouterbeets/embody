package main

import (
	"fmt"

	"github.com/wouterbeets/embody/resident"
)

// frame is one tick's world state: either a zero-alloc parsed JSON document
// (the fast path from loop) or a mutable map[string]any (when senses, events,
// internal slots, tissue, or tests provide or modify fields).
type frame struct {
	doc *resident.State
	m   map[string]any
}

func (f *frame) asMap() map[string]any {
	if f.m != nil {
		return f.m
	}
	if f.doc != nil {
		f.m, _ = f.doc.ToMap()
		f.doc = nil
	}
	if f.m == nil {
		f.m = map[string]any{}
	}
	return f.m
}

func (f *frame) subject() string {
	if f.m != nil {
		return subjectOf(f.m)
	}
	if f.doc == nil {
		return ""
	}
	if v, ok := f.doc.LookupKey("subject"); ok && v.Kind == resident.ValStr {
		return string(v.Str)
	}
	return ""
}

func (f *frame) dt() (float64, bool) {
	if f.m != nil {
		return resident.Number(f.m["dt"])
	}
	if f.doc == nil {
		return 0, false
	}
	v, ok := f.doc.LookupKey("dt")
	if !ok {
		return 0, false
	}
	return v.Number()
}

func (f *frame) hasEvents() bool {
	if f.m != nil {
		events, _ := f.m["events"].([]any)
		return len(events) > 0
	}
	return f.doc != nil && f.doc.HasNonEmptyArray("events")
}

func (f *frame) wakeReason() string {
	if f.m != nil {
		if why := f.m["wake_mind"]; truthy(why) {
			return fmt.Sprint(why)
		}
		return ""
	}
	if f.doc == nil {
		return ""
	}
	v, ok := f.doc.LookupKey("wake_mind")
	if !ok || !v.Truthy() {
		return ""
	}
	if v.Kind == resident.ValStr {
		return string(v.Str)
	}
	return fmt.Sprint(f.asMap()["wake_mind"])
}

func (f *frame) hasKey(key string) bool {
	if f.m != nil {
		_, ok := f.m[key]
		return ok
	}
	if f.doc == nil {
		return false
	}
	_, ok := f.doc.LookupKey(key)
	return ok
}

func (f *frame) lookupDoc(steps []resident.PathStep, key string) (resident.Val, bool) {
	if f.doc == nil {
		return resident.Val{}, false
	}
	if len(steps) == 1 {
		return f.doc.LookupKey(steps[0].Key)
	}
	if len(steps) > 1 {
		return f.doc.LookupSteps(steps)
	}
	return f.doc.LookupString(key)
}

func (f *frame) numberAt(steps []resident.PathStep, parts []string, key string) (float64, bool) {
	if f.m != nil {
		return numberAtParts(f.m, parts, key)
	}
	v, ok := f.lookupDoc(steps, key)
	if !ok {
		return 0, false
	}
	return v.Number()
}

func (f *frame) existsAt(steps []resident.PathStep, parts []string, key string) bool {
	if f.m != nil {
		_, has := lookupParts(f.m, parts, key)
		return has
	}
	_, has := f.lookupDoc(steps, key)
	return has
}
