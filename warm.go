package main

import (
	"bufio"
	"bytes"
	"cmp"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"time"
)

// A ctlOp is what a mind, or a person, asks of a running embody over its socket.
type ctlOp string

const (
	opApply      ctlOp = "apply"  // install what is staged in body/ and try/
	opSleep      ctlOp = "sleep"  // the mind is done for now
	opNudge      ctlOp = "nudge"  // tell the mind something
	opStatus     ctlOp = "status" // live loop snapshot
	opState      ctlOp = "state"  // current live state / schema / diff
	opBets       ctlOp = "bets"   // open bets and recent outcomes
	opTrace      ctlOp = "trace"  // recent flight-recorder frames
	opDiff       ctlOp = "diff"   // uncommitted body/ and try/ changes
	opCheck      ctlOp = "check"  // dry-run vet without mutating live or wiping body/
	opReplay     ctlOp = "replay" // counterfactual eval against recorded/wake/file states
	opReset      ctlOp = "reset"  // reset body/ and try/ to live home/
	opSkills     ctlOp = "skills"
	opExperiment ctlOp = "experiment"
	opProbe      ctlOp = "probe" // bounded live experiment with before/after diff
)

type ctlRequest struct {
	Op       ctlOp    `json:"op"`
	Source   string   `json:"source,omitempty"`
	Note     string   `json:"note,omitempty"`
	Mode     string   `json:"mode,omitempty"`
	Reflex   string   `json:"reflex,omitempty"`
	At       string   `json:"at,omitempty"`
	Act      string   `json:"act,omitempty"`
	Until    string   `json:"until,omitempty"`
	Skill    string   `json:"skill,omitempty"`
	Attempts int      `json:"attempts,omitempty"`
	Last     int      `json:"last,omitempty"`
	For      int      `json:"for,omitempty"`
	JSON     bool     `json:"json,omitempty"`
	States   []string `json:"states,omitempty"`

	Duration time.Duration `json:"duration,omitempty"`
}

type ctlResponse struct {
	OK      bool     `json:"ok"`
	Names   []string `json:"names,omitempty"`
	Message string   `json:"message,omitempty"`
}

var shuttingDown = ctlResponse{Message: "embody is shutting down"}

// do runs f in the loop, and reports false when the loop ended first.
func (a *agent) do(f func()) bool {
	ran := make(chan struct{})
	select {
	case a.inbox <- func() { f(); close(ran) }:
	case <-a.done:
		return false
	}
	select {
	case <-ran:
		return true
	case <-a.done:
		return false
	}
}

func (a *agent) startCtl() error {
	if conn, err := net.DialTimeout("unix", a.sock, 500*time.Millisecond); err == nil {
		_ = conn.Close()
		return fmt.Errorf("agent already running (%s is active)", a.sock)
	}
	os.Remove(a.sock)
	ln, err := net.Listen("unix", a.sock)
	if err != nil {
		return fmt.Errorf("listen on the control socket: %w", err)
	}
	a.ctl = ln
	go func() {
		for {
			conn, err := ln.Accept()
			if err != nil {
				return
			}
			go a.serve(conn)
		}
	}()
	return nil
}

func (a *agent) stopCtl() {
	close(a.done)
	a.ctl.Close()
	os.Remove(a.sock)
}

// serve answers one request on the control socket.
func (a *agent) serve(conn io.ReadWriteCloser) {
	defer conn.Close()
	line, _ := bufio.NewReader(conn).ReadBytes('\n')
	var req ctlRequest
	resp := ctlResponse{}
	if err := json.Unmarshal(bytes.TrimSpace(line), &req); err != nil {
		resp.Message = "bad request: " + err.Error()
	} else {
		resp = a.answer(req)
	}
	b, _ := json.Marshal(resp)
	_, _ = conn.Write(append(b, '\n')) // a caller that hung up gets no answer
}

// answer does what a request asks, in the loop where it touches what the loop keeps.
func (a *agent) answer(req ctlRequest) ctlResponse {
	switch req.Op {
	case opApply:
		return a.apply()
	case opCheck:
		return a.checkSession()
	case opDiff:
		return a.diffSession()
	case opReplay:
		return a.replaySession(req)
	case opReset:
		return a.resetSession()
	case opProbe:
		return a.runProbe(req)
	case opSleep, opNudge, opStatus, opState, opBets, opTrace, opSkills, opExperiment:
		return a.answerInLoop(req)
	default:
		return ctlResponse{Message: "unknown op: " + string(req.Op)}
	}
}

