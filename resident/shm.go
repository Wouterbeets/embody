package resident

import (
	"bytes"
	"cmp"
	"encoding/binary"
	"errors"
	"fmt"
	"math"
	"os"
	"os/exec"
	"slices"
	"strconv"
	"strings"
	"sync/atomic"
	"syscall"
	"time"
	"unsafe"
)

const (
	shmMagic   = 0x31424D45
	shmVersion = 1
	offReady   = 8
	offReq     = 16
	offResp    = 24
	offNIn     = 32
	offNOut    = 36
	offNames   = 64
	namesSize  = 4096
	maxVals    = 512
	offIn      = offNames + namesSize
	offOut     = offIn + maxVals*8
	shmSize    = offOut + maxVals*8
)

// ValidateSHMFields checks the C resident handshake limits before generating source.
func ValidateSHMFields(inputs, outputs []string) error {
	if len(inputs) > maxVals || len(outputs) > maxVals {
		return fmt.Errorf("SHM supports at most %d inputs and %d outputs", maxVals, maxVals)
	}
	size := 0
	for _, fields := range [][]string{inputs, outputs} {
		for _, field := range fields {
			size += len(field) + 1
		}
	}
	if size > namesSize {
		return fmt.Errorf("SHM field names exceed %d bytes", namesSize)
	}
	return nil
}

type embodyInKind uint8

const (
	emNone embodyInKind = iota
	emMine
	emStep
	emSignal
	emFallback
)

type shmInput struct {
	steps      []PathStep
	emKind     embodyInKind
	fbSlot     string
	guessEntry int32
}

type shmActField struct {
	idx     int
	name    string
	jsonKey []byte
}

type shmPredField struct {
	idx    int
	tolIdx int // matching predict.tol.<name> index, or -1
	name   string
	steps  []PathStep
}

type shmOutLayout struct {
	wantIdx     int
	horizonIdx  int
	acts        []shmActField
	predExpects []shmPredField
	predTols    []shmPredField
	starTolIdx  int // predict.tol.* index, or -1
	actCap      int
}

type shmConn struct {
	cmd       *exec.Cmd
	path      string
	mem       []byte
	exited    chan struct{}
	req, resp *uint64
	in, out   []float64
	inputs    []shmInput
	outNames  []string
	layout    shmOutLayout
	seq       uint64
}

func shmDir() string {
	if st, err := os.Stat("/dev/shm"); err == nil && st.IsDir() {
		return "/dev/shm"
	}
	return os.TempDir()
}

func startShm(c *exec.Cmd, name string, timeout time.Duration) (*shmConn, error) {
	s, err := mapSegment(c, name)
	if err != nil {
		return nil, err
	}
	c.Env = append(c.Env, "EMBODY_SHM="+s.path)
	if err := c.Start(); err != nil {
		s.release()
		return nil, fmt.Errorf("start process: %w", err)
	}
	go func() {
		_ = c.Wait() // only its exit matters, not how it went
		close(s.exited)
	}()
	if err := s.handshake(timeout); err != nil {
		s.close()
		return nil, err
	}
	return s, nil
}

// mapSegment makes the file the two processes share and maps it here.
func mapSegment(c *exec.Cmd, name string) (*shmConn, error) {
	f, err := os.CreateTemp(shmDir(), "embody-"+strings.ReplaceAll(name, "/", "_")+"-*")
	if err != nil {
		return nil, fmt.Errorf("create shared memory: %w", err)
	}
	defer f.Close()
	if err := f.Truncate(shmSize); err != nil {
		os.Remove(f.Name())
		return nil, fmt.Errorf("size shared memory: %w", err)
	}
	mem, err := syscall.Mmap(int(f.Fd()), 0, shmSize, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED)
	if err != nil {
		os.Remove(f.Name())
		return nil, fmt.Errorf("map shared memory: %w", err)
	}
	binary.LittleEndian.PutUint32(mem[0:], shmMagic)
	binary.LittleEndian.PutUint32(mem[4:], shmVersion)
	return &shmConn{
		cmd: c, path: f.Name(), mem: mem, exited: make(chan struct{}),
		req: (*uint64)(unsafe.Pointer(&mem[offReq])), resp: (*uint64)(unsafe.Pointer(&mem[offResp])),
		in:  unsafe.Slice((*float64)(unsafe.Pointer(&mem[offIn])), maxVals),
		out: unsafe.Slice((*float64)(unsafe.Pointer(&mem[offOut])), maxVals),
	}, nil
}

