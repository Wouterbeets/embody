package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"sync"
	"syscall"
	"time"
)

type ctlRequest struct {
	Op     string `json:"op"`
	Source string `json:"source,omitempty"`
	Note   string `json:"note,omitempty"`
}

type ctlResponse struct {
	OK      bool     `json:"ok"`
	Names   []string `json:"names,omitempty"`
	Message string   `json:"message,omitempty"`
}

type applyReq struct {
	t     *thought
	reply chan ctlResponse
}

type sleepReq struct {
	note  string
	reply chan ctlResponse
}

type nudgeReq struct {
	source string
	note   string
	reply  chan ctlResponse
}

type warmExit struct {
	err error
}

var (
	warmSleepGrace = 60 * time.Second
	warmTermGrace  = 5 * time.Second
)

type warmMind struct {
	mu          sync.Mutex
	applyMu     sync.Mutex
	cmd         *exec.Cmd
	ctx         context.Context
	sendCh      chan []byte
	closed      bool
	sleeping    bool
	slept       bool
	reaped      bool
	tryDir      string
	tryOffset   int64
	graphBefore string
	why         string
	env         []string
	cancel      context.CancelFunc
	exited      chan warmExit
	lastSent    map[string]time.Time
	lastWhy     map[string]string
	afterSleep  *wakeNotice
	sockPath    string
	listener    net.Listener
	done        chan struct{}
}

func newWarmMind(runsDir string) *warmMind {
	sock := filepath.Join(runsDir, "embody.sock")
	if len(sock) >= 95 {
		h := sha256.Sum256([]byte(runsDir))
		sock = filepath.Join(os.TempDir(), fmt.Sprintf("embody-%x.sock", h[:6]))
	}
	return &warmMind{
		exited:   make(chan warmExit, 1),
		lastSent: map[string]time.Time{},
		lastWhy:  map[string]string{},
		sockPath: sock,
		done:     make(chan struct{}),
	}
}

func mindWantsStream(path string) bool {
	raw, err := os.ReadFile(path)
	if err != nil {
		return false
	}
	if len(raw) > 2048 {
		raw = raw[:2048]
	}
	for _, line := range strings.Split(string(raw), "\n") {
		if line != "" && !strings.HasPrefix(line, "#") {
			break
		}
		if strings.TrimSpace(line) == "# mode: stream" {
			return true
		}
	}
	return false
}

func (a *agent) startCtl() error {
	if a.warm == nil {
		a.warm = newWarmMind(a.runs)
	}
	os.Remove(a.warm.sockPath)
	ln, err := net.Listen("unix", a.warm.sockPath)
	if err != nil {
		return fmt.Errorf("listen control socket: %w", err)
	}
	a.warm.listener = ln
	go func() {
		for {
			conn, err := ln.Accept()
			if err != nil {
				return
			}
			go a.handleCtlConn(conn)
		}
	}()
	return nil
}

func (a *agent) stopCtl() {
	if a.warm == nil {
		return
	}
	select {
	case <-a.warm.done:
	default:
		close(a.warm.done)
	}
	if a.warm.listener != nil {
		a.warm.listener.Close()
	}
	os.Remove(a.warm.sockPath)
}

func (a *agent) handleCtlConn(conn net.Conn) {
	defer conn.Close()
	line, err := bufio.NewReader(conn).ReadBytes('\n')
	if err != nil && len(line) == 0 {
		return
	}
	var req ctlRequest
	if err := json.Unmarshal(bytes.TrimSpace(line), &req); err != nil {
		writeCtlResp(conn, ctlResponse{OK: false, Message: "bad request: " + err.Error()})
		return
	}
	switch req.Op {
	case "apply":
		writeCtlResp(conn, a.handleApplyRPC())
	case "sleep":
		reply := make(chan ctlResponse, 1)
		select {
		case a.sleepCh <- sleepReq{note: req.Note, reply: reply}:
		case <-a.warm.done:
			writeCtlResp(conn, ctlResponse{OK: false, Message: "embody is shutting down"})
			return
		}
		select {
		case resp := <-reply:
			writeCtlResp(conn, resp)
		case <-a.warm.done:
			writeCtlResp(conn, ctlResponse{OK: false, Message: "embody is shutting down"})
		}
	case "nudge":
		reply := make(chan ctlResponse, 1)
		select {
		case a.nudgeCh <- nudgeReq{source: req.Source, note: req.Note, reply: reply}:
		case <-a.warm.done:
			writeCtlResp(conn, ctlResponse{OK: false, Message: "embody is shutting down"})
			return
		}
		select {
		case resp := <-reply:
			writeCtlResp(conn, resp)
		case <-a.warm.done:
			writeCtlResp(conn, ctlResponse{OK: false, Message: "embody is shutting down"})
		}
	default:
		writeCtlResp(conn, ctlResponse{OK: false, Message: "unknown op: " + req.Op})
	}
}

