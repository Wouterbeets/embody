package eventlog

import (
	"bytes"
	"crypto/rand"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"sync"
	"sync/atomic"
	"time"
)

const MaxScanTokenSize = 4 * 1024 * 1024

type Envelope struct {
	ID         string          `json:"id"`
	Seq        int64           `json:"seq"`
	Name       string          `json:"name"`
	OccurredAt string          `json:"occurred_at"`
	Via        string          `json:"via"`
	By         string          `json:"by"`
	Payload    json.RawMessage `json:"payload"`
}

// RawEvent represents a pre-encoded JSON object payload ready for durable append.
type RawEvent struct {
	Name    string
	Via     string
	By      string
	Payload []byte
}

type commitReq struct {
	events    []RawEvent
	committed []Envelope
	wantEnvs  bool
	lastSeq   int64
	err       error
	done      chan struct{}
}

type Log struct {
	path string
	seq  atomic.Int64

	idSeed    uint64
	idCounter atomic.Uint64

	timeMu  sync.Mutex
	lastSec int64
	lastTS  string

	fileMu   sync.Mutex
	file     *os.File
	dirReady bool

	// Group commit queue for concurrent durable appends.
	gcMu      sync.Mutex
	gcRunning bool
	gcQueue   []*commitReq
	writeBuf  []byte
}

func Open(path string) *Log {
	var b [8]byte
	var seed uint64
	if _, err := rand.Read(b[:]); err == nil {
		seed = binary.BigEndian.Uint64(b[:])
	} else {
		seed = uint64(time.Now().UnixNano())
	}
	return &Log{
		path:   path,
		idSeed: seed,
	}
}

func (l *Log) Path() string {
	return l.path
}

func (l *Log) Seq() int64 {
	return l.seq.Load()
}

// SetSeq sets the tracked sequence number (used after parallel replay).
func (l *Log) SetSeq(seq int64) {
	l.seq.Store(seq)
}

// Close closes the underlying append file handle if open.
func (l *Log) Close() error {
	l.fileMu.Lock()
	defer l.fileMu.Unlock()
	if l.file != nil {
		err := l.file.Close()
		l.file = nil
		return err
	}
	return nil
}

func (l *Log) ensureFile() (*os.File, error) {
	l.fileMu.Lock()
	defer l.fileMu.Unlock()
	if l.file != nil {
		return l.file, nil
	}
	if !l.dirReady {
		if err := os.MkdirAll(filepath.Dir(l.path), 0o755); err != nil {
			return nil, err
		}
		l.dirReady = true
	}
	f, err := os.OpenFile(l.path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
	if err != nil {
		return nil, err
	}
	l.file = f
	return f, nil
}

// Replay reads every line sequentially with a reusable buffer.
// Missing files are treated as an empty log.
func (l *Log) Replay(fn func(Envelope) error) error {
	f, err := os.Open(l.path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil
		}
		return err
	}
	defer f.Close()

	var curSeq int64
	var lineNum int64
	err = scanLines(f, func(raw []byte) error {
		lineNum++
		if len(raw) == 0 {
			return nil
		}
		var env Envelope
		if err := json.Unmarshal(raw, &env); err != nil {
			return fmt.Errorf("%s line %d: %w", l.path, lineNum, err)
		}
		if env.Seq > curSeq {
			curSeq = env.Seq
		} else if env.Seq == 0 {
			curSeq++
			env.Seq = curSeq
		}
		if err := fn(env); err != nil {
			return fmt.Errorf("%s line %d (%s): %w", l.path, lineNum, env.Name, err)
		}
		return nil
	})
	if err != nil {
		return fmt.Errorf("%s scan: %w", l.path, err)
	}
	l.seq.Store(curSeq)
	return nil
}

// ReplayRawLines invokes fn sequentially for every non-empty line in the file.
// Missing files return nil. The byte slice passed to fn is only valid for the call.
func (l *Log) ReplayRawLines(fn func([]byte) error) error {
	f, err := os.Open(l.path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil
		}
		return err
	}
	defer f.Close()
	return scanLines(f, fn)
}

