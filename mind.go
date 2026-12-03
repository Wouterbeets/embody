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
	declaredCmd map[string]bool
	retired     map[string]bool
	resProto    map[string]string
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
	a.lastWakeAt = time.Now()
	return true
}

func (a *agent) popLater() (string, []byte) {
	if len(a.later) == 0 {
		return "", nil
	}
	var whys []string
	var st []byte
	for _, n := range a.later {
		if n.why != "" && !slices.Contains(whys, n.why) {
			whys = append(whys, n.why)
		}
		if len(n.state) > 0 {
			st = n.state
		}
	}
	a.later = nil
	return strings.Join(whys, "\n"), st
}

func (a *agent) pruneLater(updated []string) {
	kept := a.later[:0]
	for _, n := range a.later {
		if n.source == "_timer" || n.source == "_empty" || n.source == "_sense" || slices.Contains(updated, n.source) {
			continue
		}
		kept = append(kept, n)
	}
	a.later = kept
}

func (a *agent) wake(why string, state []byte) bool {
	if !a.mindful() {
		return false
	}
	if a.thinking != nil {
		a.commit(<-a.thinking)
		a.thinking = nil
		if prev, _ := a.popLater(); prev != "" {
			why = prev + "\n" + why
		}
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
	a.callFrom("", why, state, false)
}

func (a *agent) callFrom(source, why string, state []byte, urgent bool) {
	if a.limits.WarmMind {
		a.warmNotify(source, why, state, urgent)
		return
	}
	if a.limits.Patient {
		a.wake(why, state)
		return
	}
	if a.thinking != nil {
		rev := ""
		if e := a.graph[source]; e != nil {
			rev = e.rev
		}
		st := append([]byte(nil), state...)
		replaced := false
		for i := range a.later {
			if source != "" && a.later[i].source == source {
				a.later[i] = wakeNotice{source: source, rev: rev, why: why, state: st}
				replaced = true
				break
			}
			if source == "" && a.later[i].why == why {
				a.later[i].state = st
				replaced = true
				break
			}
		}
		if !replaced {
			a.later = append(a.later, wakeNotice{source: source, rev: rev, why: why, state: st})
			a.record("embody.alert", map[string]any{"source": source, "why": why, "state": json.RawMessage(state), "step": a.step})
		}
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
	} else if why, st := a.popLater(); why != "" {
		a.call(why, st)
	}
}

func (a *agent) buildPrompt(tryDir, why string, state []byte, refused string, warm bool) string {
	var prompt strings.Builder
	if arrival, err := self(tryDir, nil); err == nil && len(bytes.TrimSpace(arrival)) > 0 {
		prompt.Write(bytes.TrimSpace(arrival))
		prompt.WriteString("\n\n")
	}
	if list, err := self(tryDir, nil, "brief", "intent/"); err == nil {
		for _, line := range strings.Split(string(list), "\n") {
			line = strings.TrimSpace(line)
			if !strings.HasPrefix(line, "- intent/") {
				continue
			}
			fields := strings.Fields(line[2:])
			if len(fields) == 0 {
				continue
			}
			if detail, err := self(tryDir, nil, "brief", fields[0]); err == nil && len(bytes.TrimSpace(detail)) > 0 {
				prompt.Write(bytes.TrimSpace(detail))
				prompt.WriteString("\n\n")
			}
		}
	}
	prompt.WriteString(lesson)
	fmt.Fprintf(&prompt, "\n## Why you were woken\n\n%s\n\nThe state at that moment:\n\n%s\n", why, state)
	if refused != "" {
		fmt.Fprintf(&prompt, "\n## Your last change was refused\n\n%s\n\nNothing from it was installed. Your files in this folder are still here.\n", refused)
	}
	if warm {
		prompt.WriteString("\nYou are running as a **warm mind**: stage changes in `try` (`SELF_HOME`), call `embody apply` to check and hot-swap live without losing working memory, and call `embody sleep \"<note>\"` once your body meets its open intents cleanly. Live surprises from your body arrive directly in this conversation.\n")
	}
	return prompt.String()
}

func (a *agent) validateThought(t *thought, beforeSize int64, env []string) {
	delta := func() candidate {
		raw, _ := os.ReadFile(filepath.Join(t.try, "events.jsonl"))
		if int64(len(raw)) <= beforeSize {
			return parseCandidate(nil)
		}
		return parseCandidate(raw[beforeSize:])
	}
	if len(t.c.lines) == 0 {
		return
	}
	if t.bad = t.c.bad; t.bad != "" {
		return
	}
	for _, x := range t.c.experiments {
		note, why := a.experiment(x, env)
		t.notes = append(t.notes, note...)
		if why != "" {
			t.bad = why
			return
		}
	}
	if len(t.c.experiments) > 0 {
		t.c = delta()
		if t.bad = t.c.bad; t.bad != "" {
			return
		}
	}
	for _, name := range t.c.commands {
		path := filepath.Join(t.try, "cap", "command", name, "run")
		if script, _ := os.ReadFile(path); bytes.Contains(script, []byte("EMBODY_BUILD_ONLY")) {
			if out, err := a.spawn([]string{path}, append(env, "EMBODY_BUILD_ONLY=1"), nil, 15*time.Minute, nil); err != nil {
				t.bad = fmt.Sprintf("%s does not build: %s", name, tail(out, 800))
				return
			}
		}
	}
	t.bad = a.gates(t.try, t.c.commands, env)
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
	headID := headEventID(a.home)

	prompt := a.buildPrompt(t.try, why, state, refused, false)

	session := filepath.Join(a.runs, time.Now().UTC().Format("20060102T150405.000")+".mind")
	os.WriteFile(strings.TrimSuffix(session, ".mind")+".prompt", []byte(prompt), 0o644)
	log, _ := os.Create(session)
	defer log.Close()
	env := append(os.Environ(), "SELF_HOME="+t.try, "EMBODY_LIVE="+a.home, "EMBODY_DIR="+a.dir, "EMBODY_HEAD="+headID)
	if a.warm != nil && a.warm.sockPath != "" {
		env = append(env, "EMBODY_SOCK="+a.warm.sockPath)
	}
	if exe, err := os.Executable(); err == nil {
		env = append(env, "PATH="+filepath.Dir(exe)+":"+os.Getenv("PATH"))
	}
	if out, err := a.spawn([]string{filepath.Join(a.dir, "mind")}, env, []byte(prompt), duration(a.limits.MindTimeout, 20*time.Minute), log); err != nil {
		t.notes = event("embody.refused", map[string]any{"why": "the mind failed: " + err.Error() + " " + tail(out, 300)})
		return t
	}

	raw, _ := os.ReadFile(filepath.Join(t.try, "events.jsonl"))
	var beforeSize int64
	if before != nil {
		beforeSize = before.Size()
	}
	if int64(len(raw)) > beforeSize {
		t.c = parseCandidate(raw[beforeSize:])
	}
	a.validateThought(t, beforeSize, env)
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
	for _, name := range t.c.commands {
		if prev := a.graph[name]; prev != nil && prev.resident != "" && t.c.declaredCmd[name] && !t.c.retired[name] {
			if t.c.resProto[name] == "" {
				return refuse(fmt.Sprintf("%s was resident (%s); pass --resident %s or add '# resident: %s' in the script header (or retire it first to switch to one-shot)", name, prev.resident, prev.resident, prev.resident))
			}
		}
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
		delete(a.asked, name)
		a.misses[name] = 0
		a.pool.Drop(name)
		maps.DeleteFunc(a.owed, func(key string, _ *belief) bool { return strings.HasPrefix(key, name+"\x00") })
		maps.DeleteFunc(a.surprised, func(key string, _ bool) bool { return strings.HasPrefix(key, name+"\x00") })
	}
	a.lastWake = a.step
	a.lastWakeAt = time.Now()
	if len(t.c.commands) > 0 {
		a.pruneLater(t.c.commands)
		delete(a.asked, "")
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
	c := candidate{
		declaredCmd: map[string]bool{},
		retired:     map[string]bool{},
		resProto:    map[string]string{},
	}
	for _, raw := range bytes.Split(added, []byte("\n")) {
		var e struct {
			Name    string          `json:"name"`
			Payload json.RawMessage `json:"payload"`
		}
		if json.Unmarshal(raw, &e) != nil || e.Name == "" || e.Name == "script.rejected" {
			continue
		}
		switch e.Name {
		case "command.declared":
			var d struct {
				Name     string `json:"name"`
				Resident string `json:"resident"`
			}
			if json.Unmarshal(e.Payload, &d) == nil && d.Name != "" {
				c.declaredCmd[d.Name] = true
				c.resProto[d.Name] = d.Resident
			}
		case "capability.retired":
			var r struct {
				Type string `json:"type"`
				Name string `json:"name"`
			}
			if json.Unmarshal(e.Payload, &r) == nil && r.Type == "command" && r.Name != "" {
				c.retired[r.Name] = true
			}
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
				if s.Type == "command" && strings.HasPrefix(l, "# resident: ") {
					proto := strings.TrimSpace(strings.TrimPrefix(l, "# resident: "))
					if proto != "jsonl" && proto != "shm" {
						c.bad = fmt.Sprintf("%s: unknown resident protocol %q; expected jsonl or shm", s.Name, proto)
					} else {
						c.resProto[s.Name] = proto
					}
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
