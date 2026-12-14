package main

import (
	"fmt"
	"strings"
	"testing"
)

func TestBoundedWake(t *testing.T) {
	a, err := open(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	var batch []byte
	for i := range 100 {
		batch = append(batch, event("intent.declared", map[string]string{"name": fmt.Sprintf("task-%d", i), "summary": "inspect results", "description": strings.Repeat("detail", 100)})...)
	}
	if _, err := self(a.home, batch, "hear"); err != nil {
		t.Fatal(err)
	}
	s := &session{try: a.home, notice: notice{why: "check intent/task-99", evidence: "exact evidence", state: []byte(`{"t":42}`)}}
	p := a.buildPrompt(s)
	for _, want := range []string{s.why, s.evidence, string(s.state), "- intent/task-99 — inspect results", "self brief intent/"} {
		if !strings.Contains(p, want) {
			t.Errorf("missing %s", want)
		}
	}
	if len(p) >= 16000 || strings.Contains(p, "Continuous control:") || strings.Contains(p, "detaildetail") {
		t.Errorf("expanded backlog or tutorial: %d bytes", len(p))
	}
	s.cause = causeSurprised
	if !strings.Contains(a.buildPrompt(s), "Continuous control:") {
		t.Error("missing control guidance after surprise")
	}
}
