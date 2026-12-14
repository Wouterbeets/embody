package main

import (
	"cmp"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/wouterbeets/embody/resident"
)

// span is a stretch of a run: so many states, or so much time.
type span struct {
	steps int
	dur   time.Duration
}

// parseSpan reads "4" (states) or "2m" (time); either must be positive.
func parseSpan(s string) (span, bool) {
	if n, err := strconv.Atoi(s); err == nil && n > 0 {
		return span{steps: n}, true
	}
	if d, err := time.ParseDuration(s); err == nil && d > 0 {
		return span{dur: d}, true
	}
	return span{}, false
}

// UnmarshalJSON reads a limit: a number of states, or a duration such as "5m".
func (s *span) UnmarshalJSON(b []byte) error {
	var n int
	var text string
	switch {
	case json.Unmarshal(b, &n) == nil:
		*s = span{steps: n}
	case json.Unmarshal(b, &text) != nil:
		return errors.New(`wake_every must be an integer (steps) or duration string (e.g. "5m")`)
	case text == "":
		*s = span{}
	default:
		d, err := time.ParseDuration(text)
		if err != nil {
			return fmt.Errorf("wake_every: %w", err)
		}
		*s = span{dur: d}
	}
	return nil
}

// A guard is one condition on a state, kept with the words it was written in.
type guard struct {
	text    string
	rootKey string
	parts   []string
	steps   []resident.PathStep
	test    test
}

// A test is what a guard checks.
//
//sumtype:decl
type test interface{ isTest() }

type (
	// always, never
	always struct{}
	never  struct{}
	// key, !key: the key is there and truthy, or there and not
	set struct {
		key string
		not bool
	}
	// key=a|b, key!=a: the key reads as one of the values, or as none of them
	among struct {
		key    string
		values []string
		not    bool
	}
	// key<3, key>=0.5: the key is a number on that side of another
	compare struct {
		key  string
		op   func(have, want float64) bool
		than float64
	}
	// key<@0-0.2: the key has moved that far from where it was when the bet was made
	moved struct {
		key string
		op  func(have, want float64) bool
		by  float64
	}
)

func (always) isTest()  {}
func (never) isTest()   {}
func (set) isTest()     {}
func (among) isTest()   {}
func (compare) isTest() {}
func (moved) isTest()   {}

// ops are the comparisons a guard can make between two numbers.
var ops = map[string]func(have, want float64) bool{
	"<":  func(have, want float64) bool { return have < want },
	"<=": func(have, want float64) bool { return have <= want },
	">":  func(have, want float64) bool { return have > want },
	">=": func(have, want float64) bool { return have >= want },
	"=":  func(have, want float64) bool { return have == want },
	"!=": func(have, want float64) bool { return have != want },
}

// parseGuards reads guards. In a bet (relative), key<@0+d measures from the
// value the key had when the bet was made.
func parseGuards(relative bool, texts ...string) []guard {
	gs := make([]guard, len(texts))
	for i, text := range texts {
		g := guard{text: text, test: parseTest(text, relative)}
		if k, ok := g.field(); ok {
			g.parts = strings.Split(k, ".")
			g.steps = resident.CompilePath(k)
			g.rootKey = g.parts[0]
		} else {
			g.rootKey = guardRoot(text)
		}
		gs[i] = g
	}
	return gs
}

func parseTest(text string, relative bool) test {
	i := strings.IndexAny(text, "<>=")
	switch {
	case text == "always":
		return always{}
	case text == "never":
		return never{}
	case i <= 0 && relative && strings.Contains(text, "@0"):
		return compare{op: ops["="], than: math.NaN()} // @0 with nothing to compare never holds
	case i <= 0:
		key, not := strings.CutPrefix(text, "!")
		return set{key, not}
	}
	key, op, rest := splitOp(text, i)
	if by, ok := strings.CutPrefix(rest, "@0"); ok && relative {
		return moved{key, ops[op], float(cmp.Or(by, "0"))}
	}
	if op == "=" || op == "!=" {
		return among{key, strings.Split(rest, "|"), op == "!="}
	}
	return compare{key, ops[op], float(rest)}
}

