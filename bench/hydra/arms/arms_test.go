package arms

import (
	"math/rand/v2"
	"testing"
)

func TestSwarmDiscoversDirectedMixing(t *testing.T) {
	peers := []int{4, 5, 0, 1, 2, 3}
	rng := rand.New(rand.NewPCG(31, 12))
	initial := make([]Bank, len(peers))
	for i := range initial {
		for k := range initial[i] {
			initial[i][k] = rng.Float64()*2 - 1
		}
	}
	p := Swarm(initial, 9173)
	s, a, out := make([]Sense, len(peers)), make([]Action, len(peers)), make([]Outcome, len(peers))
	for tick := range 200 {
		for i := range s {
			s[i] = Sense{Mode: rng.IntN(Modes), Load: 1}
		}
		p.Propose(s, a)
		var reward [2]float64
		for i, j := range peers {
			err := a[i].Output - .32*a[j].Output - initial[i][s[i].Mode]
			reward[i%2] += payoff(err) / 3
		}
		for i := range out {
			r := reward[i%2]
			out[i] = Outcome{r, r >= .5}
			if tick >= 150 && r < .99 {
				t.Fatalf("tick %d region %d reward %f", tick, i%2, r)
			}
		}
		p.Settle(out)
	}
}

func TestWithdrawalAndRequalification(t *testing.T) {
	p := Cut([]Bank{{.8}}, 0)
	s, a := []Sense{{Load: 1}}, make([]Action, 1)
	for tick := range 17 {
		p.Propose(s, a)
		fallback := tick >= 5 && tick < 15
		if (a[0].Reflex == Modes) != fallback {
			t.Fatalf("tick %d: %+v", tick, a)
		}
		p.Settle([]Outcome{{Kept: tick >= 15}})
	}
}
