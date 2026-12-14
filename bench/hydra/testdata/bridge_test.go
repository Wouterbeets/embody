package main

import (
	"encoding/json"
	"fmt"
	"math"
	"os"
	"testing"

	"github.com/wouterbeets/embody/bench/hydra"
	"github.com/wouterbeets/embody/bench/hydra/arms"
)

func TestHydraLedger(t *testing.T) {
	t.Run("swarm", testSwarmLedger)
	const n = 128
	a := betAgent(t)
	p := arms.SPSA(make([]arms.Bank, n), 9173)
	s, acts, out := make([]arms.Sense, n), make([]arms.Action, n), make([]arms.Outcome, n)
	names, keys := make([]string, n), make([]string, n)
	xs := make([]*expectation, n)
	for i := range n {
		keys[i] = fmt.Sprintf("reward%d", i)
		xs[i] = expects(t, fmt.Sprintf(`{"guards":["%s>=0.5"],"at":1}`, keys[i]))[0]
	}
	for tick := range 6 * arms.Modes {
		for i := range n {
			s[i] = arms.Sense{Mode: (tick + i) % arms.Modes, Load: 1}
		}
		p.Propose(s, acts)
		state := map[string]any{}
		for i, x := range acts {
			names[i] = fmt.Sprintf("r%d_%d", i, x.Reflex)
			act, err := json.Marshal(x)
			if err != nil {
				t.Fatal(err)
			}
			a.owe(names[i], xs[i], map[string]any{}, []byte(`{}`), []json.RawMessage{act})
			target := .4 * float64(2*((i+x.Reflex)%2)-1)
			d := (x.Output - target) / .17
			state[keys[i]] = 1 / (1 + d*d)
		}
		line, err := json.Marshal(state)
		if err != nil {
			t.Fatal(err)
		}
		a.step++
		a.check(state, line)
		for i, name := range names {
			r := a.reflex(name)
			if r.withdrawn || r.lastBet == nil || r.lastBet.Step != a.step || r.lastBet.Kept != (tick >= 2*arms.Modes) {
				t.Fatalf("%s step %d: %+v", name, a.step, r.lastBet)
			}
			out[i] = arms.Outcome{Reward: state[keys[i]].(float64), Kept: r.lastBet.Kept}
			if tick >= 5*arms.Modes && (r.score.Kept != 4 || r.score.Missed != 2 || r.score.Unbet != 0 || r.score.Void != 0 || r.forecasts != 0) {
				t.Fatalf("%s: %+v", name, r.score)
			}
		}
		p.Settle(out)
	}
}

func testSwarmLedger(t *testing.T) {
	const n = 4
	agent := betAgent(t)
	initial := make([]arms.Bank, n)
	for i := range initial {
		for k := range initial[i] {
			initial[i][k] = float64((k+3*i)%arms.Modes-4) / 5
		}
	}
	p := arms.Hidden(arms.Swarm(initial, 9173), n, true)
	s, a, out := make([]arms.Sense, n), make([]arms.Action, n), make([]arms.Outcome, n)
	bet := expects(t, `{"guards":["reward>=0.5"],"at":1}`)[0]
	kept, frozen := 0, 0
	for tick := range 400 {
		var target [n]float64
		for i := range s {
			k := (tick*(2*i+1) + i) % arms.Modes
			s[i] = arms.Sense{Mode: -1, Load: 1}
			for j := range s[i].Cue {
				s[i].Cue[j] = float64(2*((k>>j)&1) - 1)
			}
			target[i] = initial[i][k]
			if tick >= 160 {
				target[i] += .25 * math.Sin(float64(tick-160)/55)
			}
		}
		p.Propose(s, a)
		reward := 0.
		for i, x := range a {
			act, err := json.Marshal(x)
			if err != nil {
				t.Fatal(err)
			}
			agent.owe(fmt.Sprintf("slot%d", i), bet, map[string]any{}, []byte(`{}`), []json.RawMessage{act})
			d := (x.Output - target[i]) / .17
			reward += 1 / (1 + d*d) / n
		}
		state := map[string]any{"reward": reward}
		line, err := json.Marshal(state)
		if err != nil {
			t.Fatal(err)
		}
		agent.step++
		agent.check(state, line)
		for i := range out {
			r := agent.reflex(fmt.Sprintf("slot%d", i))
			if r.lastBet == nil || r.lastBet.Step != agent.step || r.lastBet.Kept != (reward >= .5) || r.forecasts != 0 || r.score.Void != 0 || r.score.Unbet != 0 {
				t.Fatalf("slot %d tick %d: %+v", i, tick, r.score)
			}
			out[i] = arms.Outcome{Reward: reward, Kept: r.lastBet.Kept}
		}
		p.Settle(out)
		if tick >= 160 && out[0].Kept {
			kept++
		}
		if tick >= 160 && math.Abs(.25*math.Sin(float64(tick-160)/55)) <= .17 {
			frozen++
		}
	}
	if kept < frozen+20 {
		t.Fatalf("regional bets kept after drift: swarm %d, frozen %d", kept, frozen)
	}
}

