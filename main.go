package main

import (
	"bytes"
	_ "embed"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"embody/resident"
)

//go:embed README.md
var contract string

//go:embed mind.md
var lesson string

type wakeEvery struct {
	Steps int
	Dur   time.Duration
}

func (w *wakeEvery) UnmarshalJSON(b []byte) error {
	var n int
	if err := json.Unmarshal(b, &n); err == nil {
		w.Steps, w.Dur = n, 0
		return nil
	}
	var s string
	if err := json.Unmarshal(b, &s); err == nil {
		if s == "" {
			w.Steps, w.Dur = 0, 0
			return nil
		}
		d, err := time.ParseDuration(s)
		if err != nil {
			return fmt.Errorf("wake_every: %w", err)
		}
		w.Steps, w.Dur = 0, d
		return nil
	}
	return fmt.Errorf("wake_every must be an integer (steps) or duration string (e.g. \"5m\")")
}

type wakeNotice struct {
	source string
	rev    string
	why    string
	state  []byte
}

type limits struct {
	PerStep     int       `json:"per_step"`
	PerDay      int       `json:"per_day"`
	Free        []string  `json:"free"`
	Stall       int       `json:"stall"`
	Deopt       int       `json:"deopt"`
	MindPerDay  int       `json:"mind_per_day"`
	MindTimeout string    `json:"mind_timeout"`
	GateTimeout string    `json:"gate_timeout"`
	Retries     *int      `json:"retries"`
	Patient     bool      `json:"patient"`
	WakeEvery   wakeEvery `json:"wake_every"`
	WakeDaily   string    `json:"wake_daily"`
	WaitOnEmpty *bool     `json:"wait_on_empty"`
	WarmMind    bool      `json:"warm_mind"`
	TrySkip     []string  `json:"try_skip"`
}

type agent struct {
	dir, home, work, runs string
	limits                limits
	graph                 map[string]*edge
	tampered              map[string]bool
	deopted               map[string]bool
	pool                  *resident.Pool
	step, stepSent        int
	sent                  []time.Time
	owed                  map[string]*belief
	surprised             map[string]bool
	due                   map[int][]*resident.Predict
	misses                map[string]int
	pending               []byte
	reflexUs              float64
	thinking              chan *thought
	later                 []wakeNotice
	lastWake              int
	lastWakeAt            time.Time
	asked                 map[string]bool
	warm                  *warmMind
	applyCh               chan applyReq
	sleepCh               chan sleepReq
	nudgeCh               chan nudgeReq
	lastState             []byte
}

func open(dir string) (*agent, error) {
	dir, err := filepath.Abs(dir)
	if err != nil {
		return nil, fmt.Errorf("resolve the agent folder: %w", err)
	}
	a := &agent{
		dir: dir, home: filepath.Join(dir, "home"), work: filepath.Join(dir, "work"), runs: filepath.Join(dir, "runs"),
		tampered: map[string]bool{}, deopted: map[string]bool{}, owed: map[string]*belief{},
		asked: map[string]bool{}, surprised: map[string]bool{}, due: map[int][]*resident.Predict{}, misses: map[string]int{},
		lastWakeAt: time.Now(), applyCh: make(chan applyReq), sleepCh: make(chan sleepReq), nudgeCh: make(chan nudgeReq),
	}
	a.limits = limits{Stall: 3, Deopt: 3}
	if raw, err := os.ReadFile(filepath.Join(dir, "limits.json")); err == nil {
		dec := json.NewDecoder(bytes.NewReader(raw))
		dec.DisallowUnknownFields()
		if err := dec.Decode(&a.limits); err != nil {
			return nil, fmt.Errorf("limits.json: %w", err)
		}
	}
	if !a.limits.WarmMind && mindWantsStream(filepath.Join(dir, "mind")) {
		a.limits.WarmMind = true
	}
	for _, d := range []string{a.home, a.work, a.runs} {
		if err := os.MkdirAll(d, 0o755); err != nil {
			return nil, fmt.Errorf("make %s: %w", d, err)
		}
	}
	if err := ensureGraphView(a.home); err != nil {
		return nil, fmt.Errorf("install the graph view: %w", err)
	}
	if err := ensureDefaults(a.dir, a.home); err != nil {
		return nil, fmt.Errorf("seed defaults: %w", err)
	}
	if a.limits.PerDay > 0 {
		if a.sent, err = sentSince(a.home, time.Now().Add(-24*time.Hour)); err != nil {
			return nil, fmt.Errorf("count the actions already sent today: %w", err)
		}
	}
	a.pool = resident.NewPool(a.work, []string{"SELF_HOME=" + a.home})
	if err := a.load(); err != nil {
		return nil, fmt.Errorf("read the body: %w", err)
	}
	return a, nil
}

