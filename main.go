// Command embody runs a body: a loop that shows each state of a world to the
// reflexes that want it, sends the chosen one's acts, holds it to its bets,
// and wakes a mind to change the reflexes when the body is stuck.
package main

import (
	"bytes"
	"cmp"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"sync"
	"time"

	"github.com/wouterbeets/embody/resident"
)

// limits is limits.json: what the body may send, and when the mind is woken.
type limits struct {
	PerStep      int         `json:"per_step"`
	PerDay       int         `json:"per_day"`
	Free         []string    `json:"free"`
	Stall        int         `json:"stall"`
	Surprise     float64     `json:"surprise"`
	MindPerDay   int         `json:"mind_per_day"`
	MindTimeout  string      `json:"mind_timeout"`
	GateTimeout  string      `json:"gate_timeout"`
	Retries      int         `json:"retries"`
	WakeEvery    span        `json:"wake_every"`
	WakeDaily    string      `json:"wake_daily"`
	WaitOnEmpty  bool        `json:"wait_on_empty"`
	WarmMind     bool        `json:"warm_mind"`
	TrySkip      []string    `json:"try_skip"`
	HoldMargin   float64     `json:"hold_margin"`
	RequireBets  bool        `json:"require_bets"`
	MindSignal   float64     `json:"mind_signal"`
	RearmAfter   span        `json:"rearm_after"`
	Strikes      int         `json:"strikes"`
	DT           float64     `json:"dt"`
	BetPolicy    string      `json:"bet_policy"`
	ForecastWait int         `json:"forecast_wait"`
	Field        fieldConfig `json:"field"`
	Protected    []string    `json:"protected"`
}

const (
	betsEnforce     = "enforce"
	betsObserveOnly = "observe-only"
)

func betPolicy(s string) (string, error) {
	switch s {
	case "", betsEnforce:
		return betsEnforce, nil
	case betsObserveOnly:
		return s, nil
	}
	return "", fmt.Errorf("bet_policy %q is neither %s nor %s", s, betsEnforce, betsObserveOnly)
}

// readLimits is limits.json over the defaults. A key it does not know is an error.
func readLimits(dir string) (limits, error) {
	l := limits{ForecastWait: 10000, Field: defaultFieldConfig(), Stall: 3, Surprise: 10, HoldMargin: 0.1, Strikes: 5, Retries: 1, WaitOnEmpty: true}
	if raw, err := os.ReadFile(filepath.Join(dir, "limits.json")); err == nil {
		dec := json.NewDecoder(bytes.NewReader(raw))
		dec.DisallowUnknownFields()
		if err := dec.Decode(&l); err != nil {
			return l, fmt.Errorf("limits.json: %w", err)
		}
	}
	if err := l.Field.validate(); err != nil {
		return l, fmt.Errorf("limits.json: %w", err)
	}
	if l.ForecastWait < 0 {
		return l, errors.New("forecast_wait must be nonnegative")
	}
	l.WarmMind = l.WarmMind || headerSays(filepath.Join(dir, "mind"), "# mode: stream")
	var err error
	if l.BetPolicy, err = betPolicy(l.BetPolicy); err != nil {
		return l, fmt.Errorf("limits.json: %w", err)
	}
	return l, nil
}

