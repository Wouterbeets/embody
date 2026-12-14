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
	cmd         *exec.Cmd
	in          io.WriteCloser
	out         *os.File
	r           *bufio.Reader
	buf         []byte
	deadlineSet time.Time
	deadlineDur time.Duration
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
	defer pw.Close()
	c.Stdout = pw
	if err := c.Start(); err != nil {
		in.Close()
		pr.Close()
		return nil, fmt.Errorf("start process: %w", err)
	}
	return &pipeConn{cmd: c, in: in, out: pr, r: bufio.NewReaderSize(pr, 64*1024)}, nil
}

func (pc *pipeConn) writeLine(line []byte) error {
	pc.buf = append(append(pc.buf[:0], bytes.TrimSpace(line)...), '\n')
	if _, err := pc.in.Write(pc.buf); err != nil {
		return fmt.Errorf("write: %w", err)
	}
	return nil
}

func (pc *pipeConn) readLine(timeout time.Duration) (reply, error) {
	if pc.r.Buffered() == 0 {
		now := time.Now()
		refresh := timeout / 4
		if refresh > 500*time.Millisecond {
			refresh = 500 * time.Millisecond
		}
		if timeout != pc.deadlineDur || now.Sub(pc.deadlineSet) >= refresh {
			if err := pc.out.SetReadDeadline(now.Add(timeout)); err != nil {
				return nil, fmt.Errorf("set the read deadline: %w", err)
			}
			pc.deadlineSet, pc.deadlineDur = now, timeout
		}
	}
	b, err := pc.r.ReadBytes('\n')
	if errors.Is(err, os.ErrDeadlineExceeded) {
		return nil, fmt.Errorf("timeout (%v)", timeout)
	}
	if err != nil {
		return nil, fmt.Errorf("read: %w", err)
	}
	return lineReply(bytes.TrimSpace(b)), nil
}

func (pc *pipeConn) exchange(_ map[string]any, line []byte, timeout time.Duration) (reply, error) {
	if err := pc.writeLine(line); err != nil {
		return nil, err
	}
	return pc.readLine(timeout)
}

// close ends a process embody is done with: how it exits says nothing worth keeping.
func (pc *pipeConn) close() {
	pc.in.Close()
	_ = pc.cmd.Process.Kill()
	_ = pc.cmd.Wait()
	pc.out.Close()
}
