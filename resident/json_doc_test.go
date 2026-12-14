package resident

import (
	"encoding/json"
	"math"
	"testing"
)

func TestStateParseParity(t *testing.T) {
	line := []byte(`{"t":1234,"x":-0.12345,"sci":1.5e-3,"big":123456789012345678,"ok":true,"no":false,"nil":null,"s":"hello","esc":"a \"quoted\" \n \u0041","q":[0.1,-0.2,3],"nested":{"a":{"b":[10,20]}},"dup":1,"dup":2,"emptyObj":{},"emptyArr":[]}`)
	var s State
	if err := s.Parse(line); err != nil {
		t.Fatalf("Parse failed: %v", err)
	}
	var m map[string]any
	if err := json.Unmarshal(line, &m); err != nil {
		t.Fatal(err)
	}
	for _, key := range []string{"t", "x", "sci", "big", "ok", "no", "dup", "q.0", "q.1", "q.2", "nested.a.b.0", "nested.a.b.1"} {
		v, ok := s.LookupSteps(CompilePath(key))
		if !ok {
			t.Fatalf("missing %s", key)
		}
		got, gok := v.Number()
		mv, mok := Lookup(m, splitDots(key))
		want, wok := Number(mv)
		if gok != wok || !mok || math.Abs(got-want) > 1e-12*max(1, math.Abs(want)) {
			t.Fatalf("%s: got (%v,%v), want (%v,%v)", key, got, gok, want, wok)
		}
	}
	if v, ok := s.LookupKey("esc"); !ok || string(v.Str) != "a \"quoted\" \n A" {
		t.Fatalf("escaped string: got %q (%v)", v.Str, ok)
	}
	if v, ok := s.LookupKey("nil"); !ok || v.Kind != ValNull || v.Truthy() {
		t.Fatalf("null: %+v %v", v, ok)
	}
	if v, ok := s.LookupKey("emptyObj"); !ok || v.Truthy() {
		t.Fatalf("emptyObj should be falsy: %+v", v)
	}
	if v, ok := s.LookupKey("emptyArr"); !ok || v.Truthy() {
		t.Fatalf("emptyArr should be falsy: %+v", v)
	}
	if v, ok := s.LookupKey("q"); !ok || !v.Truthy() {
		t.Fatalf("q should be truthy: %+v", v)
	}
	for _, bad := range []string{"", "[]", "123", "{", `{"a":}`, `{"a":01}`, `{"a":1.}`, `{"a":1e}`, `{"a":1} extra`, `{"a":"unterminated`, `{"a":truee}`} {
		if err := s.Parse([]byte(bad)); err == nil {
			t.Fatalf("expected error for %q", bad)
		}
	}
}

func splitDots(s string) []string {
	steps := CompilePath(s)
	out := make([]string, len(steps))
	for i, st := range steps {
		out[i] = st.Key
	}
	return out
}

func BenchmarkStateParseRobo(b *testing.B) {
	line := []byte(`{"t":1234,"x":1.23456,"y":-0.12345,"z":0.85123,"vx":0.51234,"vy":-0.01234,"vz":0.00123,"roll":0.02123,"pitch":-0.03456,"yaw":0.11234,"wx":0.05,"wy":-0.04,"wz":0.01,"q":[0.1,-0.2,0.3,-0.4,0.5,-0.6,0.1,-0.2,0.3,-0.4,0.5,-0.6],"dq":[0.01,-0.02,0.03,-0.04,0.05,-0.06,0.01,-0.02,0.03,-0.04,0.05,-0.06],"contact":[1,0],"goal":[5.0,0.0],"status":"ok"}`)
	var s State
	_ = s.Parse(line)
	b.ReportAllocs()
	b.ResetTimer()
	for range b.N {
		if err := s.Parse(line); err != nil {
			b.Fatal(err)
		}
	}
}