// agent is one body: its folder, its reflexes, and what the loop remembers
// between states. Only the loop's goroutine touches it; others ask through do.
type agent struct {
	dir, home, body, playground, runs, sock string
	seeded                                  map[string]bool
	limits                                  limits
	free                                    []guard
	graph                                   map[string]*edge
	gcache                                  *graphCache
	slots                                   []string
	offPath                                 string
	offCached                               bool
	offCheckedAt                            time.Time
	dailyParsed                             string
	dailyMin                                int // minutes since midnight for wake_daily, or -1
	dailyDone                               string
	pool                                    *resident.Pool
	doc                                     resident.State
	shmReqs                                 []resident.SHMBatchReq
	shmResps                                []resident.SHMBatchResp
	admittedBuf                             []string
	propsBuf                                []proposal
	propPtrsBuf                             []*proposal
	wantingBuf                              []*proposal
	worldsBuf                               []slotPlan
	betSlicePool                            [][]bet
	decide                                  *decider
	doubt                                   doubt
	tissue                                  *tissue

	reflexes     map[string]*reflexState
	slotStates   map[string]*slotState
	control      map[slotSubject]string // the reflex last chosen for a slot on a subject
	misses       surprise               // bits of surprise since a bet was last kept
	openAttempts int                    // named subset of owed; skip ownership scans in ordinary loops
	owed         map[owedKey]*bet
	due          map[int][]bet // forecasts, by the step that settles them

	parked                   map[string][]bet
	expire                   map[int][]string
	step, stepSent           int
	sent                     []time.Time // the counted acts of the last day
	reflexUs, mindSignal, dt float64
	stalled, patience        int
	worldAsked               string // the reason the world last gave for waking the mind
	sensed                   map[string]bool
	lastState, lastPostState []byte
	lastDispatchedStep       int
	lastDispatchedPick       string
	lastDispatchedActs       []json.RawMessage
	lastDispatchedRaw        []byte
	pending                  []byte
	fieldSources             map[string]string
	history                  []tickFrame
	histHead, histLen        int
	tickSlots                map[string]string
	startedAt                time.Time
	probe                    *liveProbe
	skills                   map[skillKey][]*skillScore
	pendingAttempts          int
	experiment               *experiment

	mind       *session
	later      []notice
	stopping   bool
	installs   int
	installMu  sync.Mutex
	lastWake   int
	lastWakeAt time.Time
	inbox      chan func()
	done       chan struct{}
	ctl        io.Closer // the control socket
}

func playgroundDir(dir string) string {
	p := filepath.Join(dir, "playground")
	if !exists(p) && exists(filepath.Join(dir, "work")) {
		return filepath.Join(dir, "work")
	}
	return p
}

func sockPath(runs string) string {
	sock := filepath.Join(runs, "embody.sock")
	if h := sha256.Sum256([]byte(runs)); len(sock) >= 95 {
		return filepath.Join(os.TempDir(), fmt.Sprintf("embody-%x.sock", h[:6]))
	}
	return sock
}

func open(dir string) (*agent, error) {
	dir, err := filepath.Abs(dir)
	if err != nil {
		return nil, fmt.Errorf("resolve the agent folder: %w", err)
	}
	a := &agent{
		dir: dir, home: filepath.Join(dir, "home"), body: filepath.Join(dir, "body"), playground: playgroundDir(dir), runs: filepath.Join(dir, "runs"),
		offPath: filepath.Join(dir, "off"), dailyMin: -1,
		reflexes: map[string]*reflexState{}, slotStates: map[string]*slotState{}, control: map[slotSubject]string{},
		misses: newSurprise(), owed: map[owedKey]*bet{}, due: map[int][]bet{},
		fieldSources: map[string]string{}, tickSlots: map[string]string{}, startedAt: time.Now(),
		lastWakeAt: time.Now(), inbox: make(chan func()), done: make(chan struct{}), decide: openDecider(dir),
	}
	a.sock = sockPath(a.runs)
	if a.limits, err = readLimits(dir); err != nil {
		return nil, err
	}
	a.free = parseGuards(false, a.limits.Free...)
	for _, d := range []string{a.home, a.playground, a.runs} {
		if err := os.MkdirAll(d, 0o755); err != nil {
			return nil, fmt.Errorf("make %s: %w", d, err)
		}
	}
	a.seeded = dirNames(a.playground)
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
	a.pool = resident.NewPool(a.playground, []string{"SELF_HOME=" + a.home})
	if a.graph, err = loadGraph(a.home); err != nil {
		return nil, fmt.Errorf("read the body: %w", err)
	}
	a.slots = slotOrder(a.graph)
	a.readLedger()
	if err := a.readSkills(); err != nil {
		return nil, fmt.Errorf("load skill history: %w", err)
	}
	a.tissue = newTissue(a.limits.Field, a.graph)
	return a, nil
}

// on opens the agent in a folder and does something with it.
func on(dir string, f func(*agent) error) error {
	a, err := open(dir)
	if err != nil {
		return err
	}
	return f(a)
}

