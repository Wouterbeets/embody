package resident

import (
	"bytes"
	"encoding/json"
	"errors"
	"strconv"
)

// ValKind is the JSON type of a parsed node in State.
type ValKind uint8

const (
	ValNull ValKind = iota
	ValBool
	ValNum
	ValStr
	ValArr
	ValObj
)

// PathStep is one pre-parsed segment of a dotted field path.
type PathStep struct {
	Key string
	Idx int // >= 0 when Key is a non-negative integer array index
}

// CompilePath splits a dotted key into pre-parsed steps.
func CompilePath(key string) []PathStep {
	if key == "" {
		return nil
	}
	n := 1
	for i := range len(key) {
		if key[i] == '.' {
			n++
		}
	}
	steps := make([]PathStep, 0, n)
	start := 0
	for i := 0; i <= len(key); i++ {
		if i == len(key) || key[i] == '.' {
			part := key[start:i]
			steps = append(steps, PathStep{Key: part, Idx: parseArrayIndex(part)})
			start = i + 1
		}
	}
	return steps
}

func parseArrayIndex(s string) int {
	if len(s) == 0 {
		return -1
	}
	if len(s) > 1 && s[0] == '0' {
		return -1
	}
	n := 0
	for i := range len(s) {
		c := s[i]
		if c < '0' || c > '9' {
			return -1
		}
		n = n*10 + int(c-'0')
		if n > 1<<28 {
			return -1
		}
	}
	return n
}

// EmbodyMeta holds the per-reflex embody.* fields for SHM without allocating maps.
type EmbodyMeta struct {
	Signal    float64
	Step      int
	Mine      bool
	HasTold   bool
	Fallbacks map[string]bool
}

// Val is one value inside a parsed State.
type Val struct {
	Kind  ValKind
	Num   float64
	Bool  bool
	Str   []byte // string contents (unescaped) or raw slice
	first int32
	count int32
}

// Number reads v as a float64 (true=1, false=0), matching Number(any).
func (v Val) Number() (float64, bool) {
	switch v.Kind {
	case ValNum:
		return v.Num, true
	case ValBool:
		if v.Bool {
			return 1, true
		}
		return 0, true
	case ValNull, ValStr, ValArr, ValObj:
	}
	return 0, false
}

// Truthy matches embody's truthy(any) semantics.
func (v Val) Truthy() bool {
	switch v.Kind {
	case ValNull:
		return false
	case ValBool:
		return v.Bool
	case ValNum:
		return v.Num != 0
	case ValStr:
		return len(v.Str) > 0
	case ValArr, ValObj:
		return v.count > 0
	}
	return false
}

// FormatString formats v into scratch (zero-alloc for strings, numbers, bools)
// matching guardString / fmt.Sprint semantics.
func (v Val) FormatString(scratch []byte) []byte {
	switch v.Kind {
	case ValStr:
		return v.Str
	case ValNum:
		return strconv.AppendFloat(scratch[:0], v.Num, 'f', -1, 64)
	case ValBool:
		if v.Bool {
			return append(scratch[:0], "true"...)
		}
		return append(scratch[:0], "false"...)
	case ValNull:
		return append(scratch[:0], "<nil>"...)
	case ValArr, ValObj:
		return nil
	}
	return nil
}

type kvEntry struct {
	key []byte
	val int32
}

// State is a reusable zero-allocation parsed JSON object for the tick loop.
type State struct {
	nodes   []Val
	entries []kvEntry
	items   []int32
	strBuf  []byte
	raw     []byte
	root    int32
	isNull  bool
}

var errBadJSON = errors.New("invalid json")

// Parse decodes a JSON object (or null) from line into s, reusing backing storage.
func (s *State) Parse(line []byte) error {
	s.nodes = s.nodes[:0]
	s.entries = s.entries[:0]
	s.items = s.items[:0]
	s.strBuf = s.strBuf[:0]
	s.raw = line
	s.root = -1
	s.isNull = false

	p := jsonParser{s: s, b: line}
	p.skipWS()
	if p.i >= len(p.b) {
		return errBadJSON
	}
	switch p.b[p.i] {
	case '{':
		idx, err := p.parseObj()
		if err != nil {
			return err
		}
		p.skipWS()
		if p.i != len(p.b) {
			return errBadJSON
		}
		s.root = idx
		return nil
	case 'n':
		if p.i+4 <= len(p.b) && string(p.b[p.i:p.i+4]) == "null" {
			p.i += 4
			p.skipWS()
			if p.i != len(p.b) {
				return errBadJSON
			}
			s.isNull = true
			return nil
		}
		return errBadJSON
	default:
		return errBadJSON
	}
}