func scanLines(r io.Reader, fn func([]byte) error) error {
	buf := make([]byte, 256*1024)
	var carry []byte
	for {
		n, readErr := r.Read(buf)
		if n > 0 {
			data := buf[:n]
			for {
				idx := bytes.IndexByte(data, '\n')
				if idx < 0 {
					carry = append(carry, data...)
					break
				}
				var line []byte
				if len(carry) > 0 {
					carry = append(carry, data[:idx]...)
					line = carry
					carry = carry[:0]
				} else {
					line = data[:idx]
				}
				if len(line) > 0 && line[len(line)-1] == '\r' {
					line = line[:len(line)-1]
				}
				if len(line) > 0 {
					if err := fn(line); err != nil {
						return err
					}
				}
				data = data[idx+1:]
			}
		}
		if readErr != nil {
			if errors.Is(readErr, io.EOF) {
				if len(carry) > 0 {
					line := carry
					if line[len(line)-1] == '\r' {
						line = line[:len(line)-1]
					}
					if len(line) > 0 {
						return fn(line)
					}
				}
				return nil
			}
			return readErr
		}
	}
}

// ByteRange represents a newline-aligned byte slice [Start, End) of a file.
type ByteRange struct {
	Start int64
	End   int64
}

// PlanChunks splits path into up to numChunks newline-aligned byte ranges.
// Returns nil, 0, nil if the file does not exist or is empty.
func PlanChunks(path string, numChunks int, minChunkBytes int64) (*os.File, int64, []ByteRange, error) {
	f, err := os.Open(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, 0, nil, nil
		}
		return nil, 0, nil, err
	}
	fi, err := f.Stat()
	if err != nil {
		_ = f.Close()
		return nil, 0, nil, err
	}
	size := fi.Size()
	if size == 0 {
		return f, 0, nil, nil
	}
	if numChunks <= 0 {
		numChunks = runtime.GOMAXPROCS(0)
	}
	if minChunkBytes <= 0 {
		minChunkBytes = 4 * 1024 * 1024
	}
	if size < minChunkBytes || numChunks == 1 {
		return f, size, []ByteRange{{Start: 0, End: size}}, nil
	}
	maxChunks := int(size / minChunkBytes)
	if maxChunks < 1 {
		maxChunks = 1
	}
	if numChunks > maxChunks {
		numChunks = maxChunks
	}

	step := size / int64(numChunks)
	ranges := make([]ByteRange, 0, numChunks)
	var seekBuf [4096]byte
	var start int64
	for i := 1; i < numChunks; i++ {
		target := int64(i) * step
		if target <= start {
			continue
		}
		if target >= size {
			break
		}
		end := findNextNewline(f, target, size, seekBuf[:])
		if end > start {
			ranges = append(ranges, ByteRange{Start: start, End: end})
			start = end
		}
	}
	if start < size {
		ranges = append(ranges, ByteRange{Start: start, End: size})
	}
	return f, size, ranges, nil
}

func findNextNewline(f *os.File, pos, size int64, buf []byte) int64 {
	for pos < size {
		toRead := int64(len(buf))
		if pos+toRead > size {
			toRead = size - pos
		}
		n, err := f.ReadAt(buf[:toRead], pos)
		if n > 0 {
			if idx := bytes.IndexByte(buf[:n], '\n'); idx >= 0 {
				return pos + int64(idx) + 1
			}
			pos += int64(n)
		}
		if err != nil {
			if errors.Is(err, io.EOF) {
				return size
			}
			return size
		}
	}
	return size
}

