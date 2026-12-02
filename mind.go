package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"maps"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"syscall"
	"time"
)

type candidate struct {
	lines       []byte
	names       []string
	commands    []string
	experiments []experiment
	bad         string
}

type experiment struct {
	Name    string   `json:"name"`
	Cmd     string   `json:"cmd"`
	Expect  []string `json:"expect"`
	Timeout string   `json:"timeout"`
	Why     string   `json:"why"`
}

func duration(s string, fallback time.Duration) time.Duration {
	if d, err := time.ParseDuration(s); err == nil && d > 0 {
		return d
	}
	return fallback
}

type thought struct {
	why, refused string
	state        []byte
	attempt      int
	try          string
	graphBefore  string
	c            candidate
	bad          string
	notes        []byte
}

func (a *agent) mindful() bool {
	return exists(filepath.Join(a.dir, "mind")) && !exists(filepath.Join(a.dir, "off-mind")) && !exists(filepath.Join(a.dir, "off"))
}

func (a *agent) retries() int {
	if a.limits.Retries != nil {
		return *a.limits.Retries
	}
	return 1
}

func (a *agent) announce(why string, state []byte, refused string) bool {
	a.flush()
	today, _ := filepath.Glob(filepath.Join(a.runs, time.Now().UTC().Format("20060102")+"T*.mind"))
	if a.limits.MindPerDay > 0 && len(today) >= a.limits.MindPerDay {
		a.record("embody.refused", map[string]any{"why": fmt.Sprintf("the mind was already woken %d times today", len(today))})
		return false
	}
	a.record("embody.woke", map[string]any{"why": why, "state": json.RawMessage(state), "refused": refused})
	a.lastWake = a.step
	return true
}

func (a *agent) wake(why string, state []byte) bool {
	if !a.mindful() {
		return false
	}
	if a.thinking != nil {
		a.commit(<-a.thinking)
		a.thinking = nil
		why, a.later = a.later+why, ""
	}
	refused := ""
	for attempt := 0; attempt <= a.retries(); attempt++ {
		if !a.announce(why, state, refused) {
			return false
		}
		t := a.prepare(why, state, refused, attempt)
		if a.commit(t) {
			return true
		}
		if refused = t.bad; refused == "" {
			return false
		}
	}
	return false
}

func (a *agent) call(why string, state []byte) {
	if a.limits.Patient {
		a.wake(why, state)
		return
	}
	if a.thinking != nil {
		if !strings.Contains(a.later, why) {
			a.later += why + "\n"
		}
		a.laterState = append([]byte(nil), state...)
		return
	}
	if !a.mindful() || !a.announce(why, state, "") {
		return
	}
	a.think(why, append([]byte(nil), state...), "", 0)
}

func (a *agent) think(why string, state []byte, refused string, attempt int) {
	a.thinking = make(chan *thought, 1)
	go func(ch chan *thought) { ch <- a.prepare(why, state, refused, attempt) }(a.thinking)
}

func (a *agent) settle(wait bool) {
	if a.thinking == nil {
		return
	}
	var t *thought
	if wait {
		t = <-a.thinking
	} else {
		select {
		case t = <-a.thinking:
		default:
			return
		}
	}
	a.thinking = nil
	if !a.commit(t) && t.bad != "" && t.attempt < a.retries() && a.announce(t.why, t.state, t.bad) {
		a.think(t.why, t.state, t.bad, t.attempt+1)
	} else if why := strings.TrimSpace(a.later); why != "" {
		a.later = ""
		a.call(why, a.laterState)
	}
}