type fieldSlot struct {
	gains  arms.Bank
	names  [arms.Modes]string
	chosen string
	credit *fieldCredit
}

type fieldArm struct {
	regions []*tissue
	slots   []fieldSlot
	books   map[string]*score
}

func makeField(initial []arms.Bank, seed uint64) arms.Arm {
	cfg := defaultFieldConfig()
	cfg.Enabled, cfg.Seed, cfg.EvoSteps = true, int64(seed), 1
	cfg.MaxWant, cfg.MaxOut, cfg.Fuzz, cfg.LearnRate = 0, 1, .018, .18
	cfg.Outputs = map[string]float64{"drive": 2}
	f := &fieldArm{slots: make([]fieldSlot, len(initial)), books: map[string]*score{}}
	for base := 0; base < len(initial); base += 4 {
		g := map[string]*edge{}
		for j := range 4 {
			i := base + j
			f.slots[i].gains = initial[i]
			for k := range arms.Modes {
				name := fmt.Sprintf("r%d_%d", i, k)
				f.slots[i].names[k] = name
				g[name] = &edge{name: name, reflex: true, owns: fmt.Sprintf("slot%d", i), pos: []float64{float64(j)}}
				f.books[name] = &score{}
			}
		}
		f.regions = append(f.regions, newTissue(cfg, g))
	}
	return f
}

func (f *fieldArm) Propose(s []arms.Sense, a []arms.Action) {
	for _, t := range f.regions {
		t.beginTick(func(n string) float64 { return f.books[n].precision() }, func(string) bool { return false })
	}
	for i, x := range s {
		t, slot := f.regions[i/4], &f.slots[i]
		slot.chosen = slot.names[x.Mode]
		t.modulateWant(slot.chosen, 1)
		c := t.cells[slot.chosen]
		c.lastSens = math.Tanh(x.Load)
		sp := t.outSpecs[0]
		drive := c.perturbAt(c.outMems, c.outMem, 0, sp.key, 1, t.cfg.MaxOut, t.noiseHash(c, sp.hash))
		gain := slot.gains[x.Mode] + 2*(drive-1)
		a[i] = arms.Action{Reflex: x.Mode, Output: clampVal(gain*x.Load, -2.4, 2.4)}
		slot.credit = t.capture(slot.chosen)
	}
}

func (f *fieldArm) Settle(out []arms.Outcome) {
	for i, o := range out {
		s := &f.slots[i]
		b := f.books[s.chosen]
		f.regions[i/4].reinforce(s.chosen, s.credit, o.Kept, -math.Log2(1-b.precision()))
		if o.Kept {
			b.Kept++
		} else {
			b.Missed++
		}
	}
	for _, t := range f.regions {
		t.endTick()
	}
}

func TestHydraField(t *testing.T) {
	f := makeField(make([]arms.Bank, 4), 9173).(*fieldArm)
	s, a, out := make([]arms.Sense, 4), make([]arms.Action, 4), make([]arms.Outcome, 4)
	for i := range s {
		s[i].Load = 1
	}
	for range 16 {
		f.Propose(s, a)
		f.Settle(out)
	}
	region := f.regions[0]
	if region.stats.MeanCoupling <= 0 || region.stats.EvoTrials == 0 || region.cells["r0_0"].outMem["drive"].weights[region.featDim()-1] == 0 || f.books["r0_0"].Missed != 16 || f.books["r0_1"].Missed != 0 {
		t.Fatal("missing field, evolution or chosen membrane credit")
	}
}

func TestHydraTournament(t *testing.T) {
	dst, err := os.Create(os.Getenv("HYDRA_RESULTS"))
	if err != nil {
		t.Fatal(err)
	}
	defer dst.Close()
	if err := hydra.Run(dst, os.Getenv("HYDRA_DEV") == "1", makeField); err != nil {
		t.Fatal(err)
	}
}
