package arms

import "testing"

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
