package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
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

func (a *agent) wake(why string, state []byte) bool {
	if !exists(filepath.Join(a.dir, "mind")) || exists(filepath.Join(a.dir, "off-mind")) {
		return false
	}
	a.flush()
	retries := 1
	if a.limits.Retries != nil {
		retries = *a.limits.Retries
	}
	refused := ""
	for attempt := 0; attempt <= retries; attempt++ {
		today, _ := filepath.Glob(filepath.Join(a.runs, time.Now().UTC().Format("20060102")+"T*.mind"))
		if a.limits.MindPerDay > 0 && len(today) >= a.limits.MindPerDay {
			a.record("saa.refused", map[string]any{"why": fmt.Sprintf("the mind was already woken %d times today", len(today))})
			return false
		}
		a.record("saa.woke", map[string]any{"why": why, "state": json.RawMessage(state), "refused": refused})
		var installed bool
		if installed, refused = a.think(why, state, refused); installed {
			return true
		}
		if refused == "" {
			return false
		}
	}
	return false
}

func (a *agent) think(why string, state []byte, refused string) (bool, string) {
	try := filepath.Join(a.dir, "try")
	os.RemoveAll(try)
	if out, err := exec.Command("cp", "-a", a.home, try).CombinedOutput(); err != nil {
		fmt.Fprintf(os.Stderr, "saa: copy the body: %s\n", out)
		return false, ""
	}
	before, _ := os.Stat(filepath.Join(try, "events.jsonl"))
	_, graphBefore, _ := readGraph(a.home)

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
	env := append(os.Environ(), "SELF_HOME="+try, "SAA_LIVE="+a.home, "SAA_DIR="+a.dir)
	if exe, err := os.Executable(); err == nil {
		env = append(env, "PATH="+filepath.Dir(exe)+":"+os.Getenv("PATH"))
	}
	if out, err := a.spawn([]string{filepath.Join(a.dir, "mind")}, env, []byte(prompt.String()), duration(a.limits.MindTimeout, 20*time.Minute), log); err != nil {
		a.record("saa.refused", map[string]any{"why": "the mind failed: " + err.Error() + " " + tail(out, 300)})
		return false, ""
	}

	delta := func() candidate {
		raw, _ := os.ReadFile(filepath.Join(try, "events.jsonl"))
		return parseCandidate(raw[before.Size():])
	}
	c := delta()
	if len(c.lines) == 0 {
		return false, ""
	}
	refuse := func(why string) (bool, string) {
		a.record("saa.refused", map[string]any{"why": why, "names": c.names})
		return false, why
	}
	if c.bad != "" {
		return refuse(c.bad)
	}
	for _, x := range c.experiments {
		if why := a.experiment(x, env); why != "" {
			return refuse(why)
		}
	}
	if len(c.experiments) > 0 {
		if c = delta(); c.bad != "" {
			return refuse(c.bad)
		}
	}
	for _, name := range c.commands {
		path := filepath.Join(try, "cap", "command", name, "run")
		if script, _ := os.ReadFile(path); bytes.Contains(script, []byte("SAA_BUILD_ONLY")) {
			if out, err := a.spawn([]string{path}, append(env, "SAA_BUILD_ONLY=1"), nil, 15*time.Minute, nil); err != nil {
				return refuse(fmt.Sprintf("%s does not build: %s", name, tail(out, 800)))
			}
		}
	}
	if why := a.gates(try, c.commands, env); why != "" {
		return refuse(why)
	}
	if _, graphNow, _ := readGraph(a.home); graphNow != graphBefore {
		return refuse("the body changed while the mind was working")
	}
	if _, err := self(a.home, c.lines, "hear"); err != nil {
		return refuse(err.Error())
	}
	builds, _ := filepath.Glob(filepath.Join(try, "cap", "build", "*"))
	if len(builds) > 0 {
		os.MkdirAll(filepath.Join(a.home, "cap", "build"), 0o755)
		exec.Command("cp", append(append([]string{"-an"}, builds...), filepath.Join(a.home, "cap", "build"))...).Run()
	}
	a.record("saa.installed", map[string]any{"names": c.names, "why": why})
	for _, name := range c.commands {
		delete(a.deopted, name)
		delete(a.tampered, name)
		a.misses[name] = 0
	}
	if err := a.load(); err != nil {
		fmt.Fprintln(os.Stderr, "saa:", err)
	}
	return true, ""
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
		case "saa.experiment":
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

func (a *agent) experiment(x experiment, env []string) string {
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
	a.record("saa.experimented", map[string]any{"name": x.Name, "ok": ok, "expect": x.Expect, "result": result, "output": log.Name()})
	if ok {
		return ""
	}
	return fmt.Sprintf("experiment %s (%s) expected %v and got %s; full output in %s", x.Name, x.Why, x.Expect, tail(out, 600), log.Name())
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
				genv = append(append([]string{}, env...), "SAA_REFLEX="+name,
					"SAA_CANDIDATE="+filepath.Join(try, "cap", "command", name, "run"), "SAA_PREV="+a.path(name))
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
			a.record("saa.reverted", map[string]any{"name": name})
			return nil
		}
	}
	return fmt.Errorf("%s has no earlier version", name)
}
