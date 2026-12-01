package resident

import (
	"bufio"
	"bytes"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"time"
)

type pipeConn struct {
	cmd  *exec.Cmd
	in   io.WriteCloser
	out  *os.File
	r    *bufio.Reader
	buf  []byte
	done bool
}

func startPipe(c *exec.Cmd) (*pipeConn, error) {
	in, err := c.StdinPipe()
	if err != nil {
		return nil, fmt.Errorf("stdin pipe: %w", err)
	}
	pr, pw, err := os.Pipe()
	if err != nil {
		in.Close()
		return nil, fmt.Errorf("stdout pipe: %w", err)
	}
	c.Stdout = pw
	if err := c.Start(); err != nil {
		in.Close()
		pr.Close()
		pw.Close()
		return nil, fmt.Errorf("start process: %w", err)
	}
	pw.Close()
	return &pipeConn{cmd: c, in: in, out: pr, r: bufio.NewReaderSize(pr, 64*1024)}, nil
}

func (pc *pipeConn) exchange(_ map[string]any, line []byte, timeout time.Duration) (reply, error) {
	pc.buf = append(append(pc.buf[:0], bytes.TrimSpace(line)...), '\n')
	if _, err := pc.in.Write(pc.buf); err != nil {
		return reply{}, fmt.Errorf("write: %w", err)
	}
	pc.out.SetReadDeadline(time.Now().Add(timeout))
	b, err := pc.r.ReadBytes('\n')
	if errors.Is(err, os.ErrDeadlineExceeded) {
		return reply{}, fmt.Errorf("timeout (%v)", timeout)
	}
	if err != nil {
		return reply{}, fmt.Errorf("read: %w", err)
	}
	return reply{raw: bytes.TrimSpace(b)}, nil
}

func (pc *pipeConn) close() {
	if pc.done {
		return
	}
	pc.done = true
	pc.in.Close()
	if pc.cmd.Process != nil {
		pc.cmd.Process.Kill()
		pc.cmd.Wait()
	}
	pc.out.Close()
}