// ReadRangeLines reads [r.Start, r.End) sequentially via ReadAt using a reusable buffer
// (no mmap, keeping file-backed RSS minimal) and calls fn for every non-empty line.
func ReadRangeLines(f *os.File, r ByteRange, buf []byte, fn func([]byte) error) error {
	if len(buf) == 0 {
		buf = make([]byte, 512*1024)
	}
	pos := r.Start
	var carry []byte
	for pos < r.End {
		toRead := int64(len(buf))
		if pos+toRead > r.End {
			toRead = r.End - pos
		}
		n, err := f.ReadAt(buf[:toRead], pos)
		if n > 0 {
			data := buf[:n]
			for {
				idx := bytes.IndexByte(data, '\n')
				if idx < 0 {
					carry = append(carry, data...)
					break
				}
				var line []byte
				if len(carry) > 0 {
					carry = append(carry, data[:idx]...)
					line = carry
					carry = carry[:0]
				} else {
					line = data[:idx]
				}
				if len(line) > 0 && line[len(line)-1] == '\r' {
					line = line[:len(line)-1]
				}
				if len(line) > 0 {
					if cbErr := fn(line); cbErr != nil {
						return cbErr
					}
				}
				data = data[idx+1:]
			}
			pos += int64(n)
		}
		if err != nil {
			if errors.Is(err, io.EOF) {
				break
			}
			return err
		}
	}
	if len(carry) > 0 {
		line := carry
		if line[len(line)-1] == '\r' {
			line = line[:len(line)-1]
		}
		if len(line) > 0 {
			return fn(line)
		}
	}
	return nil
}

type EventInput struct {
	Name    string
	Via     string
	By      string
	Payload any
}

// Append writes one or more JSONL envelopes to disk durably via group commit.
func (l *Log) Append(events ...EventInput) ([]Envelope, error) {
	if len(events) == 0 {
		return nil, nil
	}
	raws := make([]RawEvent, len(events))
	for i, ev := range events {
		payloadBytes, err := json.Marshal(ev.Payload)
		if err != nil {
			return nil, err
		}
		raws[i] = RawEvent{
			Name:    ev.Name,
			Via:     ev.Via,
			By:      ev.By,
			Payload: payloadBytes,
		}
	}
	req := &commitReq{
		events:   raws,
		wantEnvs: true,
		done:     make(chan struct{}),
	}
	l.submitCommit(req)
	return req.committed, req.err
}

// AppendRaw writes one or more pre-encoded JSONL events durably via group commit.
// Zero reflection is used on the hot path.
func (l *Log) AppendRaw(events ...RawEvent) error {
	_, err := l.AppendRawSeq(events...)
	return err
}

// AppendRawSeq writes one or more pre-encoded JSONL events durably via group commit
// and fdatasync, returning the committed sequence number of the last event.
func (l *Log) AppendRawSeq(events ...RawEvent) (int64, error) {
	if len(events) == 0 {
		return l.seq.Load(), nil
	}
	req := &commitReq{
		events: events,
		done:   make(chan struct{}),
	}
	l.submitCommit(req)
	return req.lastSeq, req.err
}

func (l *Log) submitCommit(req *commitReq) {
	l.gcMu.Lock()
	l.gcQueue = append(l.gcQueue, req)
	if l.gcRunning {
		l.gcMu.Unlock()
		<-req.done
		return
	}
	l.gcRunning = true
	l.gcMu.Unlock()

	for {
		l.gcMu.Lock()
		if len(l.gcQueue) == 0 {
			l.gcRunning = false
			l.gcMu.Unlock()
			return
		}
		batch := l.gcQueue
		l.gcQueue = nil
		l.gcMu.Unlock()

		l.flushBatch(batch)
	}
}