func splitOp(text string, i int) (string, string, string) {
	key, op, rest := text[:i], text[i:i+1], text[i+1:]
	if op != "=" && strings.HasPrefix(rest, "=") {
		return key, op + "=", rest[1:]
	}
	if op == "=" {
		if k, neg := strings.CutSuffix(key, "!"); neg {
			return k, "!=", rest
		}
	}
	return key, op, rest
}

// float reads a number; what is not one is NaN, which no comparison holds against.
func float(s string) float64 {
	f, err := strconv.ParseFloat(s, 64)
	if err != nil {
		return math.NaN()
	}
	return f
}

// holds reports whether g is true of state. snap is what the state's numbers
// were when a bet was made; guards outside bets have none.
func (g guard) holds(state map[string]any, snap map[string]float64) bool {
	switch t := g.test.(type) {
	case always:
		return true
	case never:
		return false
	case set:
		v, ok := lookupParts(state, g.parts, t.key)
		return ok && truthy(v) != t.not
	case among:
		v, ok := lookupParts(state, g.parts, t.key)
		if !ok {
			return false
		}
		return slices.Contains(t.values, guardString(v)) != t.not
	case compare:
		have, ok := numberAtParts(state, g.parts, t.key)
		return ok && t.op(have, t.than)
	case moved:
		from, bet := snap[t.key]
		have, ok := numberAtParts(state, g.parts, t.key)
		return bet && ok && t.op(have, from+t.by)
	}
	return false
}

func guardString(v any) string {
	switch val := v.(type) {
	case string:
		return val
	case float64:
		return strconv.FormatFloat(val, 'f', -1, 64)
	default:
		return fmt.Sprint(val)
	}
}

// validateGuard checks whether text is a well-formed guard expression, catching
// common mistakes such as spaces around operators ("x > 1") or non-numeric bounds.
func validateGuard(text string, relative bool) error {
	if text == "" {
		return errors.New("empty guard")
	}
	if text == "always" || text == "never" {
		return nil
	}
	if slices.Contains([]string{"!", "<", ">", "<=", ">=", "=", "!="}, text) {
		return fmt.Errorf("invalid guard %q (do not put spaces around operators; write e.g. speed<2)", text)
	}
	i := strings.IndexAny(text, "<>=")
	if i == 0 {
		return fmt.Errorf("invalid guard %q: missing field name before operator (do not put spaces around operators)", text)
	}
	if i < 0 {
		if strings.Contains(text, "@0") {
			return fmt.Errorf("invalid guard %q: @0 requires a comparison such as x>@0+1", text)
		}
		return nil
	}
	return validateCompare(text, i, relative)
}

func validateCompare(text string, i int, relative bool) error {
	key, op, rest := splitOp(text, i)
	if key == "" {
		return fmt.Errorf("invalid guard %q: missing field name", text)
	}
	if rest == "" {
		return fmt.Errorf("invalid guard %q: missing value after %s (do not put spaces around operators)", text, op)
	}
	if by, ok := strings.CutPrefix(rest, "@0"); ok {
		if !relative {
			return fmt.Errorf("invalid guard %q: @0 is only valid in expect or hold", text)
		}
		if by != "" {
			if _, err := strconv.ParseFloat(by, 64); err != nil {
				return fmt.Errorf("invalid guard %q: offset %q after @0 is not a number", text, by)
			}
		}
		return nil
	}
	if op != "=" && op != "!=" {
		if _, err := strconv.ParseFloat(rest, 64); err != nil {
			return fmt.Errorf("invalid guard %q: %q is not a number", text, rest)
		}
	}
	return nil
}

// explain describes why g failed against state, naming the actual value seen.
func (g guard) explain(state map[string]any, snap map[string]float64) string {
	switch t := g.test.(type) {
	case always:
		return ""
	case never:
		return "never"
	case set:
		v, ok := lookupParts(state, g.parts, t.key)
		if !ok {
			return fmt.Sprintf("%s (field absent)", g.text)
		}
		return fmt.Sprintf("%s (got %v)", g.text, v)
	case among:
		v, ok := lookupParts(state, g.parts, t.key)
		if !ok {
			return fmt.Sprintf("%s (field absent)", g.text)
		}
		return fmt.Sprintf("%s (got %v)", g.text, v)
	case compare:
		have, ok := numberAtParts(state, g.parts, t.key)
		if !ok {
			v, exists := lookupParts(state, g.parts, t.key)
			if !exists {
				return fmt.Sprintf("%s (field absent)", g.text)
			}
			return fmt.Sprintf("%s (got non-number %v)", g.text, v)
		}
		return fmt.Sprintf("%s (got %g)", g.text, have)
	case moved:
		from, bet := snap[t.key]
		have, ok := numberAtParts(state, g.parts, t.key)
		if !bet || !ok {
			return fmt.Sprintf("%s (missing baseline or value)", g.text)
		}
		return fmt.Sprintf("%s (was %g, got %g)", g.text, from, have)
	}
	return g.text
}

