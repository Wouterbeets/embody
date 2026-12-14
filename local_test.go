package main

import (
	"path/filepath"
	"testing"
	"time"
)

func TestLocalHistoryExcludesLearnedRecords(t *testing.T) {
	dir := t.TempDir()
	home := filepath.Join(dir, "home")
	wire := `{"name":"peer","intent":"inspect","record":[
{"name":"embody.sent","payload":{"counted":true}},
{"name":"embody.skill","payload":{"skill_score":{"reflex":"foo","skill":"jump","rev":"other","kept":100}}},
{"name":"embody.scored","payload":{"reflex":"foo","kept":100,"rev":"other","attempts":[{"skill":"jump","result":"kept","steps":2}]}}]}`
	if _, err := self(home, []byte(wire), "learn", "-"); err != nil {
		t.Fatal(err)
	}
	if _, err := self(home, event("embody.sent", map[string]bool{"counted": true}), "hear"); err != nil {
		t.Fatal(err)
	}
	a, err := open(dir)
	if err != nil {
		t.Fatal(err)
	}
	if len(a.skills) != 0 {
		t.Errorf("peer skills: %v", a.skills)
	}
	if sent, err := sentSince(home, time.Time{}); err != nil || len(sent) != 1 {
		t.Errorf("counted sends: %v, %v", sent, err)
	}
	if ledger, err := self(home, nil, "view", "ledger"); err != nil || len(ledger) != 0 {
		t.Errorf("ledger: %s, %v", ledger, err)
	}
}
