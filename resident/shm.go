package resident

import (
	"bytes"
	"encoding/binary"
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

type segment struct {
	key string
	idx int
}

type shmConn struct {
	cmd      *exec.Cmd
	path     string
	mem      []byte
	exited   chan struct{}
	req      *uint64
	resp     *uint64
	in       []float64
	out      []float64
	inPaths  [][]segment
	outNames []string
	seq      uint64
}

func shmDir() string {
	if st, err := os.Stat("/dev/shm"); err == nil && st.IsDir() {
		return "/dev/shm"
	}
	return os.TempDir()
}

func startShm(c *exec.Cmd, name string, timeout time.Duration) (*shmConn, error) {
	f, err := os.CreateTemp(shmDir(), "embody-"+strings.ReplaceAll(name, "/", "_")+"-*")
	if err != nil {
		return nil, fmt.Errorf("create shared memory: %w", err)
	}
	path := f.Name()
	if err := f.Truncate(shmSize); err != nil {
		f.Close()
		os.Remove(path)
		return nil, fmt.Errorf("size shared memory: %w", err)
	}
	mem, err := syscall.Mmap(int(f.Fd()), 0, shmSize, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED)
	f.Close()
	if err != nil {
		os.Remove(path)
		return nil, fmt.Errorf("map shared memory: %w", err)
	}
	binary.LittleEndian.PutUint32(mem[0:], shmMagic)
	binary.LittleEndian.PutUint32(mem[4:], shmVersion)
	s := &shmConn{
		cmd:    c,
		path:   path,
		mem:    mem,
		exited: make(chan struct{}),
		req:    (*uint64)(unsafe.Pointer(&mem[offReq])),
		resp:   (*uint64)(unsafe.Pointer(&mem[offResp])),
		in:     unsafe.Slice((*float64)(unsafe.Pointer(&mem[offIn])), maxVals),
		out:    unsafe.Slice((*float64)(unsafe.Pointer(&mem[offOut])), maxVals),
	}
	c.Env = append(c.Env, "EMBODY_SHM="+path)
	if err := c.Start(); err != nil {
		s.release()
		return nil, fmt.Errorf("start process: %w", err)
	}
	go func() {
		c.Wait()
		close(s.exited)
	}()
	ready := (*uint32)(unsafe.Pointer(&mem[offReady]))
	deadline := time.Now().Add(timeout)
	for atomic.LoadUint32(ready) == 0 {
		select {
		case <-s.exited:
			s.close()
			return nil, fmt.Errorf("exited before it mapped %s: does it serve EMBODY_SHM?", path)
		default:
		}
		if time.Now().After(deadline) {
			s.close()
			return nil, fmt.Errorf("did not map %s within %v: does it serve EMBODY_SHM?", path, timeout)
		}
		time.Sleep(50 * time.Microsecond)
	}
	nIn := int(binary.LittleEndian.Uint32(mem[offNIn:]))
	nOut := int(binary.LittleEndian.Uint32(mem[offNOut:]))
	if nIn > maxVals || nOut > maxVals {
		s.close()
		return nil, fmt.Errorf("declares %d inputs and %d outputs, more than %d", nIn, nOut, maxVals)
	}
	names := bytes.Split(mem[offNames:offNames+namesSize], []byte{0})
	if len(names) < nIn+nOut {
		s.close()
		return nil, fmt.Errorf("names its fields incompletely")
	}
	for _, n := range names[:nIn] {
		s.inPaths = append(s.inPaths, splitPath(string(n)))
	}
	for _, n := range names[nIn : nIn+nOut] {
		s.outNames = append(s.outNames, string(n))
	}
	s.out = s.out[:nOut]
	return s, nil
}

func splitPath(name string) []segment {
	var out []segment
	for _, k := range strings.Split(name, ".") {
		idx, err := strconv.Atoi(k)
		if err != nil {
			idx = -1
		}
		out = append(out, segment{key: k, idx: idx})
	}
	return out
}

func lookup(state map[string]any, path []segment) float64 {
	var v any = state
	for _, seg := range path {
		switch m := v.(type) {
		case map[string]any:
			v = m[seg.key]
		case []any:
			if seg.idx < 0 || seg.idx >= len(m) {
				return math.NaN()
			}
			v = m[seg.idx]
		default:
			return math.NaN()
		}
	}
	switch x := v.(type) {
	case float64:
		return x
	case bool:
		if x {
			return 1
		}
		return 0
	case int:
		return float64(x)
	}
	return math.NaN()
}

func (s *shmConn) exchange(state map[string]any, _ []byte, timeout time.Duration) (reply, error) {
	for i, p := range s.inPaths {
		s.in[i] = lookup(state, p)
	}
	s.seq++
	atomic.StoreUint64(s.req, s.seq)
	t0 := time.Now()
	for spins := 0; atomic.LoadUint64(s.resp) != s.seq; spins++ {
		if spins&1023 != 1023 {
			continue
		}
		select {
		case <-s.exited:
			return reply{}, fmt.Errorf("exited")
		default:
		}
		if time.Since(t0) > timeout {
			return reply{}, fmt.Errorf("timeout (%v)", timeout)
		}
	}
	return reply{names: s.outNames, vals: append([]float64(nil), s.out...)}, nil
}

func (s *shmConn) close() {
	if s.cmd.Process != nil {
		s.cmd.Process.Kill()
		<-s.exited
	}
	s.release()
}

func (s *shmConn) release() {
	if s.mem != nil {
		syscall.Munmap(s.mem)
		s.mem = nil
	}
	os.Remove(s.path)
}
