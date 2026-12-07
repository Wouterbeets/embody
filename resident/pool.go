// Package resident keeps reflexes running between states and speaks their protocols.
package resident

import (
	"context"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"os/exec"
	"sync"
	"time"
)

// Protocol is how embody talks to a reflex that stays running.
type Protocol string

const (
	OneShot Protocol = ""      // not resident: a fresh process for every state
	JSONL   Protocol = "jsonl" // one line of JSON each way
	SHM     Protocol = "shm"   // named floats in shared memory
)

// Target is the script a resident runs, at one revision, over one protocol.
type Target struct {
	Path     string
	Rev      string
	Protocol Protocol
}

func (t Target) id() string { return string(t.Protocol) + "\x00" + t.Path + "\x00" + t.Rev }

type conn interface {
	exchange(state map[string]any, line []byte, timeout time.Duration) (reply, error)
	close()
}

// A reply is what a resident answered: a line of JSON or a record of named floats.
type reply interface {
	proposal(reflex string) (Reply, error)
	fields(reflex string) (map[string]any, error)
}

type lineReply []byte

func (l lineReply) proposal(reflex string) (Reply, error) { return ParseLine(reflex, l) }

func (l lineReply) fields(reflex string) (map[string]any, error) {
	out := map[string]any{}
	if err := json.Unmarshal(l, &out); err != nil {
		return nil, fmt.Errorf("resident %s invalid json object: %w", reflex, err)
	}
	return out, nil
}

type record struct {
	names []string
	vals  []float64
}

func (rec record) fields(string) (map[string]any, error) {
	out := map[string]any{}
	for i, n := range rec.names {
		if !math.IsNaN(rec.vals[i]) {
			out[n] = rec.vals[i]
		}
	}
	return out, nil
}

type proc struct {
	id   string
	conn conn
}

// Pool holds one running process per resident name.
type Pool struct {
	mu           sync.Mutex
	procs        map[string]*proc
	dir          string
	env          []string
	Timeout      time.Duration
	BuildTimeout time.Duration
}

func NewPool(dir string, env []string) *Pool {
	return &Pool{procs: map[string]*proc{}, dir: dir, env: env, Timeout: 3 * time.Second, BuildTimeout: 15 * time.Minute}
}

func (p *Pool) Close() {
	p.mu.Lock()
	defer p.mu.Unlock()
	for name := range p.procs {
		p.drop(name)
	}
}

func (p *Pool) Drop(name string) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.drop(name)
}

func (p *Pool) drop(name string) {
	if r := p.procs[name]; r != nil {
		r.conn.close()
		delete(p.procs, name)
	}
}

func (p *Pool) command(t Target) *exec.Cmd {
	c := exec.Command(t.Path)
	c.Dir = p.dir
	c.Env = append(os.Environ(), p.env...)
	c.Stderr = os.Stderr
	return c
}

func (p *Pool) build(t Target) error {
	ctx, cancel := context.WithTimeout(context.Background(), p.BuildTimeout)
	defer cancel()
	c := exec.CommandContext(ctx, t.Path)
	c.Dir = p.dir
	c.Env = append(append(os.Environ(), p.env...), "EMBODY_BUILD_ONLY=1")
	if out, err := c.CombinedOutput(); err != nil {
		return fmt.Errorf("build %s: %w: %s", t.Path, err, Tail(out, 800))
	}
	return nil
}

// Tail is the last n bytes of b, for quoting what a process said.
func Tail(b []byte, n int) string {
	return string(b[max(len(b)-n, 0):])
}

func (p *Pool) connect(name string, t Target) (conn, error) {
	if r := p.procs[name]; r != nil && r.id == t.id() {
		return r.conn, nil
	}
	p.drop(name)
	if err := p.build(t); err != nil {
		return nil, fmt.Errorf("build %s: %w", name, err)
	}
	var c conn
	var err error
	switch t.Protocol {
	case OneShot, JSONL:
		c, err = startPipe(p.command(t))
	case SHM:
		c, err = startShm(p.command(t), name, p.Timeout)
	default:
		return nil, fmt.Errorf("protocol %q is not one embody speaks (jsonl, shm)", t.Protocol)
	}
	if err != nil {
		return nil, fmt.Errorf("start %s: %w", name, err)
	}
	p.procs[name] = &proc{id: t.id(), conn: c}
	return c, nil
}

func (p *Pool) Start(name string, t Target) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	if _, err := p.connect(name, t); err != nil {
		return fmt.Errorf("resident start %s: %w", name, err)
	}
	return nil
}

func (p *Pool) exchange(name string, t Target, state map[string]any, line []byte) (reply, float64, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	c, err := p.connect(name, t)
	if err != nil {
		return nil, 0, fmt.Errorf("resident start %s: %w", name, err)
	}
	t0 := time.Now()
	r, err := c.exchange(state, line, p.Timeout)
	us := float64(time.Since(t0).Nanoseconds()) / 1000.0
	if err != nil {
		p.drop(name)
		return nil, us, fmt.Errorf("resident %s: %w", name, err)
	}
	return r, us, nil
}

// Act sends a state and reads the proposal the resident makes for it.
func (p *Pool) Act(name string, t Target, state map[string]any, line []byte) (Reply, float64, error) {
	r, us, err := p.exchange(name, t, state, line)
	if err != nil {
		return Reply{}, us, fmt.Errorf("act: %w", err)
	}
	rep, err := r.proposal(name)
	if err != nil {
		return Reply{}, us, fmt.Errorf("read the reply of %s: %w", name, err)
	}
	return rep, us, nil
}

// Ask sends a line and returns the line the resident answers, unread.
func (p *Pool) Ask(name string, t Target, line []byte) ([]byte, error) {
	r, _, err := p.exchange(name, t, nil, line)
	if err != nil {
		return nil, fmt.Errorf("ask: %w", err)
	}
	raw, _ := r.(lineReply)
	return raw, nil
}

// Sense sends a state and reads the fields the resident adds to it.
func (p *Pool) Sense(name string, t Target, state map[string]any, line []byte) (map[string]any, float64, error) {
	r, us, err := p.exchange(name, t, state, line)
	if err != nil {
		return nil, us, fmt.Errorf("sense %s: %w", name, err)
	}
	out, err := r.fields(name)
	return out, us, err
}