// verbs are embody's commands: how many arguments each needs, whether it
// takes more, and what it does with them.
var verbs = map[string]struct {
	needs int
	more  bool
	do    func(args []string) error
}{
	"run": {1, true, runVerb},
	"mind": {1, true, func(args []string) error {
		if strings.HasPrefix(args[0], "-") {
			fmt.Print(cliHelp)
			return nil
		}
		why := strings.Join(args[1:], " ")
		if nudged, err := nudgeRunning(args[0], why); err != nil || nudged {
			return err
		}
		return on(args[0], func(a *agent) error { return a.think(why) })
	}},
	"revert": {2, false, func(args []string) error {
		return onDir(args[0], func(a *agent) error { return a.revert(args[1]) })
	}},
	"apply":      {0, true, func([]string) error { return ctlCall(ctlRequest{Op: opApply}) }},
	"sleep":      {0, true, sleepVerb},
	"status":     {0, true, statusVerb},
	"state":      {0, true, stateVerb},
	"bets":       {0, true, betsVerb},
	"skills":     {0, true, skillsVerb},
	"experiment": {1, true, experimentVerb},
	"trace":      {0, true, traceVerb},
	"diff":       {0, false, func([]string) error { return ctlCall(ctlRequest{Op: opDiff}) }},
	"check":      {0, false, func([]string) error { return ctlCall(ctlRequest{Op: opCheck}) }},
	"replay":     {0, true, replayVerb},
	"reset":      {0, false, func([]string) error { return ctlCall(ctlRequest{Op: opReset}) }},
	"probe":      {0, true, probeVerb},

	"scaffold": {0, true, scaffold},
	"smoke":    {0, true, smoke},

	"pack":   {0, true, pack},
	"unpack": {0, true, unpackCmd},
	"help":   {0, true, helpCmd},
	"header": {0, false, func([]string) error {
		fmt.Print(resident.Header)
		return nil
	}},
}

func runVerb(args []string) error {
	var dir, policy string
	set, cutField := false, false
	for i := 0; i < len(args); i++ {
		switch arg := args[i]; {
		case arg == "--cut-field":
			cutField = true
		case arg == "--bet-policy" && i+1 < len(args):
			i++
			policy, set = args[i], true
		case strings.HasPrefix(arg, "--bet-policy="):
			policy, set = strings.TrimPrefix(arg, "--bet-policy="), true
		case strings.HasPrefix(arg, "--bet-policy"):
			return errors.New("--bet-policy needs observe-only or enforce")
		case dir == "":
			dir = arg
		default:
			return fmt.Errorf("run: unexpected argument %s", arg)
		}
	}
	if set && !validPolicy(policy) {
		return fmt.Errorf("--bet-policy %q is neither %s nor %s", policy, betsEnforce, betsObserveOnly)
	}
	return onDir(cmp.Or(dir, "-"), func(a *agent) error {
		if set {
			a.limits.BetPolicy = policy
		}
		return a.runConfigured(cutField)
	})
}

func validPolicy(policy string) bool { return policy == betsEnforce || policy == betsObserveOnly }

func (a *agent) runConfigured(cut bool) error {
	if cut {
		a.limits.Field.Cut = true
		a.tissue.cfg.Cut = true
	}
	return a.run()
}

func onDir(dir string, f func(*agent) error) error {
	if strings.HasPrefix(dir, "-") {
		fmt.Print(cliHelp)
		return nil
	}
	return on(dir, f)
}

func main() {
	if err := command(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, "embody:", err)
		os.Exit(1)
	}
}

// command runs the verb the arguments name. Anything else prints the CLI help.
func command(args []string) error {
	if len(args) > 0 {
		if v, ok := verbs[args[0]]; ok && len(args) > v.needs && (v.more || len(args) == v.needs+1) {
			return v.do(args[1:])
		}
	}
	fmt.Print(cliHelp)
	return nil
}

// think wakes the mind by hand and waits for it; it is an error when the mind
// installed nothing.
func (a *agent) think(why string) error {
	if err := a.startCtl(); err != nil {
		return err
	}
	installed := a.wake(notice{"_nudge", causeNudge, cmp.Or(why, "you were asked to look at this agent"), []byte("{}"), ""})
	a.stopCtl()
	if !installed {
		return errors.New("nothing was installed; see embody.refused in the log and runs/")
	}
	return nil
}