func writeCtlResp(conn net.Conn, resp ctlResponse) {
	b, _ := json.Marshal(resp)
	conn.Write(append(b, '\n'))
}

func ctlCall(req ctlRequest) error {
	sock := os.Getenv("EMBODY_SOCK")
	if sock == "" {
		if dir := os.Getenv("EMBODY_DIR"); dir != "" {
			sock = filepath.Join(dir, "runs", "embody.sock")
		}
	}
	if sock == "" {
		return errors.New("EMBODY_SOCK is not set (are you running inside an embody wake?)")
	}
	conn, err := net.DialTimeout("unix", sock, 5*time.Second)
	if err != nil {
		return fmt.Errorf("connect to embody (%s): %w", sock, err)
	}
	defer conn.Close()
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

func (a *agent) handleApplyRPC() ctlResponse {
	w := a.warm
	w.applyMu.Lock()
	defer w.applyMu.Unlock()

	w.mu.Lock()
	tryDir := w.tryDir
	offset := w.tryOffset
	graphBefore := w.graphBefore
	why := w.why
	env := slices.Clone(w.env)
	active := w.cmd != nil
	w.mu.Unlock()

	if !active || tryDir == "" {
		return ctlResponse{OK: false, Message: "no active warm mind session"}
	}
	raw, err := os.ReadFile(filepath.Join(tryDir, "events.jsonl"))
	if err != nil {
		return ctlResponse{OK: false, Message: "read try/events.jsonl: " + err.Error()}
	}
	if int64(len(raw)) <= offset {
		return ctlResponse{OK: true, Message: "nothing staged in try"}
	}
	t := &thought{
		why:         why,
		try:         tryDir,
		graphBefore: graphBefore,
		c:           parseCandidate(raw[offset:]),
	}
	if len(t.c.lines) == 0 {
		return ctlResponse{OK: true, Message: "nothing staged in try"}
	}
	a.validateThought(t, offset, env)

	reply := make(chan ctlResponse, 1)
	select {
	case a.applyCh <- applyReq{t: t, reply: reply}:
	case <-w.done:
		return ctlResponse{OK: false, Message: "embody is shutting down"}
	}
	select {
	case resp := <-reply:
		return resp
	case <-w.done:
		return ctlResponse{OK: false, Message: "embody is shutting down"}
	}
}

func (a *agent) handleApplyCommit(t *thought) ctlResponse {
	ok := a.commit(t)
	newOff, newGraph, syncErr := a.syncTry(t.try)
	if syncErr == nil {
		a.warm.mu.Lock()
		a.warm.tryOffset = newOff
		a.warm.graphBefore = newGraph
		if ok {
			for _, name := range t.c.commands {
				delete(a.warm.lastWhy, name)
				delete(a.warm.lastSent, name)
			}
			delete(a.warm.lastWhy, "_empty")
			delete(a.warm.lastSent, "_empty")
			delete(a.warm.lastWhy, "_sense")
			delete(a.warm.lastSent, "_sense")
		}
		a.warm.mu.Unlock()
	}
	if !ok {
		msg := t.bad
		if msg == "" {
			msg = "nothing was installed"
		}
		return ctlResponse{OK: false, Names: t.c.names, Message: "refused: " + msg + " (try has been reset to live body; your files in work/ are untouched)"}
	}
	return ctlResponse{OK: true, Names: t.c.names, Message: "installed: " + strings.Join(t.c.names, ", ")}
}

func (a *agent) handleSleep(note string) ctlResponse {
	w := a.warm
	w.mu.Lock()
	already := w.sleeping
	cmd := w.cmd
	ctx := w.ctx
	if cmd != nil {
		w.sleeping = true
		w.slept = true
		if !w.closed && w.sendCh != nil {
			close(w.sendCh)
			w.closed = true
		}
	}
	w.mu.Unlock()
	a.lastWake = a.step
	a.lastWakeAt = time.Now()
	if !already {
		a.record("embody.slept", map[string]any{"note": note, "step": a.step})
		if cmd != nil && ctx != nil && warmSleepGrace > 0 {
			go func(cmd *exec.Cmd, ctx context.Context, grace, termGrace time.Duration) {
				t := time.NewTimer(grace)
				defer t.Stop()
				select {
				case <-ctx.Done():
					return
				case <-t.C:
				}
				w.mu.Lock()
				same := w.cmd == cmd && w.slept
				if same {
					w.reaped = true
				}
				w.mu.Unlock()
				if !same {
					return
				}
				_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGTERM)
				kill := time.NewTimer(termGrace)
				defer kill.Stop()
				select {
				case <-ctx.Done():
					return
				case <-kill.C:
					_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
				}
			}(cmd, ctx, warmSleepGrace, warmTermGrace)
		}
	}
	return ctlResponse{OK: true, Message: "sleeping once this turn ends"}
}