// LookupRootAt looks up a top-level key using guess as a speculative entry
// index into s.entries, returning the value, the matched entry index, and ok.
func (s *State) LookupRootAt(key string, guess int32) (Val, int32, bool) {
	if s.root < 0 {
		return Val{}, -1, false
	}
	obj := s.nodes[s.root]
	first := obj.first
	end := first + obj.count
	if guess >= first && guess < end {
		k := s.entries[guess].key
		if len(k) == len(key) && string(k) == key {
			return s.nodes[s.entries[guess].val], guess, true
		}
	}
	n := len(key)
	for i := end - 1; i >= first; i-- {
		k := s.entries[i].key
		if len(k) == n && (n == 0 || k[0] == key[0]) && string(k) == key {
			return s.nodes[s.entries[i].val], i, true
		}
	}
	return Val{}, -1, false
}

// IndexArr returns element idx of a ValArr node in O(1).
func (s *State) IndexArr(arr Val, idx int) (Val, bool) {
	if arr.Kind != ValArr || idx < 0 || int32(idx) >= arr.count {
		return Val{}, false
	}
	return s.nodes[s.items[arr.first+int32(idx)]], true
}

// LookupStepsFrom follows steps starting from an already-resolved Val.
func (s *State) LookupStepsFrom(cur Val, steps []PathStep) (Val, bool) {
	for _, st := range steps {
		switch cur.Kind {
		case ValObj:
			next, ok := s.objLookup(cur, st.Key)
			if !ok {
				return Val{}, false
			}
			cur = next
		case ValArr:
			if st.Idx < 0 || int32(st.Idx) >= cur.count {
				return Val{}, false
			}
			cur = s.nodes[s.items[cur.first+int32(st.Idx)]]
		case ValNull, ValBool, ValNum, ValStr:
			return Val{}, false
		}
	}
	return cur, true
}
// LookupKey looks up a single top-level key in s.
func (s *State) LookupKey(key string) (Val, bool) {
	if s.root < 0 {
		return Val{}, false
	}
	return s.objLookup(s.nodes[s.root], key)
}

// LookupSteps follows a pre-compiled dotted path through objects and arrays.
func (s *State) LookupSteps(steps []PathStep) (Val, bool) {
	if s.root < 0 || len(steps) == 0 {
		return Val{}, false
	}
	cur := s.nodes[s.root]
	for _, st := range steps {
		switch cur.Kind {
		case ValObj:
			next, ok := s.objLookup(cur, st.Key)
			if !ok {
				return Val{}, false
			}
			cur = next
		case ValArr:
			if st.Idx < 0 || int32(st.Idx) >= cur.count {
				return Val{}, false
			}
			cur = s.nodes[s.items[cur.first+int32(st.Idx)]]
		case ValNull, ValBool, ValNum, ValStr:
			return Val{}, false
		}
	}
	return cur, true
}

// LookupString looks up a dotted key string without allocating when single-segment.
func (s *State) LookupString(key string) (Val, bool) {
	if bytes.IndexByte([]byte(key), '.') < 0 {
		return s.LookupKey(key)
	}
	return s.LookupSteps(CompilePath(key))
}

func (s *State) objLookup(obj Val, key string) (Val, bool) {
	n := len(key)
	first := int(obj.first)
	last := first + int(obj.count) - 1
	if n == 0 {
		for i := last; i >= first; i-- {
			if len(s.entries[i].key) == 0 {
				return s.nodes[s.entries[i].val], true
			}
		}
		return Val{}, false
	}
	c0 := key[0]
	for i := last; i >= first; i-- {
		k := s.entries[i].key
		if len(k) == n && k[0] == c0 && string(k) == key {
			return s.nodes[s.entries[i].val], true
		}
	}
	return Val{}, false
}

