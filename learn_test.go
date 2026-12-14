package main

import (
	"encoding/json"
	"path/filepath"
	"strings"
	"testing"
)

func TestInstallLearnedAccount(t *testing.T) {
	a, err := open(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	s := &session{try: filepath.Join(a.dir, "try"), body: a.body}
	s.offset, s.graphBefore, err = a.syncTry(s.try)
	if err != nil {
		t.Fatal(err)
	}
	if err := syncWorkspace(s.try, s.body, nil); err != nil {
		t.Fatal(err)
	}
	peer := t.TempDir()
	if _, err := self(peer, event("example.observed", map[string]bool{"ok": true}), "hear"); err != nil {
		t.Fatal(err)
	}
	wire, err := self(peer, nil, "give", "example.", "-")
	if err != nil {
		t.Fatal(err)
	}
	var delivery struct {
		Record []struct {
			ID string `json:"id"`
		} `json:"record"`
	}
	if err := json.Unmarshal(wire, &delivery); err != nil {
		t.Fatal(err)
	}
	t.Setenv("SELF_RETAIN_WIRE", "1")
	if _, err := self(s.try, wire, "learn", "-"); err != nil {
		t.Fatal(err)
	}
	t.Setenv("SELF_RETAIN_WIRE", "")
	retained := strings.Contains(read(t, filepath.Join(s.try, "events.jsonl")), `"wire":`)
	if c, _ := a.install(s); c == nil || c.bad != "" {
		t.Fatalf("install: %+v", c)
	}
	log := read(t, filepath.Join(a.home, "events.jsonl"))
	if len(events(t, a.dir, "example.observed")) != 1 || !strings.Contains(log, `"via":"learn:example"`) || !strings.Contains(log, `"origin":"`+delivery.Record[0].ID+`"`) {
		t.Error("apply lost the learned observation or its source")
	}
	if _, err := self(a.home, wire, "learn", "-"); err != nil {
		t.Fatal(err)
	}
	if got := events(t, a.dir, "example.observed"); len(got) != 1 {
		t.Fatalf("redelivery left %d observations", len(got))
	}
	if retained && read(t, filepath.Join(a.home, "events.jsonl")) != log {
		t.Fatal("replaying a retained delivery changed live history")
	}
}

func TestStagedClaimsCannotStampLocalProvenance(t *testing.T) {
	c := parseCandidate([]byte(`{"name":"example.local","origin":"claimed","via":"hear","payload":{}}
{"name":"example.foreign","origin":"claimed","via":"learn:peer","payload":{}}`))
	if got := string(c.lines); strings.Contains(got, "claimed") || strings.Contains(got, "foreign") || !strings.Contains(got, "example.local") {
		t.Fatalf("unsafe hear batch: %s", got)
	}
}