func (a *agent) syncTry(tryDir string) (int64, string, error) {
	a.flush()
	os.RemoveAll(tryDir)
	if err := os.MkdirAll(tryDir, 0o755); err != nil {
		return 0, "", err
	}
	entries, _ := os.ReadDir(a.home)
	for _, entry := range entries {
		if slices.Contains(a.limits.TrySkip, entry.Name()) {
			continue
		}
		if out, err := exec.Command("cp", "-a", filepath.Join(a.home, entry.Name()), tryDir).CombinedOutput(); err != nil {
			return 0, "", fmt.Errorf("copy body: %s", tail(out, 300))
		}
	}
	var sz int64
	if st, err := os.Stat(filepath.Join(tryDir, "events.jsonl")); err == nil {
		sz = st.Size()
	}
	_, graphHash, _ := readGraph(a.home)
	return sz, graphHash, nil
}

func headEventID(home string) string {
	raw, err := os.ReadFile(filepath.Join(home, "events.jsonl"))
	if err != nil {
		return ""
	}
	raw = bytes.TrimSpace(raw)
	if i := bytes.LastIndexByte(raw, '\n'); i >= 0 {
		raw = raw[i+1:]
	}
	var e struct {
		ID string `json:"id"`
	}
	json.Unmarshal(raw, &e)
	return e.ID
}

func (a *agent) warmActive() bool {
	if a.warm == nil {
		return false
	}
	a.warm.mu.Lock()
	defer a.warm.mu.Unlock()
	return a.warm.cmd != nil
}

func (a *agent) warmNotify(source, why string, state []byte, urgent bool) {
	if !a.mindful() {
		return
	}
	if a.warm == nil {
		a.warm = newWarmMind(a.runs)
	}
	w := a.warm
	w.mu.Lock()
	active := w.cmd != nil
	sleeping := w.sleeping
	w.mu.Unlock()

	if !active {
		a.startWarmMind(source, why, state)
		return
	}
	if sleeping {
		w.mu.Lock()
		w.afterSleep = &wakeNotice{source: source, why: why, state: append([]byte(nil), state...)}
		w.mu.Unlock()
		return
	}

	now := time.Now()
	w.mu.Lock()
	sameWhy := w.lastWhy[source] == why
	recent := time.Since(w.lastSent[source]) < 5*time.Second
	if (!urgent && (sameWhy || recent)) || (urgent && sameWhy && recent) {
		w.mu.Unlock()
		return
	}
	w.lastWhy[source] = why
	w.lastSent[source] = now
	sendCh := w.sendCh
	closed := w.closed
	w.mu.Unlock()

	a.record("embody.alert", map[string]any{"source": source, "why": why, "state": json.RawMessage(state), "step": a.step})
	if closed || sendCh == nil {
		return
	}
	updatePrompt := fmt.Sprintf("## Live update from your body\n\n%s\n\nCurrent state:\n\n%s\n", why, state)
	msg, _ := json.Marshal(map[string]any{
		"kind":   "surprise",
		"source": source,
		"why":    why,
		"state":  json.RawMessage(state),
		"prompt": updatePrompt,
	})
	select {
	case sendCh <- append(msg, '\n'):
	default:
	}
}