// field is the key a guard reads, if it reads one.
func (g guard) field() (string, bool) {
	switch t := g.test.(type) {
	case set:
		return t.key, true
	case among:
		return t.key, true
	case compare:
		return t.key, true
	case moved:
		return t.key, true
	case always, never:
	}
	return "", false
}

func holdsAll(gs []guard, state map[string]any, snap map[string]float64) bool {
	for i := range gs {
		if !gs[i].holds(state, snap) {
			return false
		}
	}
	return true
}

func (g *guard) holdsFrame(f *frame, snap map[string]float64) bool {
	if f.m != nil || f.doc == nil {
		return g.holds(f.m, snap)
	}
	switch t := g.test.(type) {
	case always:
		return true
	case never:
		return false
	case set:
		v, ok := f.lookupDoc(g.steps, t.key)
		return ok && v.Truthy() != t.not
	case among:
		v, ok := f.lookupDoc(g.steps, t.key)
		if !ok {
			return false
		}
		var scratch [64]byte
		s := v.FormatString(scratch[:0])
		if s == nil {
			return g.holds(f.asMap(), snap)
		}
		return bytesInStrings(s, t.values) != t.not
	case compare:
		have, ok := f.numberAt(g.steps, g.parts, t.key)
		return ok && t.op(have, t.than)
	case moved:
		from, bet := snap[t.key]
		have, ok := f.numberAt(g.steps, g.parts, t.key)
		return bet && ok && t.op(have, from+t.by)
	}
	return false
}

func bytesInStrings(b []byte, vals []string) bool {
	for _, want := range vals {
		if len(b) == len(want) && string(b) == want {
			return true
		}
	}
	return false
}

func holdsAllFrame(gs []guard, f *frame, snap map[string]float64) bool {
	for i := range gs {
		if !gs[i].holdsFrame(f, snap) {
			return false
		}
	}
	return true
}

// root is the top-level key a guard reads: the slot it waits on, if that is a slot.
func (g guard) root() string {
	if g.rootKey != "" {
		return g.rootKey
	}
	return guardRoot(g.text)
}

func guardRoot(text string) string {
	key := strings.TrimPrefix(text, "!")
	if i := strings.IndexAny(key, "<>="); i > 0 {
		key = strings.TrimSuffix(key[:i], "!")
	}
	if dot := strings.IndexByte(key, '.'); dot > 0 {
		return key[:dot]
	}
	return key
}

// lookup follows a dotted key through objects and lists.
func lookup(state map[string]any, key string) (any, bool) {
	if !strings.ContainsRune(key, '.') {
		v, ok := state[key]
		return v, ok
	}
	return resident.Lookup(state, strings.Split(key, "."))
}

func lookupParts(state map[string]any, parts []string, key string) (any, bool) {
	if len(parts) == 1 {
		v, ok := state[parts[0]]
		return v, ok
	}
	if len(parts) > 1 {
		return resident.Lookup(state, parts)
	}
	return lookup(state, key)
}

func truthy(v any) bool {
	switch v := v.(type) {
	case nil:
		return false
	case bool:
		return v
	case float64:
		return v != 0
	case int:
		return v != 0
	case int64:
		return v != 0
	case string:
		return v != ""
	case []any:
		return len(v) > 0
	case map[string]any:
		return len(v) > 0
	}
	return true
}

func numberAt(state map[string]any, key string) (float64, bool) {
	v, _ := lookup(state, key)
	return resident.Number(v)
}

func numberAtParts(state map[string]any, parts []string, key string) (float64, bool) {
	v, _ := lookupParts(state, parts, key)
	return resident.Number(v)
}