func (a *agent) answerInLoop(req ctlRequest) ctlResponse {
	resp := shuttingDown
	a.do(func() {
		switch req.Op {
		case opSkills:
			resp = a.inspectSkills(req.Reflex, req.JSON)
		case opExperiment:
			resp = a.startExperiment(req)
		case opSleep:
			if req.For != 0 || req.Until != "" || req.Reflex != "" || req.Attempts != 0 || req.Skill != "" {
				resp = a.startExperiment(req)
			} else {
				resp = a.sleep(req.Note, "embody sleep")
			}
		case opNudge:
			a.callFrom(notice{cmp.Or(req.Source, "_nudge"), causeNudge, req.Note, []byte(cmp.Or(string(a.lastState), "{}")), ""}, false)
			resp = ctlResponse{OK: true, Message: "nudged"}
		case opStatus:
			resp = a.inspectStatus(req.JSON)
		case opState:
			resp = a.inspectState(req.Mode, req.Last)
		case opBets:
			resp = a.inspectBets(req.Reflex, req.JSON)
		case opTrace:
			resp = a.inspectTrace(req.Last, req.Reflex, req.JSON)
		case opApply, opCheck, opDiff, opReplay, opReset, opProbe:
		}
	})
	return resp
}

// apply installs what the mind that is awake has staged in body/ or try/,
// refreshing body/ on success and preserving body/ on refusal.
func (a *agent) apply() ctlResponse {
	var s *session
	if !a.do(func() { s = a.mind }) {
		return shuttingDown
	}
	if s == nil {
		return ctlResponse{Message: "no mind is awake"}
	}
	c, g := a.install(s)
	if c == nil {
		return ctlResponse{OK: true, Message: "nothing staged in body/ or try/"}
	}
	if g != nil && !a.do(func() { a.swap(c.commands, g) }) {
		return shuttingDown
	}
	if off, graphHash, err := a.syncTry(s.try); err == nil {
		s.mu.Lock()
		s.offset, s.graphBefore, s.staged = off, graphHash, map[string]string{}
		for _, name := range append(c.commands, "_empty", "_sense") {
			delete(s.said, name)
		}
		s.mu.Unlock()
	}
	if g == nil {
		return ctlResponse{Names: c.names, Message: "refused: " + c.bad + " (your files in body/ and playground/ are untouched; fix and re-run embody check or embody apply)"}
	}
	_ = syncWorkspace(a.home, s.body, a.limits.Protected)
	return ctlResponse{OK: true, Names: c.names, Message: "installed: " + strings.Join(c.names, ", ")}
}

func dirNames(dir string) map[string]bool {
	names := map[string]bool{}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return names
	}
	for _, e := range entries {
		names[e.Name()] = true
	}
	return names
}

// playItems lists the top-level entries the mind created in playground/.
func (a *agent) playItems() []string {
	entries, err := os.ReadDir(a.playground)
	if err != nil {
		return nil
	}
	var items []string
	for _, e := range entries {
		if !a.seeded[e.Name()] {
			items = append(items, e.Name())
		}
	}
	slices.Sort(items)
	return items
}

// clearPlayground moves mind-created files out of playground/ into runs/ so each wake starts clean.
func (a *agent) clearPlayground() {
	items := a.playItems()
	if len(items) == 0 {
		return
	}
	dst := filepath.Join(a.runs, time.Now().UTC().Format("20060102T150405.000")+"-playground")
	if err := os.MkdirAll(dst, 0o755); err != nil {
		return
	}
	for _, name := range items {
		src := filepath.Join(a.playground, name)
		if err := os.Rename(src, filepath.Join(dst, name)); err != nil {
			os.RemoveAll(src)
		}
	}
}

