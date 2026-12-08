package resident

import (
	"bytes"
	"encoding/binary"
	"errors"
	"fmt"
	"math"
	"os"
	"os/exec"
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

type shmConn struct {
	cmd       *exec.Cmd
	path      string
	mem       []byte
	exited    chan struct{}
	req, resp *uint64
	in, out   []float64
	inPaths   [][]string
	outNames  []string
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
		s.inPaths = append(s.inPaths, strings.Split(string(n), "."))
	}
	for _, n := range names[nIn : nIn+nOut] {
		s.outNames = append(s.outNames, string(n))
	}
	s.out = s.out[:nOut]
	return nil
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

func (s *shmConn) exchange(state map[string]any, _ []byte, timeout time.Duration) (reply, error) {
	for i, p := range s.inPaths {
		v, _ := Lookup(state, p)
		n, ok := Number(v)
		if !ok {
			n = math.NaN() // what the state lacks, or is not a number
		}
		s.in[i] = n
	}
	s.seq++
	atomic.StoreUint64(s.req, s.seq)
	t0 := time.Now()
	for spins := 0; atomic.LoadUint64(s.resp) != s.seq; spins++ {
		if spins&1023 != 1023 {
			continue
		}
		if s.gone() {
			return nil, errors.New("exited")
		}
		if time.Since(t0) > timeout {
			return nil, fmt.Errorf("timeout (%v)", timeout)
		}
	}
	return record{names: s.outNames, vals: append([]float64(nil), s.out...)}, nil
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