func (l *Log) flushBatch(batch []*commitReq) {
	f, err := l.ensureFile()
	if err != nil {
		for _, r := range batch {
			r.err = err
			close(r.done)
		}
		return
	}

	var est int
	for _, r := range batch {
		for _, ev := range r.events {
			est += len(ev.Payload) + len(ev.Name) + len(ev.Via) + len(ev.By) + 120
		}
	}
	buf := l.writeBuf[:0]
	if cap(buf) < est {
		buf = make([]byte, 0, est)
	}

	now := l.nowRFC3339()
	nextSeq := l.seq.Load()

	for _, r := range batch {
		if r.wantEnvs {
			r.committed = make([]Envelope, len(r.events))
		}
		for i, ev := range r.events {
			nextSeq++
			via := ev.Via
			if via == "" {
				via = "api"
			}
			by := ev.By
			if by == "" {
				by = "server"
			}
			id := l.nextIDBytes()

			buf = append(buf, `{"id":"`...)
			buf = append(buf, id[:]...)
			buf = append(buf, `","seq":`...)
			buf = strconv.AppendInt(buf, nextSeq, 10)
			buf = append(buf, `,"name":`...)
			buf = appendJSONString(buf, ev.Name)
			buf = append(buf, `,"occurred_at":"`...)
			buf = append(buf, now...)
			buf = append(buf, `","via":`...)
			buf = appendJSONString(buf, via)
			buf = append(buf, `,"by":`...)
			buf = appendJSONString(buf, by)
			buf = append(buf, `,"payload":`...)
			buf = append(buf, ev.Payload...)
			buf = append(buf, '}', '\n')

			if r.wantEnvs {
				r.committed[i] = Envelope{
					ID:         string(id[:]),
					Seq:        nextSeq,
					Name:       ev.Name,
					OccurredAt: now,
					Via:        via,
					By:         by,
					Payload:    ev.Payload,
				}
			}
		}
		r.lastSeq = nextSeq
	}

	err = writeAll(f, buf)
	if err == nil {
		err = syncFile(f)
	}
	if len(buf) <= 4*1024*1024 {
		l.writeBuf = buf[:0]
	} else {
		l.writeBuf = nil
	}

	if err != nil {
		l.fileMu.Lock()
		if l.file == f {
			_ = f.Close()
			l.file = nil
		}
		l.fileMu.Unlock()
	} else {
		l.seq.Store(nextSeq)
	}
	for _, r := range batch {
		if err != nil {
			r.err = err
			r.committed = nil
			r.lastSeq = 0
		}
		close(r.done)
	}
}

func writeAll(f *os.File, b []byte) error {
	for len(b) > 0 {
		n, err := f.Write(b)
		if err != nil {
			return err
		}
		b = b[n:]
	}
	return nil
}

func (l *Log) nextIDBytes() [16]byte {
	n := l.idCounter.Add(1)
	v := l.idSeed ^ (n * 0x9e3779b97f4a7c15)
	var raw [8]byte
	binary.BigEndian.PutUint64(raw[:], v)
	var out [16]byte
	hex.Encode(out[:], raw[:])
	return out
}

func (l *Log) nowRFC3339() string {
	sec := time.Now().Unix()
	l.timeMu.Lock()
	if sec == l.lastSec && l.lastTS != "" {
		ts := l.lastTS
		l.timeMu.Unlock()
		return ts
	}
	ts := time.Unix(sec, 0).UTC().Format(time.RFC3339)
	l.lastSec = sec
	l.lastTS = ts
	l.timeMu.Unlock()
	return ts
}

func appendJSONString(dst []byte, s string) []byte {
	dst = append(dst, '"')
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c >= 0x20 && c != '"' && c != '\\' {
			dst = append(dst, c)
			continue
		}
		switch c {
		case '"':
			dst = append(dst, '\\', '"')
		case '\\':
			dst = append(dst, '\\', '\\')
		case '\n':
			dst = append(dst, '\\', 'n')
		case '\r':
			dst = append(dst, '\\', 'r')
		case '\t':
			dst = append(dst, '\\', 't')
		default:
			const hexDigits = "0123456789abcdef"
			dst = append(dst, '\\', 'u', '0', '0', hexDigits[c>>4], hexDigits[c&0x0f])
		}
	}
	dst = append(dst, '"')
	return dst
}