func (a *agent) prepare(why string, state []byte, refused string, attempt int) *thought {
	t := &thought{why: why, state: state, refused: refused, attempt: attempt, try: filepath.Join(a.dir, "try")}
	os.RemoveAll(t.try)
	os.MkdirAll(t.try, 0o755)
	entries, _ := os.ReadDir(a.home)
	for _, entry := range entries {
		if slices.Contains(a.limits.TrySkip, entry.Name()) {
			continue
		}
		if out, err := exec.Command("cp", "-a", filepath.Join(a.home, entry.Name()), t.try).CombinedOutput(); err != nil {
			t.notes = event("embody.refused", map[string]any{"why": "could not copy the body: " + tail(out, 300)})
			return t
		}
	}
	before, _ := os.Stat(filepath.Join(t.try, "events.jsonl"))
	_, t.graphBefore, _ = readGraph(a.home)

	var prompt strings.Builder
	prompt.WriteString(lesson)
	if goal, err := os.ReadFile(filepath.Join(a.dir, "goal.md")); err == nil {
		fmt.Fprintf(&prompt, "\n## The goal\n\n%s\n", strings.TrimSpace(string(goal)))
	}
	fmt.Fprintf(&prompt, "\n## Why you were woken\n\n%s\n\nThe state at that moment:\n\n%s\n", why, state)
	if refused != "" {
		fmt.Fprintf(&prompt, "\n## Your last change was refused\n\n%s\n\nNothing from it was installed. Your files in this folder are still here.\n", refused)
	}
	prompt.WriteString("\nStart by running `self` to see the body.\n")

	session := filepath.Join(a.runs, time.Now().UTC().Format("20060102T150405.000")+".mind")
	os.WriteFile(strings.TrimSuffix(session, ".mind")+".prompt", []byte(prompt.String()), 0o644)
	log, _ := os.Create(session)
	defer log.Close()
	env := append(os.Environ(), "SELF_HOME="+t.try, "EMBODY_LIVE="+a.home, "EMBODY_DIR="+a.dir)
	if exe, err := os.Executable(); err == nil {
		env = append(env, "PATH="+filepath.Dir(exe)+":"+os.Getenv("PATH"))
	}
	if out, err := a.spawn([]string{filepath.Join(a.dir, "mind")}, env, []byte(prompt.String()), duration(a.limits.MindTimeout, 20*time.Minute), log); err != nil {
		t.notes = event("embody.refused", map[string]any{"why": "the mind failed: " + err.Error() + " " + tail(out, 300)})
		return t
	}

	delta := func() candidate {
		raw, _ := os.ReadFile(filepath.Join(t.try, "events.jsonl"))
		return parseCandidate(raw[before.Size():])
	}
	t.c = delta()
	if len(t.c.lines) == 0 {
		return t
	}
	if t.bad = t.c.bad; t.bad != "" {
		return t
	}
	for _, x := range t.c.experiments {
		note, why := a.experiment(x, env)
		t.notes = append(t.notes, note...)
		if why != "" {
			t.bad = why
			return t
		}
	}
	if len(t.c.experiments) > 0 {
		t.c = delta()
		if t.bad = t.c.bad; t.bad != "" {
			return t
		}
	}
	for _, name := range t.c.commands {
		path := filepath.Join(t.try, "cap", "command", name, "run")
		if script, _ := os.ReadFile(path); bytes.Contains(script, []byte("EMBODY_BUILD_ONLY")) {
			if out, err := a.spawn([]string{path}, append(env, "EMBODY_BUILD_ONLY=1"), nil, 15*time.Minute, nil); err != nil {
				t.bad = fmt.Sprintf("%s does not build: %s", name, tail(out, 800))
				return t
			}
		}
	}
	t.bad = a.gates(t.try, t.c.commands, env)
	return t
}

func (a *agent) commit(t *thought) bool {
	if len(t.notes) > 0 {
		a.pending = append(a.pending, t.notes...)
		a.flush()
	}
	if len(t.c.lines) == 0 {
		return false
	}
	refuse := func(why string) bool {
		t.bad = why
		a.record("embody.refused", map[string]any{"why": why, "names": t.c.names})
		return false
	}
	if t.bad != "" {
		return refuse(t.bad)
	}
	if _, graphNow, _ := readGraph(a.home); graphNow != t.graphBefore {
		return refuse("the body changed while the mind was working")
	}
	if _, err := self(a.home, t.c.lines, "hear"); err != nil {
		return refuse(err.Error())
	}
	builds, _ := filepath.Glob(filepath.Join(t.try, "cap", "build", "*"))
	if len(builds) > 0 {
		os.MkdirAll(filepath.Join(a.home, "cap", "build"), 0o755)
		exec.Command("cp", append(append([]string{"-an"}, builds...), filepath.Join(a.home, "cap", "build"))...).Run()
	}
	a.record("embody.installed", map[string]any{"names": t.c.names, "why": t.why})
	for _, name := range t.c.commands {
		delete(a.deopted, name)
		delete(a.tampered, name)
		a.misses[name] = 0
		a.pool.Drop(name)
		maps.DeleteFunc(a.owed, func(key string, _ *belief) bool { return strings.HasPrefix(key, name+"\x00") })
		maps.DeleteFunc(a.surprised, func(key string, _ bool) bool { return strings.HasPrefix(key, name+"\x00") })
	}
	if err := a.load(); err != nil {
		fmt.Fprintln(os.Stderr, "embody:", err)
	}
	return true
}

func tail(b []byte, n int) string {
	b = bytes.TrimSpace(b)
	if len(b) > n {
		b = b[len(b)-n:]
	}
	return string(b)
}

func (a *agent) spawn(argv []string, env []string, stdin []byte, timeout time.Duration, log *os.File) ([]byte, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	c := exec.CommandContext(ctx, argv[0], argv[1:]...)
	c.Dir = a.work
	c.Env = env
	c.Stdin = bytes.NewReader(stdin)
	c.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	c.Cancel = func() error { return syscall.Kill(-c.Process.Pid, syscall.SIGKILL) }
	c.WaitDelay = 5 * time.Second
	var out bytes.Buffer
	c.Stdout, c.Stderr = io.Writer(&out), io.Writer(&out)
	if log != nil {
		both := io.MultiWriter(&out, log)
		c.Stdout, c.Stderr = both, both
	}
	err := c.Run()
	if ctx.Err() != nil {
		return out.Bytes(), fmt.Errorf("%s was stopped after %v", filepath.Base(argv[0]), timeout)
	}
	if err != nil {
		return out.Bytes(), fmt.Errorf("run %s: %w", filepath.Base(argv[0]), err)
	}
	return out.Bytes(), nil
}