// handshake waits for the resident to map the segment, then reads the fields it declared.
func (s *shmConn) handshake(timeout time.Duration) error {
	ready := (*uint32)(unsafe.Pointer(&s.mem[offReady]))
	for deadline := time.Now().Add(timeout); atomic.LoadUint32(ready) == 0; time.Sleep(50 * time.Microsecond) {
		if s.gone() {
			return fmt.Errorf("exited before it mapped %s: does it serve EMBODY_SHM?", s.path)
		}
		if time.Now().After(deadline) {
			return fmt.Errorf("did not map %s within %v: does it serve EMBODY_SHM?", s.path, timeout)
		}
	}
	nIn := int(binary.LittleEndian.Uint32(s.mem[offNIn:]))
	nOut := int(binary.LittleEndian.Uint32(s.mem[offNOut:]))
	if nIn > maxVals || nOut > maxVals {
		return fmt.Errorf("declares %d inputs and %d outputs, more than %d", nIn, nOut, maxVals)
	}
	names := bytes.Split(s.mem[offNames:offNames+namesSize], []byte{0})
	if len(names) < nIn+nOut {
		return errors.New("names its fields incompletely")
	}
	for _, n := range names[:nIn] {
		s.inputs = append(s.inputs, compileShmInput(string(n)))
	}
	for _, n := range names[nIn : nIn+nOut] {
		s.outNames = append(s.outNames, string(n))
	}
	s.out = s.out[:nOut]
	s.layout = buildShmOutLayout(s.outNames)
	return nil
}

func compileShmInput(name string) shmInput {
	in := shmInput{steps: CompilePath(name)}
	switch name {
	case "embody.mine":
		in.emKind = emMine
	case "embody.step":
		in.emKind = emStep
	case "embody.signal":
		in.emKind = emSignal
	default:
		if slot, ok := strings.CutPrefix(name, "embody.fallback."); ok {
			in.emKind = emFallback
			in.fbSlot = slot
		}
	}
	return in
}

func buildShmOutLayout(names []string) shmOutLayout {
	l := shmOutLayout{wantIdx: -1, horizonIdx: -1, starTolIdx: -1}
	tolByName := map[string]int{}
	for i, n := range names {
		field, predicts := strings.CutPrefix(n, "predict.")
		expect, expects := strings.CutPrefix(field, "expect.")
		tol, tols := strings.CutPrefix(field, "tol.")
		switch {
		case predicts && tols:
			l.predTols = append(l.predTols, shmPredField{idx: i, tolIdx: -1, name: tol})
			tolByName[tol] = i
			if tol == "*" {
				l.starTolIdx = i
			}
		case n == "want":
			l.wantIdx = i
		case !predicts:
			jk := make([]byte, 0, len(n)+3)
			jk = strconv.AppendQuote(jk, n)
			jk = append(jk, ':')
			l.acts = append(l.acts, shmActField{idx: i, name: n, jsonKey: jk})
		case field == "horizon":
			l.horizonIdx = i
		case expects:
			l.predExpects = append(l.predExpects, shmPredField{idx: i, tolIdx: -1, name: expect, steps: CompilePath(expect)})
		}
	}
	for i := range l.predExpects {
		if ti, ok := tolByName[l.predExpects[i].name]; ok {
			l.predExpects[i].tolIdx = ti
		}
	}
	slices.SortFunc(l.acts, func(a, b shmActField) int { return cmp.Compare(a.name, b.name) })
	l.actCap = 2 + len(l.acts)*24
	return l
}

func (s *shmConn) gone() bool {
	select {
	case <-s.exited:
		return true
	default:
		return false
	}
}

// Lookup follows the parts of a dotted key through a state's objects and
// lists: the way shm inputs are named, and guards read a state.
func Lookup(state map[string]any, path []string) (any, bool) {
	var v any = state
	for _, part := range path {
		switch m := v.(type) {
		case map[string]any:
			var ok bool
			if v, ok = m[part]; !ok {
				return nil, false
			}
		case []any:
			i, err := strconv.Atoi(part)
			if err != nil || i < 0 || i >= len(m) {
				return nil, false
			}
			v = m[i]
		default:
			return nil, false
		}
	}
	return v, true
}

func lookupSteps(state map[string]any, steps []PathStep) (any, bool) {
	if len(steps) == 1 {
		v, ok := state[steps[0].Key]
		return v, ok
	}
	var v any = state
	for _, st := range steps {
		switch m := v.(type) {
		case map[string]any:
			var ok bool
			if v, ok = m[st.Key]; !ok {
				return nil, false
			}
		case []any:
			if st.Idx < 0 || st.Idx >= len(m) {
				return nil, false
			}
			v = m[st.Idx]
		default:
			return nil, false
		}
	}
	return v, true
}