// sleep ends the mind's waking once its turn is over. When a warm mind leaves
// files in playground/, the first call nudges it once to promote anything worth
// keeping into self; the second call sleeps and archives playground/ on exit.
func (a *agent) sleep(note, retry string) ctlResponse {
	s := a.mind
	if s == nil {
		return ctlResponse{OK: true, Message: "no mind is awake"}
	}
	s.mu.Lock()
	already, nudged, warm := s.slept, s.sleepNudged, s.sendCh != nil
	s.mu.Unlock()
	if !already && warm && !nudged {
		if items := a.playItems(); len(items) > 0 {
			s.mu.Lock()
			s.sleepNudged = true
			s.mu.Unlock()
			list := strings.Join(items, ", ")
			why := "before sleeping, playground/ will be cleared (archived to runs/): " + list
			prompt := fmt.Sprintf("## Consolidate before sleep\n\n%s\n\nPromote any reusable helper, probe, or orientation tool into self (`self make command <name> \"<summary>\" < file`), record any verified facts (`self hear`), retire temporary probes, run `embody apply` if you staged changes, then call `%s` again.\n", why, retry)
			n := notice{"_sleep", causeAsked, why, []byte(cmp.Or(string(a.lastState), "{}")), ""}
			a.alert(n)
			s.send(n.message("sleep", prompt))
			return ctlResponse{OK: true, Message: why + " — promote what you want to keep into self, then call " + retry + " again"}
		}
	}
	s.mu.Lock()
	s.slept = true
	s.mu.Unlock()
	s.closeStdin()
	a.looked()
	if !already {
		a.record("embody.slept", map[string]any{"note": note, "step": a.step})
		go a.reap(s, warmSleepGrace)
	}
	return ctlResponse{OK: true, Message: "sleeping once this turn ends"}
}

// nudgeRunning forwards a mind request as a live nudge if the agent's control socket is active.
func nudgeRunning(dir, why string) (bool, error) {
	abs, err := filepath.Abs(dir)
	if err != nil {
		return false, fmt.Errorf("resolve the agent folder: %w", err)
	}
	conn, err := net.DialTimeout("unix", sockPath(filepath.Join(abs, "runs")), time.Second)
	if err != nil {
		return false, nil
	}
	defer func() { _ = conn.Close() }()
	return true, ctlSend(conn, ctlRequest{Op: opNudge, Source: "_nudge", Note: cmp.Or(why, "you were asked to look at this agent")})
}

// resolveCtlSock locates the running loop's control socket from EMBODY_SOCK,
// EMBODY_DIR, the sibling runs/ of SELF_HOME (e.g. inside `self view`, where
// self strips non-SELF_* env vars), or an enclosing agent directory of cwd.
func resolveCtlSock() string {
	if sock := os.Getenv("EMBODY_SOCK"); sock != "" {
		return sock
	}
	if dir := os.Getenv("EMBODY_DIR"); dir != "" {
		return sockPath(filepath.Join(dir, "runs"))
	}
	if home := os.Getenv("SELF_HOME"); home != "" {
		if abs, err := filepath.Abs(home); err == nil {
			if cand := sockPath(filepath.Join(filepath.Dir(abs), "runs")); exists(cand) {
				return cand
			}
		}
	}
	if wd, err := os.Getwd(); err == nil {
		for dir := wd; ; dir = filepath.Dir(dir) {
			if cand := sockPath(filepath.Join(dir, "runs")); exists(cand) {
				return cand
			}
			parent := filepath.Dir(dir)
			if parent == dir {
				break
			}
		}
	}
	return ""
}

// ctlCall sends a request to the embody that woke this process, and prints its answer.
func ctlCall(req ctlRequest) error {
	sock := resolveCtlSock()
	if sock == "" {
		return errors.New("EMBODY_SOCK is not set (are you running inside an embody wake?)")
	}
	conn, err := net.DialTimeout("unix", sock, 5*time.Second)
	if err != nil {
		return fmt.Errorf("connect to embody (%s): %w", sock, err)
	}
	defer func() { _ = conn.Close() }() // the answer has been read by then
	return ctlSend(conn, req)
}

func ctlSend(conn net.Conn, req ctlRequest) error {
	b, _ := json.Marshal(req)
	if _, err := conn.Write(append(b, '\n')); err != nil {
		return fmt.Errorf("send %s: %w", req.Op, err)
	}
	line, err := bufio.NewReader(conn).ReadBytes('\n')
	if err != nil && len(line) == 0 {
		return fmt.Errorf("read %s reply: %w", req.Op, err)
	}
	var resp ctlResponse
	if err := json.Unmarshal(bytes.TrimSpace(line), &resp); err != nil {
		return fmt.Errorf("decode %s reply: %w", req.Op, err)
	}
	if !resp.OK {
		return errors.New(resp.Message)
	}
	if resp.Message != "" {
		fmt.Println(resp.Message)
	}
	return nil
}