func self(home string, stdin []byte, args ...string) ([]byte, error) {
	c := exec.Command("self", args...)
	c.Env = append(os.Environ(), "SELF_HOME="+home)
	c.Stdin = bytes.NewReader(stdin)
	var errb bytes.Buffer
	c.Stderr = &errb
	out, err := c.Output()
	if err != nil {
		return out, fmt.Errorf("self %s: %s", strings.Join(args, " "), strings.TrimSpace(errb.String()))
	}
	return out, nil
}

func event(name string, payload any) []byte {
	line, _ := json.Marshal(map[string]any{"name": name, "payload": payload})
	return append(line, '\n')
}

// note keeps an event for the log until the loop next flushes.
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

// hear logs an event from outside the loop, which may not touch what the loop keeps pending.
func (a *agent) hear(line []byte) {
	_, _ = self(a.home, line, "hear") // the verdict it logs reaches the mind either way
}

func exists(path string) bool {
	_, err := os.Stat(path)
	return err == nil
}

const packUsage = "usage: embody pack <name> <main source> [--output PATH] [--build LINE] [--file HEADER]… [--resident jsonl|shm] [--when GUARDS] [--want W] [--expect GUARDS] [--within N] [--hold GUARDS] [--for N] [--owns SLOT] [--after SLOT] [--every N] [--fallback NAME] [--sense GUARDS] [--on EVENT]\nprints a script (or creates a new executable with --output) that carries the source and every local \"quoted\" include, and builds it on first start; pipe it into: self make command <name> <summary> --resident jsonl|shm"

// pack prints a script (or creates a new executable with --output) that carries a resident's source, with the header its flags ask for.
func pack(args []string) error {
	if len(args) < 2 || strings.HasPrefix(args[0], "-") {
		return errors.New(packUsage)
	}
	name, main := args[0], args[1]
	opts, err := packFlags(args[2:], resident.DefaultBuild(main))
	if err != nil {
		return err
	}
	files, err := resident.Gather(main, opts.extra...)
	if err != nil {
		return fmt.Errorf("gather the source of %s: %w", name, err)
	}
	script, err := resident.SourceScript(name, files, opts.build)
	if err != nil {
		return fmt.Errorf("pack %s: %w", name, err)
	}
	first, rest, _ := strings.Cut(script, "\n")
	script = first + "\n" + strings.Join(append(opts.head, "# resident: "+string(cmp.Or(opts.proto, protocolOf(files)))), "\n") + "\n" + rest
	if opts.output != "" {
		return writeNewFile(opts.output, script, 0755)
	}
	fmt.Print(script)
	return nil
}

type packOptions struct {
	build, output string
	proto         resident.Protocol
	extra, head   []string
}

func packFlags(args []string, build string) (packOptions, error) {
	opts := packOptions{build: build}
	if len(args)%2 != 0 {
		return packOptions{}, fmt.Errorf("pack: option %s needs a value", args[len(args)-1])
	}
	for rest := args; len(rest) > 1; rest = rest[2:] {
		switch field, flag := strings.CutPrefix(rest[0], "--"); {
		case rest[0] == "--output":
			if opts.output != "" || rest[1] == "" {
				return packOptions{}, errors.New("pack: specify one nonempty output path")
			}
			opts.output = rest[1]
		case rest[0] == "--build":
			opts.build = rest[1]
		case rest[0] == "--file":
			opts.extra = append(opts.extra, rest[1])
		case rest[0] == "--resident":
			opts.proto = resident.Protocol(rest[1])
		case flag && headerFields[field] != nil:
			opts.head = append(opts.head, "# "+field+": "+rest[1])
		default:
			return packOptions{}, fmt.Errorf("pack: unknown option %s", rest[0])
		}
	}
	return opts, nil
}

// protocolOf is how a packed resident talks when its flags do not say: over
// shared memory when its source includes embody's header for that, else in lines.
func protocolOf(files []resident.File) resident.Protocol {
	if slices.ContainsFunc(files, func(f resident.File) bool { return filepath.Base(f.Rel) == resident.HeaderName }) {
		return resident.SHM
	}
	return resident.JSONL
}