// ForEachRootKey invokes fn for every top-level key in s without allocating.
func (s *State) ForEachRootKey(fn func(key []byte)) {
	if s.root < 0 {
		return
	}
	obj := s.nodes[s.root]
	end := obj.first + obj.count
	for i := obj.first; i < end; i++ {
		fn(s.entries[i].key)
	}
}

// HasNonEmptyArray reports whether a top-level key holds a non-empty JSON array.
func (s *State) HasNonEmptyArray(key string) bool {
	v, ok := s.LookupKey(key)
	return ok && v.Kind == ValArr && v.count > 0
}

// ToMap materializes a standard map[string]any from s.raw for slow paths.
func (s *State) ToMap() (map[string]any, error) {
	var m map[string]any
	if err := json.Unmarshal(s.raw, &m); err != nil {
		return nil, err
	}
	return m, nil
}

type jsonParser struct {
	s *State
	b []byte
	i int
}

func (p *jsonParser) skipWS() {
	for p.i < len(p.b) {
		switch p.b[p.i] {
		case ' ', '\t', '\n', '\r':
			p.i++
		default:
			return
		}
	}
}

func (p *jsonParser) parseVal() (int32, error) {
	p.skipWS()
	if p.i >= len(p.b) {
		return -1, errBadJSON
	}
	switch p.b[p.i] {
	case '{':
		return p.parseObj()
	case '[':
		return p.parseArr()
	case '"':
		str, err := p.parseStr()
		if err != nil {
			return -1, err
		}
		return p.addNode(Val{Kind: ValStr, Str: str}), nil
	case 't', 'f', 'n':
		return p.parseLit()
	default:
		return p.parseNum()
	}
}

func (p *jsonParser) addNode(v Val) int32 {
	idx := int32(len(p.s.nodes))
	p.s.nodes = append(p.s.nodes, v)
	return idx
}

func (p *jsonParser) parseObj() (int32, error) {
	p.i++ // '{'
	p.skipWS()
	if p.i >= len(p.b) {
		return -1, errBadJSON
	}
	if p.b[p.i] == '}' {
		p.i++
		return p.addNode(Val{Kind: ValObj}), nil
	}
	var stack [32]kvEntry
	local := stack[:0]
	for {
		p.skipWS()
		if p.i >= len(p.b) || p.b[p.i] != '"' {
			return -1, errBadJSON
		}
		key, err := p.parseStr()
		if err != nil {
			return -1, err
		}
		p.skipWS()
		if p.i >= len(p.b) || p.b[p.i] != ':' {
			return -1, errBadJSON
		}
		p.i++
		valIdx, err := p.parseVal()
		if err != nil {
			return -1, err
		}
		local = append(local, kvEntry{key: key, val: valIdx})
		p.skipWS()
		if p.i >= len(p.b) {
			return -1, errBadJSON
		}
		if p.b[p.i] == ',' {
			p.i++
			continue
		}
		if p.b[p.i] == '}' {
			p.i++
			break
		}
		return -1, errBadJSON
	}
	first := int32(len(p.s.entries))
	p.s.entries = append(p.s.entries, local...)
	return p.addNode(Val{Kind: ValObj, first: first, count: int32(len(local))}), nil
}

func (p *jsonParser) parseArr() (int32, error) {
	p.i++ // '['
	p.skipWS()
	if p.i >= len(p.b) {
		return -1, errBadJSON
	}
	if p.b[p.i] == ']' {
		p.i++
		return p.addNode(Val{Kind: ValArr}), nil
	}
	var stack [32]int32
	local := stack[:0]
	for {
		valIdx, err := p.parseVal()
		if err != nil {
			return -1, err
		}
		local = append(local, valIdx)
		p.skipWS()
		if p.i >= len(p.b) {
			return -1, errBadJSON
		}
		if p.b[p.i] == ',' {
			p.i++
			continue
		}
		if p.b[p.i] == ']' {
			p.i++
			break
		}
		return -1, errBadJSON
	}
	first := int32(len(p.s.items))
	p.s.items = append(p.s.items, local...)
	return p.addNode(Val{Kind: ValArr, first: first, count: int32(len(local))}), nil
}

