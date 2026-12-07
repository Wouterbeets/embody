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
	"strings"
	"time"
)

// A ctlOp is what a mind, or a person, asks of a running embody over its socket.
type ctlOp string

const (
	opApply ctlOp = "apply" // install what is staged in try
	opSleep ctlOp = "sleep" // the mind is done for now
	opNudge ctlOp = "nudge" // tell the mind something
)

type ctlRequest struct {
	Op     ctlOp  `json:"op"`
	Source string `json:"source,omitempty"`
	Note   string `json:"note,omitempty"`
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
	resp := shuttingDown
	switch req.Op {
	case opApply:
		return a.apply()
	case opSleep:
		a.do(func() { resp = a.sleep(req.Note) })
	case opNudge:
		a.do(func() {
			a.callFrom(notice{cmp.Or(req.Source, "_nudge"), causeNudge, req.Note, []byte(cmp.Or(string(a.lastState), "{}"))}, false)
			resp = ctlResponse{OK: true, Message: "nudged"}
		})
	default:
		resp.Message = "unknown op: " + string(req.Op)
	}
	return resp
}

// apply installs what the mind that is awake has staged, and gives it a fresh try.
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
		return ctlResponse{OK: true, Message: "nothing staged in try"}
	}
	if g != nil && !a.do(func() { a.swap(c.commands, g) }) {
		return shuttingDown
	}
	if off, graphHash, err := a.syncTry(s.try); err == nil {
		s.mu.Lock()
		s.offset, s.graphBefore = off, graphHash
		for _, name := range append(c.commands, "_empty", "_sense") {
			delete(s.said, name)
		}
		s.mu.Unlock()
	}
	if g == nil {
		return ctlResponse{Names: c.names, Message: "refused: " + c.bad + " (try has been reset to the live body; your files in your workshop are untouched)"}
	}
	return ctlResponse{OK: true, Names: c.names, Message: "installed: " + strings.Join(c.names, ", ")}
}

// sleep ends the mind's waking once its turn is over.
func (a *agent) sleep(note string) ctlResponse {
	s := a.mind
	if s == nil {
		return ctlResponse{OK: true, Message: "no mind is awake"}
	}
	s.mu.Lock()
	already := s.slept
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

// ctlCall sends a request to the embody that woke this process, and prints its answer.
func ctlCall(req ctlRequest) error {
	sock := os.Getenv("EMBODY_SOCK")
	if dir := os.Getenv("EMBODY_DIR"); sock == "" && dir != "" {
		sock = filepath.Join(dir, "runs", "embody.sock")
	}
	if sock == "" {
		return errors.New("EMBODY_SOCK is not set (are you running inside an embody wake?)")
	}
	conn, err := net.DialTimeout("unix", sock, 5*time.Second)
	if err != nil {
		return fmt.Errorf("connect to embody (%s): %w", sock, err)
	}
	defer func() { _ = conn.Close() }() // the answer has been read by then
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