// Number reads a value of a state as a number: true is 1 and false is 0.
func Number(v any) (float64, bool) {
	switch v := v.(type) {
	case float64:
		return v, true
	case int:
		return float64(v), true
	case int64:
		return float64(v), true
	case bool:
		if v {
			return 1, true
		}
		return 0, true
	}
	return 0, false
}

func (s *shmConn) fillState(doc *State, state map[string]any, meta *EmbodyMeta) {
	if state == nil && doc != nil {
		s.fillDoc(doc, meta)
		return
	}
	for i := range s.inputs {
		in := &s.inputs[i]
		if in.emKind != emNone && meta != nil {
			s.in[i] = readEmbodyMeta(in, meta)
			continue
		}
		v, _ := lookupSteps(state, in.steps)
		n, ok := Number(v)
		if !ok {
			n = math.NaN() // what the state lacks, or is not a number
		}
		s.in[i] = n
	}
}

func (s *shmConn) fillDoc(doc *State, meta *EmbodyMeta) {
	var prevRootKey string
	var prevRootVal Val
	prevRootOK := false
	for i := range s.inputs {
		in := &s.inputs[i]
		if in.emKind != emNone && meta != nil {
			s.in[i] = readEmbodyMeta(in, meta)
			continue
		}
		steps := in.steps
		if len(steps) == 0 {
			s.in[i] = math.NaN()
			continue
		}
		rootKey := steps[0].Key
		var rootVal Val
		var ok bool
		if rootKey == prevRootKey {
			rootVal, ok = prevRootVal, prevRootOK
		} else {
			var idx int32
			rootVal, idx, ok = doc.LookupRootAt(rootKey, in.guessEntry)
			if ok {
				in.guessEntry = idx
			}
			prevRootKey, prevRootVal, prevRootOK = rootKey, rootVal, ok
		}
		if !ok {
			s.in[i] = math.NaN()
			continue
		}
		var v Val
		switch len(steps) {
		case 1:
			v, ok = rootVal, true
		case 2:
			if rootVal.Kind == ValArr {
				v, ok = doc.IndexArr(rootVal, steps[1].Idx)
			} else {
				v, ok = doc.LookupStepsFrom(rootVal, steps[1:])
			}
		default:
			v, ok = doc.LookupStepsFrom(rootVal, steps[1:])
		}
		if !ok {
			s.in[i] = math.NaN()
			continue
		}
		n, nok := v.Number()
		if !nok {
			n = math.NaN()
		}
		s.in[i] = n
	}
}

func readEmbodyMeta(in *shmInput, meta *EmbodyMeta) float64 {
	switch in.emKind {
	case emMine:
		if !meta.HasTold {
			return math.NaN()
		}
		if meta.Mine {
			return 1
		}
		return 0
	case emStep:
		if !meta.HasTold {
			return math.NaN()
		}
		return float64(meta.Step)
	case emSignal:
		return meta.Signal
	case emFallback:
		if meta.Fallbacks != nil && meta.Fallbacks[in.fbSlot] {
			return 1
		}
		return math.NaN()
	case emNone:
	}
	return math.NaN()
}

func (s *shmConn) ring() {
	s.seq++
	atomic.StoreUint64(s.req, s.seq)
}

func (s *shmConn) wait(timeout time.Duration) (reply, error) {
	var t0 time.Time
	for spins := 0; atomic.LoadUint64(s.resp) != s.seq; spins++ {
		if spins&1023 != 1023 {
			continue
		}
		if s.gone() {
			return nil, errors.New("exited")
		}
		if t0.IsZero() {
			t0 = time.Now()
		} else if time.Since(t0) > timeout {
			return nil, fmt.Errorf("timeout (%v)", timeout)
		}
	}
	return shmReply{names: s.outNames, vals: s.out, layout: &s.layout}, nil
}

func (s *shmConn) exchange(state map[string]any, _ []byte, timeout time.Duration) (reply, error) {
	s.fillState(nil, state, nil)
	s.ring()
	return s.wait(timeout)
}

func (s *shmConn) close() {
	_ = s.cmd.Process.Kill() // it may have exited already
	<-s.exited
	s.release()
}

func (s *shmConn) release() {
	_ = syscall.Munmap(s.mem) // nothing to do about a mapping that will not go
	os.Remove(s.path)
}