func (a *agent) startWarmMind(source, why string, state []byte) {
	if !a.announce(why, state, "") {
		return
	}
	tryDir := filepath.Join(a.dir, "try")
	off, graphHash, err := a.syncTry(tryDir)
	if err != nil {
		a.record("embody.refused", map[string]any{"why": "could not copy the body: " + err.Error()})
		return
	}
	headID := headEventID(a.home)
	prompt := a.buildPrompt(tryDir, why, state, "", true)
	session := filepath.Join(a.runs, time.Now().UTC().Format("20060102T150405.000")+".mind")
	os.WriteFile(strings.TrimSuffix(session, ".mind")+".prompt", []byte(prompt), 0o644)
	logFile, err := os.Create(session)
	if err != nil {
		a.record("embody.refused", map[string]any{"why": "open mind log: " + err.Error()})
		return
	}
	env := append(os.Environ(),
		"SELF_HOME="+tryDir,
		"EMBODY_LIVE="+a.home,
		"EMBODY_DIR="+a.dir,
		"EMBODY_SOCK="+a.warm.sockPath,
		"EMBODY_HEAD="+headID,
		"EMBODY_WARM=1",
	)
	if exe, err := os.Executable(); err == nil {
		env = append(env, "PATH="+filepath.Dir(exe)+":"+os.Getenv("PATH"))
	}

	timeout := duration(a.limits.MindTimeout, 30*time.Minute)
	ctx, cancel := context.WithCancel(context.Background())
	cmd := exec.Command(filepath.Join(a.dir, "mind"))
	cmd.Dir = a.work
	cmd.Env = env
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	stdin, err := cmd.StdinPipe()
	if err != nil {
		cancel()
		logFile.Close()
		a.record("embody.refused", map[string]any{"why": "mind stdin pipe: " + err.Error()})
		return
	}
	cmd.Stdout = logFile
	cmd.Stderr = logFile
	if err := cmd.Start(); err != nil {
		cancel()
		stdin.Close()
		logFile.Close()
		a.record("embody.refused", map[string]any{"why": "start mind: " + err.Error()})
		return
	}

	sendCh := make(chan []byte, 64)
	w := a.warm
	w.mu.Lock()
	w.cmd = cmd
	w.ctx = ctx
	w.sendCh = sendCh
	w.closed = false
	w.sleeping = false
	w.slept = false
	w.reaped = false
	w.tryDir = tryDir
	w.tryOffset = off
	w.graphBefore = graphHash
	w.why = why
	w.env = env
	w.cancel = cancel
	w.lastWhy = map[string]string{source: why}
	w.lastSent = map[string]time.Time{source: time.Now()}
	w.afterSleep = nil
	w.mu.Unlock()

	msg, _ := json.Marshal(map[string]any{
		"kind":   "wake",
		"source": source,
		"why":    why,
		"state":  json.RawMessage(state),
		"prompt": prompt,
	})
	sendCh <- append(msg, '\n')

	// Dedicated stdin writer goroutine so the 500 Hz loop never blocks on pipe writes.
	go func() {
		defer stdin.Close()
		for b := range sendCh {
			if _, err := stdin.Write(b); err != nil {
				return
			}
		}
	}()

	// Safety-net timeout: warn 60s before cutoff (when timeout >= 2m), then close stdin gently
	// and SIGKILL the process group after 30s grace.
	if timeout > 0 {
		go func() {
			warnLead := 60 * time.Second
			if timeout >= 2*time.Minute {
				wt := time.NewTimer(timeout - warnLead)
				select {
				case <-ctx.Done():
					wt.Stop()
					return
				case <-wt.C:
					w.mu.Lock()
					if w.cmd == cmd && !w.closed && !w.sleeping && w.sendCh != nil {
						note, _ := json.Marshal(map[string]any{
							"kind":   "surprise",
							"source": "embody",
							"why":    "session time limit approaching (60s left) — run embody apply for any staged changes, save key facts, and call embody sleep",
						})
						select {
						case w.sendCh <- append(note, '\n'):
						default:
						}
					}
					w.mu.Unlock()
				}
				timer := time.NewTimer(warnLead)
				defer timer.Stop()
				select {
				case <-ctx.Done():
					return
				case <-timer.C:
				}
			} else {
				timer := time.NewTimer(timeout)
				defer timer.Stop()
				select {
				case <-ctx.Done():
					return
				case <-timer.C:
				}
			}
			w.mu.Lock()
			if w.cmd == cmd && !w.closed {
				w.sleeping = true
				close(w.sendCh)
				w.closed = true
			}
			w.mu.Unlock()
			grace := time.NewTimer(30 * time.Second)
			defer grace.Stop()
			select {
			case <-ctx.Done():
				return
			case <-grace.C:
				w.mu.Lock()
				if w.cmd == cmd && w.slept {
					w.reaped = true
				}
				w.mu.Unlock()
				_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGTERM)
				kill := time.NewTimer(warmTermGrace)
				defer kill.Stop()
				select {
				case <-ctx.Done():
					return
				case <-kill.C:
					_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
				}
			}
		}()
	}

	go func() {
		err := cmd.Wait()
		cancel()
		logFile.Close()
		w.exited <- warmExit{err: err}
	}()
}

