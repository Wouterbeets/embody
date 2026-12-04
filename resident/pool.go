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

type Target struct {
	Path     string
	Cmd      string
	Rev      string
	Protocol string
}

func (t Target) id() string { return t.Protocol + "\x00" + t.Path + "\x00" + t.Cmd + "\x00" + t.Rev }

func (t Target) String() string {
	if t.Path != "" {
		return t.Path
	}
	return t.Cmd
}

type conn interface {
	exchange(state map[string]any, line []byte, timeout time.Duration) (reply, error)
	close()
}

type reply struct {
	raw   []byte
	names []string
	vals  []float64
}

type proc struct {
	id   string
	conn conn
}

type Pool struct {
	mu           sync.Mutex
	procs        map[string]*proc
	dir          string
	env          []string
	Timeout      time.Duration
	BuildTimeout time.Duration
}

func NewPool(dir string, env []string) *Pool {
	return &Pool{
		procs:        map[string]*proc{},
		dir:          dir,
		env:          env,
		Timeout:      3 * time.Second,
		BuildTimeout: 15 * time.Minute,
	}
}

func (p *Pool) Close() {
	p.mu.Lock()
	defer p.mu.Unlock()
	for k, r := range p.procs {
		r.conn.close()
		delete(p.procs, k)
	}
}

func (p *Pool) Drop(name string) {
	if p == nil {
		return
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	if r, ok := p.procs[name]; ok {
		r.conn.close()
		delete(p.procs, name)
	}
}

func (p *Pool) command(t Target) *exec.Cmd {
	var c *exec.Cmd
	if t.Path != "" {
		c = exec.Command(t.Path)
	} else {
		c = exec.Command("sh", "-c", t.Cmd)
	}
	c.Dir = p.dir
	c.Env = append(os.Environ(), p.env...)
	c.Stderr = os.Stderr
	return c
}

func (p *Pool) Build(t Target) error {
	if t.Path == "" {
		return nil
	}
	return Build(t.Path, p.dir, p.env, p.BuildTimeout)
}

func Build(path, dir string, env []string, timeout time.Duration) error {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	c := exec.CommandContext(ctx, path)
	c.Dir = dir
	c.Env = append(append(os.Environ(), env...), "EMBODY_BUILD_ONLY=1")
	out, err := c.CombinedOutput()
	if err != nil {
		return fmt.Errorf("build %s: %w: %s", path, err, Tail(out, 800))
	}
	return nil
}

func Tail(b []byte, n int) string {
	if len(b) > n {
		b = b[len(b)-n:]
	}
	return string(b)
}

func (p *Pool) connect(name string, t Target) (conn, error) {
	if r := p.procs[name]; r != nil {
		if r.id == t.id() {
			return r.conn, nil
		}
		r.conn.close()
		delete(p.procs, name)
	}
	if err := p.Build(t); err != nil {
		return nil, fmt.Errorf("build %s: %w", name, err)
	}
	var c conn
	var err error
	switch t.Protocol {
	case "", "jsonl":
		c, err = startPipe(p.command(t))
	case "shm":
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
		return reply{}, 0, fmt.Errorf("resident start %s: %w", name, err)
	}
	t0 := time.Now()
	r, err := c.exchange(state, line, p.Timeout)
	us := float64(time.Since(t0).Nanoseconds()) / 1000.0
	if err != nil {
		c.close()
		delete(p.procs, name)
		return reply{}, us, fmt.Errorf("resident %s: %w", name, err)
	}
	return r, us, nil
}

func (p *Pool) Act(name string, t Target, state map[string]any, line []byte) ([]json.RawMessage, *Predict, string, float64, error) {
	r, us, err := p.exchange(name, t, state, line)
	if err != nil {
		return nil, nil, "", us, fmt.Errorf("act: %w", err)
	}
	if r.names != nil {
		act, pred, err := fromRecord(name, r.names, r.vals)
		if err != nil {
			return nil, nil, "", us, fmt.Errorf("read the reply of %s: %w", name, err)
		}
		return []json.RawMessage{act}, pred, "", us, nil
	}
	acts, pred, wake, err := ParseLine(name, r.raw)
	if err != nil {
		return nil, nil, "", us, fmt.Errorf("read the reply of %s: %w", name, err)
	}
	return acts, pred, wake, us, nil
}

func (p *Pool) Ask(name string, t Target, line []byte) ([]byte, error) {
	r, _, err := p.exchange(name, t, nil, line)
	if err != nil {
		return nil, fmt.Errorf("ask: %w", err)
	}
	return r.raw, nil
}

func (p *Pool) Sense(name string, t Target, state map[string]any, line []byte) (map[string]any, float64, error) {
	r, us, err := p.exchange(name, t, state, line)
	if err != nil {
		return nil, us, fmt.Errorf("sense %s: %w", name, err)
	}
	out := map[string]any{}
	if r.names != nil {
		for i, n := range r.names {
			if !math.IsNaN(r.vals[i]) {
				out[n] = r.vals[i]
			}
		}
		return out, us, nil
	}
	if err := json.Unmarshal(r.raw, &out); err != nil {
		return nil, us, fmt.Errorf("resident %s invalid json object: %w", name, err)
	}
	return out, us, nil
}
