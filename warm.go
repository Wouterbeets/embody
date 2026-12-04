package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"os"
	"path/filepath"
	"strings"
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

func (a *agent) serve(conn net.Conn) {
	defer conn.Close()
	line, _ := bufio.NewReader(conn).ReadBytes('\n')
	resp := ctlResponse{Message: "embody is shutting down"}
	var req ctlRequest
	if err := json.Unmarshal(bytes.TrimSpace(line), &req); err != nil {
		resp.Message = "bad request: " + err.Error()
	} else if req.Op == "apply" {
		resp = a.apply()
	} else if req.Op == "sleep" {
		a.do(func() { resp = a.sleep(req.Note) })
	} else if req.Op == "nudge" {
		a.do(func() {
			a.callFrom(or(req.Source, "_nudge"), "nudge", req.Note, []byte(or(string(a.lastState), "{}")), false)
			resp = ctlResponse{OK: true, Message: "nudged"}
		})
	} else {
		resp.Message = "unknown op: " + req.Op
	}
	b, _ := json.Marshal(resp)
	conn.Write(append(b, '\n'))
}

func or(s, fallback string) string {
	if s == "" {
		return fallback
	}
	return s
}

func (a *agent) apply() ctlResponse {
	var s *session
	if !a.do(func() { s = a.mind }) {
		return ctlResponse{Message: "embody is shutting down"}
	}
	if s == nil {
		return ctlResponse{Message: "no mind is awake"}
	}
	t, g := a.install(s)
	if t == nil {
		return ctlResponse{OK: true, Message: "nothing staged in try"}
	}
	if g != nil && !a.do(func() { a.swap(t.c.commands, g) }) {
		return ctlResponse{Message: "embody is shutting down"}
	}
	if off, graphHash, err := a.syncTry(s.try); err == nil {
		s.mu.Lock()
		s.offset, s.graphBefore = off, graphHash
		for _, name := range append(t.c.commands, "_empty", "_sense") {
			delete(s.lastWhy, name)
			delete(s.lastSent, name)
		}
		s.mu.Unlock()
	}
	if g == nil {
		return ctlResponse{Names: t.c.names, Message: "refused: " + t.bad + " (try has been reset to the live body; your files in your workshop are untouched)"}
	}
	return ctlResponse{OK: true, Names: t.c.names, Message: "installed: " + strings.Join(t.c.names, ", ")}
}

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
	a.lastWake, a.lastWakeAt = a.step, time.Now()
	if !already {
		a.record("embody.slept", map[string]any{"note": note, "step": a.step})
		go a.reap(s, warmSleepGrace)
	}
	return ctlResponse{OK: true, Message: "sleeping once this turn ends"}
}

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