func (p *jsonParser) parseStr() ([]byte, error) {
	start := p.i
	p.i++ // '"'
	escaped := false
	for p.i < len(p.b) {
		c := p.b[p.i]
		if c == '"' {
			end := p.i
			p.i++
			if !escaped {
				return p.b[start+1 : end], nil
			}
			return p.unescapeStr(p.b[start : end+1])
		}
		if c == '\\' {
			escaped = true
			p.i += 2
			continue
		}
		if c < 0x20 {
			return nil, errBadJSON
		}
		p.i++
	}
	return nil, errBadJSON
}

func (p *jsonParser) unescapeStr(raw []byte) ([]byte, error) {
	var s string
	if err := json.Unmarshal(raw, &s); err != nil {
		return nil, err
	}
	off := len(p.s.strBuf)
	p.s.strBuf = append(p.s.strBuf, s...)
	return p.s.strBuf[off:], nil
}

func (p *jsonParser) parseLit() (int32, error) {
	rem := p.b[p.i:]
	switch {
	case len(rem) >= 4 && string(rem[:4]) == "true":
		p.i += 4
		return p.addNode(Val{Kind: ValBool, Bool: true}), nil
	case len(rem) >= 5 && string(rem[:5]) == "false":
		p.i += 5
		return p.addNode(Val{Kind: ValBool, Bool: false}), nil
	case len(rem) >= 4 && string(rem[:4]) == "null":
		p.i += 4
		return p.addNode(Val{Kind: ValNull}), nil
	}
	return -1, errBadJSON
}

var pow10 = [...]float64{
	1, 1e1, 1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9,
	1e10, 1e11, 1e12, 1e13, 1e14, 1e15,
}

func (p *jsonParser) parseNum() (int32, error) {
	start := p.i
	neg := false
	if p.b[p.i] == '-' {
		neg = true
		p.i++
	}
	if p.i >= len(p.b) || p.b[p.i] < '0' || p.b[p.i] > '9' {
		return -1, errBadJSON
	}
	var mant uint64
	digits := 0
	if p.b[p.i] == '0' {
		p.i++
		if p.i < len(p.b) && p.b[p.i] >= '0' && p.b[p.i] <= '9' {
			return -1, errBadJSON
		}
	} else {
		for p.i < len(p.b) && p.b[p.i] >= '0' && p.b[p.i] <= '9' {
			if digits < 15 {
				mant = mant*10 + uint64(p.b[p.i]-'0')
			}
			digits++
			p.i++
		}
	}
	frac := 0
	if p.i < len(p.b) && p.b[p.i] == '.' {
		p.i++
		fstart := p.i
		for p.i < len(p.b) && p.b[p.i] >= '0' && p.b[p.i] <= '9' {
			if digits < 15 {
				mant = mant*10 + uint64(p.b[p.i]-'0')
			}
			digits++
			frac++
			p.i++
		}
		if p.i == fstart {
			return -1, errBadJSON
		}
	}
	hasExp := false
	if p.i < len(p.b) && (p.b[p.i] == 'e' || p.b[p.i] == 'E') {
		hasExp = true
		p.i++
		if p.i < len(p.b) && (p.b[p.i] == '+' || p.b[p.i] == '-') {
			p.i++
		}
		estart := p.i
		for p.i < len(p.b) && p.b[p.i] >= '0' && p.b[p.i] <= '9' {
			p.i++
		}
		if p.i == estart {
			return -1, errBadJSON
		}
	}
	if !hasExp && digits <= 15 && frac < len(pow10) {
		f := float64(mant)
		if frac > 0 {
			f /= pow10[frac]
		}
		if neg {
			f = -f
		}
		return p.addNode(Val{Kind: ValNum, Num: f}), nil
	}
	f, err := strconv.ParseFloat(string(p.b[start:p.i]), 64)
	if err != nil {
		return -1, errBadJSON
	}
	return p.addNode(Val{Kind: ValNum, Num: f}), nil
}