func parseCandidate(added []byte) candidate {
	var c candidate
	for _, raw := range bytes.Split(added, []byte("\n")) {
		var e struct {
			Name    string          `json:"name"`
			Payload json.RawMessage `json:"payload"`
		}
		if json.Unmarshal(raw, &e) != nil || e.Name == "" || e.Name == "script.rejected" {
			continue
		}
		switch e.Name {
		case "script.installed":
			var s struct {
				Type   string `json:"type"`
				Name   string `json:"name"`
				Script string `json:"script"`
			}
			json.Unmarshal(e.Payload, &s)
			head := s.Script
			if len(head) > 4000 {
				head = head[:4000]
			}
			for _, l := range strings.Split(head, "\n") {
				if l != "" && !strings.HasPrefix(l, "#") {
					break
				}
				if headerish.MatchString(l) && !header.MatchString(l) {
					c.bad = fmt.Sprintf("%s: cannot read the header line %q; write it as \"# when: <guards>\"", s.Name, l)
				}
			}
			e.Name = "script.authored"
			e.Payload, _ = json.Marshal(s)
			c.names = append(c.names, s.Type+"/"+s.Name)
			if s.Type == "command" {
				c.commands = append(c.commands, s.Name)
			}
		case "embody.experiment":
			var x experiment
			if json.Unmarshal(e.Payload, &x) == nil && x.Cmd != "" {
				c.experiments = append(c.experiments, x)
			}
		}
		line, _ := json.Marshal(e)
		c.lines = append(c.lines, append(line, '\n')...)
	}
	return c
}

func (a *agent) experiment(x experiment, env []string) ([]byte, string) {
	log, _ := os.Create(filepath.Join(a.runs, time.Now().UTC().Format("20060102T150405.000")+"."+strings.ReplaceAll(x.Name, "/", "_")+".experiment"))
	defer log.Close()
	out, err := a.spawn([]string{"sh", "-c", x.Cmd}, env, nil, duration(x.Timeout, 30*time.Minute), log)
	result := map[string]any{}
	lines := bytes.Split(bytes.TrimSpace(out), []byte("\n"))
	for i := len(lines) - 1; i >= 0; i-- {
		if json.Unmarshal(lines[i], &result) == nil && len(result) > 0 {
			break
		}
	}
	result["exit"] = 0.0
	if err != nil {
		result["exit"] = 1.0
	}
	ok := err == nil
	if len(x.Expect) > 0 {
		ok = holds(x.Expect, result)
	}
	note := event("embody.experimented", map[string]any{"name": x.Name, "ok": ok, "expect": x.Expect, "result": result, "output": log.Name()})
	if ok {
		return note, ""
	}
	return note, fmt.Sprintf("experiment %s (%s) expected %v and got %s; full output in %s", x.Name, x.Why, x.Expect, tail(out, 600), log.Name())
}

func (a *agent) gates(try string, commands []string, env []string) string {
	entries, _ := os.ReadDir(filepath.Join(a.dir, "gate"))
	if len(commands) == 0 {
		commands = []string{""}
	}
	for _, entry := range entries {
		for _, name := range commands {
			genv := env
			if name != "" {
				genv = append(append([]string{}, env...), "EMBODY_REFLEX="+name,
					"EMBODY_CANDIDATE="+filepath.Join(try, "cap", "command", name, "run"), "EMBODY_PREV="+a.path(name))
			}
			log, _ := os.Create(filepath.Join(a.runs, time.Now().UTC().Format("20060102T150405.000")+"."+entry.Name()+".gate"))
			out, err := a.spawn([]string{filepath.Join(a.dir, "gate", entry.Name())}, genv, nil, duration(a.limits.GateTimeout, 30*time.Minute), log)
			log.Close()
			if err != nil {
				return fmt.Sprintf("gate %s refused %s: %s", entry.Name(), name, tail(out, 1200))
			}
		}
	}
	return ""
}

func (a *agent) revert(name string) error {
	scripts, err := installedScripts(a.home)
	if err != nil {
		return fmt.Errorf("find earlier versions of %s: %w", name, err)
	}
	versions := scripts[name]
	for i := len(versions) - 2; i >= 0; i-- {
		if versions[i] != versions[len(versions)-1] {
			if _, err := self(a.home, event("script.authored", map[string]any{"type": "command", "name": name, "script": versions[i]}), "hear"); err != nil {
				return fmt.Errorf("reinstall %s: %w", name, err)
			}
			a.record("embody.reverted", map[string]any{"name": name})
			return nil
		}
	}
	return fmt.Errorf("%s has no earlier version", name)
}
