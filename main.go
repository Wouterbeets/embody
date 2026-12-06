package main

import (
	"bytes"
	"crypto/sha256"
	_ "embed"
	"encoding/json"
	"fmt"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"embody/resident"
)

//go:embed README.md
var contract string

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

type limits struct {
	PerStep     int       `json:"per_step"`
	PerDay      int       `json:"per_day"`
	Free        []string  `json:"free"`
	Stall       int       `json:"stall"`
	Surprise    float64   `json:"surprise"`
	MindPerDay  int       `json:"mind_per_day"`
	MindTimeout string    `json:"mind_timeout"`
	GateTimeout string    `json:"gate_timeout"`
	Retries     *int      `json:"retries"`
	WakeEvery   wakeEvery `json:"wake_every"`
	WakeDaily   string    `json:"wake_daily"`
	WaitOnEmpty *bool     `json:"wait_on_empty"`
	WarmMind    bool      `json:"warm_mind"`
	TrySkip     []string  `json:"try_skip"`
	HoldMargin  float64   `json:"hold_margin"`
	RequireBets bool      `json:"require_bets"`
	MindSignal  float64   `json:"mind_signal"`
	RearmAfter  wakeEvery `json:"rearm_after"`
	Strikes     int       `json:"strikes"`
	DT          float64   `json:"dt"`
}

type agent struct {
	dir, home, work, runs, sock string
	limits                      limits
	graph                       map[string]*edge
	slots                       []string
	withdrawn                   map[string]bool
	withdrawnUntil              map[string]time.Time
	withdrawnStep               map[string]int
	strikes                     map[string]int
	held                        map[string]string
	scores                      map[string]*score
	scored                      map[string]bool
	misses                      map[string]float64
	pool                        *resident.Pool
	step, stepSent              int
	sent                        []time.Time
	owed                        map[string]*belief
	due                         map[int][]forecast
	forecasts                   map[string]int
	tell                        map[string]told
	doubt                       doubt
	pending                     []byte
	reflexUs                    float64
	mind                        *session
	later                       []wakeNotice
	stopping                    bool
	installs                    int
	installMu                   sync.Mutex
	lastWake                    int
	lastWakeAt                  time.Time
	asked                       map[string]string
	control                     map[string]string
	lastFrame                   map[string]map[string]any
	lastSlotStep                map[string]int
	lastSlotTime                map[string]time.Time
	fallbackOn                  map[string]bool
	mindSignal                  float64
	dt                          float64
	decide                      *decider
	lastState                   []byte
	inbox                       chan func()
	done                        chan struct{}
	ctl                         net.Listener
}

func open(dir string) (*agent, error) {
	dir, err := filepath.Abs(dir)
	if err != nil {
		return nil, fmt.Errorf("resolve the agent folder: %w", err)
	}
	a := &agent{
		dir: dir, home: filepath.Join(dir, "home"), work: filepath.Join(dir, "work"), runs: filepath.Join(dir, "runs"),
		withdrawn: map[string]bool{}, withdrawnUntil: map[string]time.Time{}, withdrawnStep: map[string]int{}, strikes: map[string]int{},
		held: map[string]string{}, owed: map[string]*belief{}, scored: map[string]bool{}, misses: map[string]float64{},
		asked: map[string]string{}, control: map[string]string{}, due: map[int][]forecast{}, forecasts: map[string]int{}, tell: map[string]told{},
		lastFrame: map[string]map[string]any{}, lastSlotStep: map[string]int{}, lastSlotTime: map[string]time.Time{}, fallbackOn: map[string]bool{},
		lastWakeAt: time.Now(), inbox: make(chan func()), done: make(chan struct{}),
		decide: openDecider(dir),
	}
	a.sock = filepath.Join(a.runs, "embody.sock")
	if h := sha256.Sum256([]byte(a.runs)); len(a.sock) >= 95 {
		a.sock = filepath.Join(os.TempDir(), fmt.Sprintf("embody-%x.sock", h[:6]))
	}
	a.limits = limits{Stall: 3, Surprise: 10, HoldMargin: 0.1, Strikes: 5}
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
	if err := ensureViews(a.home); err != nil {
		return nil, fmt.Errorf("install embody's views: %w", err)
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
	if a.graph, err = loadGraph(a.home); err != nil {
		return nil, fmt.Errorf("read the body: %w", err)
	}
	a.slots = slotOrder(a.graph)
	a.scores = readLedger(a.home, a.graph)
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
			if err = a.startCtl(); err == nil {
				installed := a.wake("_nudge", "nudge", why, []byte("{}"))
				a.stopCtl()
				if !installed {
					err = fmt.Errorf("nothing was installed; see embody.refused in the log and runs/")
				}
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
			err = fmt.Errorf("usage: embody pack <name> <main source> [--build LINE] [--file HEADER]… [--resident jsonl|shm] [--when GUARDS] [--want W] [--expect GUARDS] [--within N] [--hold GUARDS] [--for N] [--owns SLOT] [--after SLOT] [--every N] [--fallback NAME] [--sense GUARDS] [--on EVENT]\nprints a script that carries the source and every local \"quoted\" include, and builds it on first start; pipe it into: self make command <name> <summary> --resident jsonl|shm")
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
		case "--when", "--expect", "--within", "--hold", "--for", "--owns", "--after", "--every", "--want", "--fallback", "--sense", "--on":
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
