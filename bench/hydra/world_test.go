package hydra

import (
	"math"
	"slices"
	"testing"

	"github.com/wouterbeets/embody/bench/hydra/arms"
)

func TestHiddenTrack(t *testing.T) {
	plain, hidden := newWorld(16, 31), newWorld(16, 31)
	hidden.hide(31)
	for tick := range ticks {
		plain.observe(tick)
		hidden.observe(tick)
		for i, s := range hidden.sense {
			if s.Mode != -1 || s.Cue == [3]float64{} || hidden.mode[i] != plain.sense[i].Mode || hidden.target[i] != plain.target[i] {
				t.Fatalf("unpaired or exposed cue: tick %d organ %d", tick, i)
			}
		}
	}
	clear(hidden.target)
	a, out := make([]arms.Action, 16), make([]arms.Outcome, 16)
	a[1].Output = 1
	score := hidden.step(a, out)
	if hidden.organs[0].stress == 0 || hidden.organs[2].stress != 0 {
		t.Fatal("incorrect cross-actuation")
	}
	for i, o := range out {
		if i < 4 && (o != out[0] || o.Reward >= 1) || i >= 4 && o.Reward != 1 {
			t.Fatal("regional credit leaked", i, o)
		}
	}
	if math.Abs(score-(out[0].Reward+3)/4) > 1e-12 {
		t.Fatal("reward not conserved")
	}
}

func TestAdaptiveReplay(t *testing.T) {
	for name := range arms.Contestants {
		a, b := newWorld(16, 47), newWorld(16, 47)
		a.hide(47)
		b.hide(47)
		x, y := simulate(a, player(a, name, 9173)), simulate(b, player(b, name, 9173))
		x.Cost, y.Cost = 0, 0
		if x != y || !(x.Score > 0 && x.Score <= 1) {
			t.Fatal(name, x, y)
		}
	}
}

func BenchmarkAdaptive(b *testing.B) {
	for name := range arms.Contestants {
		b.Run(name, func(b *testing.B) {
			for b.Loop() {
				w := newWorld(128, 31)
				simulate(w, player(w, name, 9173))
			}
		})
	}
}

func TestReplayAndPairedDisturbances(t *testing.T) {
	a, b := newWorld(16, 31), newWorld(16, 31)
	if a.boundaries != b.boundaries || a.boundaries == newWorld(16, 47).boundaries {
		t.Fatal("bad schedule replay")
	}
	for tick := range ticks {
		a.observe(tick)
		b.observe(tick)
		if !slices.Equal(a.sense, b.sense) || !slices.Equal(a.target, b.target) {
			t.Fatalf("diverged at %d", tick)
		}
	}
	a, b = newWorld(16, 31), newWorld(16, 31)
	b.organs[a.organs[0].links[2]].stress = 1
	a.observe(0)
	b.observe(0)
	if a.sense[0].Load == b.sense[0].Load || a.target[0] == b.target[0] {
		t.Fatal("no cross-organ effect")
	}
	for tick := 1; tick < ticks; tick++ {
		before := a.organs[0]
		a.observe(tick)
		b.observe(tick)
		if tick == a.boundaries[1] && (a.organs[0].gain[0] != -before.gain[0] || a.organs[0].links == before.links) {
			t.Fatal("missing shock")
		}
		for i, o := range a.organs {
			if o.gain != b.organs[i].gain || a.sense[i].Mode != b.sense[i].Mode {
				t.Fatal("action-dependent random stream")
			}
		}
	}
}

type scribbler struct{ arms.Arm }

func (p scribbler) Propose(s []arms.Sense, a []arms.Action) {
	p.Arm.Propose(s, a)
	clear(s)
}

func (p scribbler) Settle(o []arms.Outcome) {
	p.Arm.Settle(o)
	clear(o)
}

func TestLearnerIsolation(t *testing.T) {
	a, b := newWorld(16, 47), newWorld(16, 47)
	p, q := player(a, "cut", 1), player(b, "cut", 1)
	x, y := simulate(a, p), simulate(b, scribbler{q})
	if x.Score != y.Score || x.Phase != y.Phase || x.Recovery != y.Recovery || !slices.Equal(a.sense, b.sense) || !slices.Equal(a.organs, b.organs) {
		t.Fatal("aliased feedback or nondeterminism")
	}
	for _, name := range []string{"oracle", "periodic", "monolithic"} {
		if _, ok := arms.Contestants[name]; ok {
			t.Fatalf("control %s eligible", name)
		}
	}
	a, b = newWorld(16, 31), newWorld(16, 31)
	b.boundaries = [3]int{1, 2, 3}
	b.organs[0].velocity[0] *= -1
	b.wire(0)
	a.observe(0)
	left, right := make([]arms.Action, 16), make([]arms.Action, 16)
	for name := range arms.Contestants {
		player(a, name, 1).Propose(a.sense, left)
		player(b, name, 1).Propose(a.sense, right)
		if !slices.Equal(left, right) {
			t.Fatal("private future affected proposal", name)
		}
	}
}

func TestHeldOutWall(t *testing.T) {
	for _, seed := range []uint64{101, 102, 103, 104, 105} {
		for _, name := range []string{"cut", "monolithic", "oracle", "periodic"} {
			w := newWorld(128, seed)
			r := simulate(w, player(w, name, 9173))
			t.Log(seed, name, r.Score, r.Phase)
			if name == "oracle" && !(r.Score >= .85) {
				t.Fatal("unsolvable", seed)
			}
			if (name == "cut" || name == "monolithic") && !(r.Score < .45) {
				t.Fatal("wall breached", name, seed)
			}
			if name == "cut" && r.Phase[0] < .95 {
				t.Fatal("broken initial calibration")
			}
			if name == "periodic" && r.Phase[3] >= .45 {
				t.Fatal("periodic survived deprivation")
			}
		}
	}
}