func (a *agent) handleWarmExit(ex warmExit) {
	// Drain any apply RPC already queued on applyCh before tearing down session state.
	for {
		select {
		case req := <-a.applyCh:
			req.reply <- a.handleApplyCommit(req.t)
		default:
			goto drained
		}
	}
drained:
	w := a.warm
	w.mu.Lock()
	tryDir := w.tryDir
	offset := w.tryOffset
	graphBefore := w.graphBefore
	why := w.why
	env := slices.Clone(w.env)
	after := w.afterSleep
	reaped := w.reaped
	if !w.closed && w.sendCh != nil {
		close(w.sendCh)
		w.closed = true
	}
	w.cmd = nil
	w.ctx = nil
	w.sendCh = nil
	w.sleeping = false
	w.slept = false
	w.reaped = false
	w.afterSleep = nil
	w.mu.Unlock()
	a.lastWake = a.step
	a.lastWakeAt = time.Now()

	if ex.err != nil && !reaped {
		a.record("embody.refused", map[string]any{"why": "the warm mind ended badly: " + ex.err.Error()})
	} else if tryDir != "" {
		// Safety net: if the mind staged changes in try and exited without calling embody apply, commit them.
		if raw, err := os.ReadFile(filepath.Join(tryDir, "events.jsonl")); err == nil && int64(len(raw)) > offset {
			t := &thought{why: why, try: tryDir, graphBefore: graphBefore, c: parseCandidate(raw[offset:])}
			if len(t.c.lines) > 0 {
				a.validateThought(t, offset, env)
				a.commit(t)
			}
		}
	}
	if after != nil {
		a.warmNotify(after.source, after.why, after.state, true)
	}
}

func (a *agent) shutdownWarmMind() {
	if a.warm == nil {
		return
	}
	w := a.warm
	w.mu.Lock()
	cmd := w.cmd
	if cmd != nil {
		w.sleeping = true
		if !w.closed && w.sendCh != nil {
			close(w.sendCh)
			w.closed = true
		}
	}
	w.mu.Unlock()
	if cmd == nil {
		return
	}
	timer := time.NewTimer(7 * time.Second)
	defer timer.Stop()
	for {
		select {
		case req := <-a.applyCh:
			req.reply <- a.handleApplyCommit(req.t)
		case sl := <-a.sleepCh:
			sl.reply <- a.handleSleep(sl.note)
		case nu := <-a.nudgeCh:
			nu.reply <- ctlResponse{OK: false, Message: "embody is shutting down"}
		case ex := <-w.exited:
			a.handleWarmExit(ex)
			return
		case <-timer.C:
			w.mu.Lock()
			if w.cmd == cmd && w.slept {
				w.reaped = true
			}
			w.mu.Unlock()
			_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGTERM)
			kill := time.NewTimer(3 * time.Second)
			defer kill.Stop()
			select {
			case ex := <-w.exited:
				a.handleWarmExit(ex)
				return
			case <-kill.C:
				_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
				ex := <-w.exited
				a.handleWarmExit(ex)
				return
			}
		}
	}
}
