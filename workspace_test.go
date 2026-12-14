package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestWorkspaceRequiresShebangBeforeStaging(t *testing.T) {
	home, body := t.TempDir(), t.TempDir()
	if err := syncWorkspace(home, body, nil); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(body, "commands", "sweep.py")
	for _, prefix := range []string{"", "#!/usr/bin/env python3\n", "\n#!/usr/bin/env python3\n"} {
		if err := os.WriteFile(path, []byte(prefix+"import json\n"), 0755); err != nil {
			t.Fatal(err)
		}
		err := stageWorkspace(body, home, nil)
		if strings.HasPrefix(prefix, "#!") {
			if err != nil {
				t.Fatal(err)
			}
			if err := syncWorkspace(home, body, nil); err != nil {
				t.Fatal(err)
			}
		} else if err == nil || !strings.Contains(err.Error(), "sweep.py: missing shebang") || !strings.Contains(err.Error(), "python3") {
			t.Fatalf("prefix %q: %v", prefix, err)
		}
	}
}

func TestWorkspaceScriptEditsKeepDeclarations(t *testing.T) {
	dir := t.TempDir()
	home, body := filepath.Join(dir, "home"), filepath.Join(dir, "body")
	if _, err := self(home, []byte("#!/bin/sh\ntrue\n"), "make", "command", "counter", "count", "--atomic", "--stdin", "--consumes", "counter.value"); err != nil {
		t.Fatal(err)
	}
	batch := `{"name":"view.declared","payload":{"name":"total","summary":"count","consumes":["counter.value"],"brief":{"order":5,"max_bytes":512}}}
{"name":"script.authored","payload":{"type":"view","name":"total","script":"#!/bin/sh\ncat\n"}}
`
	if _, err := self(home, []byte(batch), "hear"); err != nil {
		t.Fatal(err)
	}
	if err := syncWorkspace(home, body, nil); err != nil {
		t.Fatal(err)
	}
	script := "#!/bin/sh\necho changed"
	caps := map[string]string{"command": "counter", "view": "total"}
	for kind, name := range caps {
		if err := os.WriteFile(filepath.Join(body, kind+"s", name), []byte(script+"\n"), 0755); err != nil {
			t.Fatal(err)
		}
	}
	if err := stageWorkspace(body, home, nil); err != nil {
		t.Fatal(err)
	}
	for kind, name := range caps {
		if got := read(t, filepath.Join(home, "cap", kind, name, "run")); got != script {
			t.Errorf("%s installed %q", kind, got)
		}
		if ds := events(t, dir, kind+".declared"); len(ds) != 1 {
			t.Errorf("script edit redeclared %s: %v", name, ds)
		}
	}
}

func TestWorkspaceProtocolChangePreservesOpaqueDeclaration(t *testing.T) {
	dir := t.TempDir()
	home, body := filepath.Join(dir, "home"), filepath.Join(dir, "body")
	batch := `{"name":"command.declared","payload":{"name":"nested/counter","summary":"count","resident":"jsonl","consumes":["counter.value"],"extension":{"size":23}}}
{"name":"script.authored","payload":{"type":"command","name":"nested/counter","script":"#!/bin/sh\ncat\n"}}
`
	if _, err := self(home, []byte(batch), "hear"); err != nil {
		t.Fatal(err)
	}
	if err := syncWorkspace(home, body, nil); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(body, "commands", "nested", "counter")
	if err := os.WriteFile(path, []byte("#!/bin/sh\n# resident: shm\ncat\n"), 0755); err != nil {
		t.Fatal(err)
	}
	if err := stageWorkspace(body, home, nil); err != nil {
		t.Fatal(err)
	}
	ds := events(t, dir, "command.declared")
	if len(ds) != 2 || ds[1]["resident"] != "shm" || ds[1]["extension"].(map[string]any)["size"] != 23.0 || ds[1]["consumes"].([]any)[0] != "counter.value" {
		t.Fatal(ds)
	}
	if err := os.Remove(path); err != nil {
		t.Fatal(err)
	}
	if err := stageWorkspace(body, home, nil); err != nil {
		t.Fatal(err)
	}
	if got := events(t, dir, "capability.retired"); len(got) != 1 || got[0]["name"] != "nested/counter" || got[0]["type"] != "command" {
		t.Fatal(got)
	}
}

func TestWorkspaceResidentScriptEdit(t *testing.T) {
	dir := t.TempDir()
	home, body := filepath.Join(dir, "home"), filepath.Join(dir, "body")
	if _, err := self(home, []byte("#!/bin/sh\ncat\n"), "make", "command", "stream", "stream", "--resident", "jsonl"); err != nil {
		t.Fatal(err)
	}
	if err := syncWorkspace(home, body, nil); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(body, "commands", "stream"), []byte("#!/bin/sh\nexec cat\n"), 0755); err != nil {
		t.Fatal(err)
	}
	if err := stageWorkspace(body, home, nil); err != nil {
		t.Fatal(err)
	}
	if ds := events(t, dir, "command.declared"); len(ds) != 1 || ds[0]["resident"] != "jsonl" {
		t.Fatalf("resident declaration changed: %v", ds)
	}
}
