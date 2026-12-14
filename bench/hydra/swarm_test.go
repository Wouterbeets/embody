package hydra

import "testing"

func TestSwarmTracking(t *testing.T) {
	for _, hidden := range []bool{false, true} {
		for _, n := range []int{16, 128} {
			for _, seed := range []uint64{31, 47, 59} {
				w := newWorld(n, seed)
				if hidden {
					w.hide(seed)
				}
				r := simulate(w, player(w, "swarm", 9173))
				t.Logf("%v %d %d %.4f %.3f %.2f", hidden, n, seed, r.Score, r.Phase, r.Cost)
				if r.Score < .55 || r.Phase[3] < .35 || (!hidden && r.Score < .80) {
					t.Fatal(r)
				}
			}
		}
	}
}