func main() {
	args := os.Args[1:]
	var err error
	switch {
	case len(args) >= 2 && args[0] == "run":
		var a *agent
		if a, err = open(args[1]); err == nil {
			err = a.run()
		}
	case len(args) >= 2 && args[0] == "mind":
		var a *agent
		if a, err = open(args[1]); err == nil {
			why := strings.Join(args[2:], " ")
			if why == "" {
				why = "you were asked to look at this agent"
			}
			if !a.wake(why, []byte("{}")) {
				err = fmt.Errorf("nothing was installed; see embody.refused in the log and runs/")
			}
		}
	case len(args) == 3 && args[0] == "revert":
		var a *agent
		if a, err = open(args[1]); err == nil {
			err = a.revert(args[2])
		}
	case len(args) >= 1 && args[0] == "apply":
		err = ctlCall(ctlRequest{Op: "apply"})
	case len(args) >= 1 && args[0] == "sleep":
		err = ctlCall(ctlRequest{Op: "sleep", Note: strings.Join(args[1:], " ")})
	case len(args) >= 1 && args[0] == "pack":
		if len(args) < 3 || strings.HasPrefix(args[1], "-") {
			err = fmt.Errorf("usage: embody pack <name> <main source> [--build LINE] [--file HEADER]… [--resident jsonl|shm] [--when GUARDS] [--expect GUARDS] [--within N] [--fallback NAME] [--deopt N] [--sense GUARDS]\nprints a script that carries the source and every local \"quoted\" include, and builds it on first start; pipe it into: self make command <name> <summary> --resident jsonl|shm")
		} else {
			err = pack(args[1:])
		}
	case len(args) == 1 && args[0] == "header":
		fmt.Print(resident.Header)
	default:
		fmt.Print(contract)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "embody:", err)
		os.Exit(1)
	}
}

func self(home string, stdin []byte, args ...string) ([]byte, error) {
	c := exec.Command("self", args...)
	c.Env = append(os.Environ(), "SELF_HOME="+home)
	c.Stdin = bytes.NewReader(stdin)
	var errb bytes.Buffer
	c.Stderr = &errb
	out, err := c.Output()
	if err != nil {
		return out, fmt.Errorf("self %s: %s", args[0], strings.TrimSpace(errb.String()))
	}
	return out, nil
}

func event(name string, payload any) []byte {
	line, _ := json.Marshal(map[string]any{"name": name, "payload": payload})
	return append(line, '\n')
}

func (a *agent) note(name string, payload any) {
	a.pending = append(a.pending, event(name, payload)...)
}

func (a *agent) flush() {
	if len(a.pending) == 0 {
		return
	}
	if _, err := self(a.home, a.pending, "hear"); err != nil {
		fmt.Fprintln(os.Stderr, "embody:", err)
	}
	a.pending = nil
}

func (a *agent) record(name string, payload any) {
	a.note(name, payload)
	a.flush()
}

func exists(path string) bool {
	_, err := os.Stat(path)
	return err == nil
}

func pack(args []string) error {
	name, main := args[0], args[1]
	build := resident.DefaultBuild(main)
	var extra, head []string
	resProto := ""
	for rest := args[2:]; len(rest) > 1; rest = rest[2:] {
		switch rest[0] {
		case "--build":
			build = rest[1]
		case "--file":
			extra = append(extra, rest[1])
		case "--resident":
			resProto = rest[1]
		case "--when", "--expect", "--within", "--fallback", "--deopt", "--sense", "--on":
			head = append(head, "# "+rest[0][2:]+": "+rest[1])
		default:
			return fmt.Errorf("pack: unknown option %s", rest[0])
		}
	}
	files, err := resident.Gather(main, extra...)
	if err != nil {
		return fmt.Errorf("gather the source of %s: %w", name, err)
	}
	if resProto == "" {
		resProto = "jsonl"
		for _, f := range files {
			if filepath.Base(f.Rel) == "embody_resident.h" {
				resProto = "shm"
				break
			}
		}
	}
	head = append(head, "# resident: "+resProto)
	script, err := resident.SourceScript(name, files, build)
	if err != nil {
		return fmt.Errorf("pack %s: %w", name, err)
	}
	first, rest, _ := strings.Cut(script, "\n")
	fmt.Print(first + "\n" + strings.Join(head, "\n") + "\n" + rest)
	return nil
}
