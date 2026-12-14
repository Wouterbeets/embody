// Package resident keeps reflexes running between states and speaks their protocols.
package resident

import (
	"context"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"os/exec"
	"strings"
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

type shmReply struct {
	names  []string
	vals   []float64
	layout *shmOutLayout
}

func (rec shmReply) fields(string) (map[string]any, error) {
	return record{names: rec.names, vals: rec.vals}.fields("")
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

type stderrTail struct {
	mu  sync.Mutex
	buf []byte
}

func (s *stderrTail) Write(p []byte) (int, error) {
	_, _ = os.Stderr.Write(p)
	s.mu.Lock()
	if len(p) >= 512 {
		s.buf = append(s.buf[:0], p[len(p)-512:]...)
	} else {
		s.buf = append(s.buf, p...)
		if len(s.buf) > 512 {
			s.buf = append(s.buf[:0], s.buf[len(s.buf)-512:]...)
		}
	}
	s.mu.Unlock()
	return len(p), nil
}

func (s *stderrTail) tail() string {
	if s == nil {
		return ""
	}
	s.mu.Lock()
	out := strings.TrimSpace(Tail(s.buf, 400))
	s.mu.Unlock()
	return out
}

func withStderr(err error, tail string) error {
	if err == nil || tail == "" {
		return err
	}
	return fmt.Errorf("%w: %s", err, tail)
}

type proc struct {
	mu     sync.Mutex
	target Target
	conn   conn
	stderr *stderrTail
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
	all := make([]*proc, 0, len(p.procs))
	for name, pr := range p.procs {
		all = append(all, pr)
		delete(p.procs, name)
	}
	p.mu.Unlock()
	for _, pr := range all {
		pr.closeLocked()
	}
}

func (p *Pool) Drop(name string) {
	p.mu.Lock()
	pr := p.procs[name]
	delete(p.procs, name)
	p.mu.Unlock()
	if pr != nil {
		pr.closeLocked()
	}
}

func (pr *proc) closeLocked() {
	pr.mu.Lock()
	if pr.conn != nil {
		pr.conn.close()
		pr.conn = nil
	}
	pr.mu.Unlock()
}

func (p *Pool) dropIfSame(name string, pr *proc) string {
	p.mu.Lock()
	if p.procs[name] == pr {
		delete(p.procs, name)
	}
	p.mu.Unlock()
	if pr.conn != nil {
		pr.conn.close()
		pr.conn = nil
	}
	return pr.stderr.tail()
}

func (p *Pool) command(t Target) (*exec.Cmd, *stderrTail) {
	c := exec.Command(t.Path)
	c.Dir = p.dir
	c.Env = append(os.Environ(), p.env...)
	tail := &stderrTail{}
	c.Stderr = tail
	return c, tail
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

func (p *Pool) connect(name string, t Target) (*proc, error) {
	p.mu.Lock()
	if r := p.procs[name]; r != nil && r.target == t {
		p.mu.Unlock()
		return r, nil
	}
	old := p.procs[name]
	delete(p.procs, name)
	p.mu.Unlock()
	if old != nil {
		old.closeLocked()
	}
	if err := p.build(t); err != nil {
		return nil, fmt.Errorf("build %s: %w", name, err)
	}
	var c conn
	var err error
	cmd, tail := p.command(t)
	switch t.Protocol {
	case OneShot, JSONL:
		c, err = startPipe(cmd)
	case SHM:
		c, err = startShm(cmd, name, p.Timeout)
	default:
		return nil, fmt.Errorf("protocol %q is not one embody speaks (jsonl, shm)", t.Protocol)
	}
	if err != nil {
		return nil, withStderr(fmt.Errorf("start %s: %w", name, err), tail.tail())
	}
	pr := &proc{target: t, conn: c, stderr: tail}
	p.mu.Lock()
	if prev := p.procs[name]; prev != nil {
		delete(p.procs, name)
		old = prev
	} else {
		old = nil
	}
	p.procs[name] = pr
	p.mu.Unlock()
	if old != nil {
		old.closeLocked()
	}
	return pr, nil
}

// acquire returns a connected *proc with pr.mu locked.
func (p *Pool) acquire(name string, t Target) (*proc, error) {
	for range 2 {
		pr, err := p.connect(name, t)
		if err != nil {
			return nil, fmt.Errorf("resident start %s: %w", name, err)
		}
		pr.mu.Lock()
		if pr.conn != nil {
			return pr, nil
		}
		pr.mu.Unlock()
	}
	return nil, fmt.Errorf("resident start %s: closed during acquire", name)
}

func (p *Pool) Start(name string, t Target) error {
	if _, err := p.connect(name, t); err != nil {
		return fmt.Errorf("resident start %s: %w", name, err)
	}
	return nil
}

// Act sends a state and reads the proposal the resident makes for it.
func (p *Pool) Act(name string, t Target, state map[string]any, line []byte) (Reply, float64, error) {
	return p.ActState(name, t, nil, state, nil, line)
}

// ActState sends a state (from doc or map, plus optional SHM EmbodyMeta) and reads the proposal.
func (p *Pool) ActState(name string, t Target, doc *State, state map[string]any, meta *EmbodyMeta, line []byte) (Reply, float64, error) {
	pr, err := p.acquire(name, t)
	if err != nil {
		return Reply{}, 0, fmt.Errorf("act: %w", err)
	}
	defer pr.mu.Unlock()
	t0 := time.Now()
	var r reply
	if sc, ok := pr.conn.(*shmConn); ok {
		sc.fillState(doc, state, meta)
		sc.ring()
		r, err = sc.wait(p.Timeout)
	} else {
		r, err = pr.conn.exchange(state, line, p.Timeout)
	}
	us := float64(time.Since(t0).Nanoseconds()) / 1000.0
	if err != nil {
		tail := p.dropIfSame(name, pr)
		return Reply{}, us, withStderr(fmt.Errorf("act: resident %s: %w", name, err), tail)
	}
	rep, err := r.proposal(name)
	if err != nil {
		return Reply{}, us, fmt.Errorf("read the reply of %s: %w", name, err)
	}
	return rep, us, nil
}

// SHMBatchReq is one SHM reflex request in a parallel batch.
type SHMBatchReq struct {
	Name   string
	Target Target
	Meta   EmbodyMeta
}

// SHMBatchResp holds a zero-alloc SHM snapshot until a reflex is actually chosen.
type SHMBatchResp struct {
	Want       float64
	HasWant    bool
	HasPredict bool
	Horizon    int
	NearCount  int
	Near1      NearItem
	layout     *shmOutLayout
	valsBuf    [32]float64
	vals       []float64
	Err        error
}

// ActBatchSHM rings all SHM residents in reqs before waiting so they run in parallel across cores.
func (p *Pool) ActBatchSHM(reqs []SHMBatchReq, out []SHMBatchResp, doc *State, state map[string]any) float64 {
	n := len(reqs)
	var stackProcs [8]*proc
	var stackConns [8]*shmConn
	var procs []*proc
	var conns []*shmConn
	if n > len(stackProcs) {
		procs = make([]*proc, n)
		conns = make([]*shmConn, n)
	} else {
		procs = stackProcs[:n]
		conns = stackConns[:n]
	}
	t0 := time.Now()
	for i := range reqs {
		out[i].Err = nil
		req := &reqs[i]
		pr, err := p.acquire(req.Name, req.Target)
		if err != nil {
			out[i].Err = fmt.Errorf("act: %w", err)
			continue
		}
		sc, ok := pr.conn.(*shmConn)
		if !ok {
			pr.mu.Unlock()
			out[i].Err = fmt.Errorf("act: resident %s is not shm", req.Name)
			continue
		}
		procs[i] = pr
		conns[i] = sc
		sc.fillState(doc, state, &req.Meta)
		sc.ring()
	}
	for i := range reqs {
		sc := conns[i]
		if sc == nil {
			continue
		}
		pr := procs[i]
		_, err := sc.wait(p.Timeout)
		if err != nil {
			tail := p.dropIfSame(reqs[i].Name, pr)
			pr.mu.Unlock()
			out[i].Err = withStderr(fmt.Errorf("act: resident %s: %w", reqs[i].Name, err), tail)
			continue
		}
		sc.layout.snapshot(reqs[i].Name, sc.out, &out[i])
		pr.mu.Unlock()
	}
	return float64(time.Since(t0).Nanoseconds()) / 1000.0
}

// JSONLBatchReq is one JSONL resident request in a parallel pipe batch.
type JSONLBatchReq struct {
	Name   string
	Target Target
	Line   []byte
}

// JSONLBatchResp is one JSONL resident result from ActBatchJSONL.
type JSONLBatchResp struct {
	Reply Reply
	Err   error
}

// ActBatchJSONL writes all JSONL requests before reading replies so residents
// compute in parallel across cores with zero goroutine overhead.
func (p *Pool) ActBatchJSONL(reqs []JSONLBatchReq, out []JSONLBatchResp) float64 {
	n := len(reqs)
	var stackProcs [8]*proc
	var stackConns [8]*pipeConn
	var procs []*proc
	var conns []*pipeConn
	if n > len(stackProcs) {
		procs = make([]*proc, n)
		conns = make([]*pipeConn, n)
	} else {
		procs = stackProcs[:n]
		conns = stackConns[:n]
	}
	t0 := time.Now()
	for i := range reqs {
		out[i] = JSONLBatchResp{}
		req := &reqs[i]
		pr, err := p.acquire(req.Name, req.Target)
		if err != nil {
			out[i].Err = fmt.Errorf("act: %w", err)
			continue
		}
		pc, ok := pr.conn.(*pipeConn)
		if !ok {
			pr.mu.Unlock()
			out[i].Err = fmt.Errorf("act: resident %s is not jsonl", req.Name)
			continue
		}
		if err := pc.writeLine(req.Line); err != nil {
			tail := p.dropIfSame(req.Name, pr)
			pr.mu.Unlock()
			out[i].Err = withStderr(fmt.Errorf("act: resident %s: %w", req.Name, err), tail)
			continue
		}
		procs[i] = pr
		conns[i] = pc
	}
	for i := range reqs {
		pc := conns[i]
		if pc == nil {
			continue
		}
		pr := procs[i]
		r, err := pc.readLine(p.Timeout)
		if err != nil {
			tail := p.dropIfSame(reqs[i].Name, pr)
			pr.mu.Unlock()
			out[i].Err = withStderr(fmt.Errorf("act: resident %s: %w", reqs[i].Name, err), tail)
			continue
		}
		rep, err := r.proposal(reqs[i].Name)
		pr.mu.Unlock()
		if err != nil {
			out[i].Err = fmt.Errorf("read the reply of %s: %w", reqs[i].Name, err)
			continue
		}
		out[i].Reply = rep
	}
	return float64(time.Since(t0).Nanoseconds()) / 1000.0
}

// Ask sends a line and returns the line the resident answers, unread.
func (p *Pool) Ask(name string, t Target, line []byte) ([]byte, error) {
	pr, err := p.acquire(name, t)
	if err != nil {
		return nil, fmt.Errorf("ask: %w", err)
	}
	defer pr.mu.Unlock()
	r, err := pr.conn.exchange(nil, line, p.Timeout)
	if err != nil {
		tail := p.dropIfSame(name, pr)
		return nil, withStderr(fmt.Errorf("ask: resident %s: %w", name, err), tail)
	}
	raw, _ := r.(lineReply)
	return raw, nil
}

// Sense sends a state and reads the fields the resident adds to it.
func (p *Pool) Sense(name string, t Target, state map[string]any, line []byte) (map[string]any, error) {
	pr, err := p.acquire(name, t)
	if err != nil {
		return nil, fmt.Errorf("sense %s: %w", name, err)
	}
	defer pr.mu.Unlock()
	r, err := pr.conn.exchange(state, line, p.Timeout)
	if err != nil {
		tail := p.dropIfSame(name, pr)
		return nil, withStderr(fmt.Errorf("sense %s: resident %s: %w", name, name, err), tail)
	}
	return r.fields(name)
}
