package arms

import "math"

const Modes = 8

type Bank [Modes]float64

type Sense struct {
	Mode int
	Load float64
	Cue  [3]float64
}

type Action struct {
	Reflex int
	Output float64
}

type Outcome struct {
	Reward float64
	Kept   bool
}

type Arm interface {
	Propose([]Sense, []Action)
	Settle([]Outcome)
}

type Factory func(initial []Bank, noise uint64) Arm

var Contestants = map[string]Factory{"cut": Cut, "es_spsa": SPSA, "xcs_ga": XCS, "bandit_thompson": Thompson, "swarm": Swarm}

type decoder struct {
	Arm
	centers [][3]float64
	seen    int
	learn   bool
}

func Hidden(p Arm, n int, learn bool) Arm {
	return &decoder{Arm: p, centers: make([][3]float64, n), learn: learn}
}

func (d *decoder) Propose(s []Sense, a []Action) {
	d.seen++
	for i, x := range s {
		k := 0
		for j, v := range x.Cue {
			if v > d.centers[i][j] {
				k |= 1 << j
			}
			if d.learn {
				d.centers[i][j] += (v - d.centers[i][j]) / float64(d.seen)
			}
		}
		s[i].Mode = k
	}
	d.Arm.Propose(s, a)
}

type ledger struct {
	kept, missed, strikes, until int
	bits                         float64
	probing                      bool
}

func (l *ledger) precision() float64 {
	return float64(l.kept+9) / float64(l.kept+l.missed+10)
}

func (l *ledger) settle(t int, kept bool) {
	if kept {
		l.kept++
		l.bits = 0
		l.strikes = max(0, l.strikes-1)
		l.probing = false
		return
	}
	l.bits -= math.Log2(1 - l.precision())
	l.missed++
	if l.bits >= 10 || l.probing {
		l.until = t + 1 + (10 << l.strikes)
		l.strikes++
		l.bits = 0
		l.probing = true
	}
}

type frozen struct {
	gains    []Bank
	books    [][Modes + 1]ledger
	selected []int
	tick     int
}

func Cut(initial []Bank, _ uint64) Arm {
	return &frozen{gains: initial, books: make([][Modes + 1]ledger, len(initial)), selected: make([]int, len(initial))}
}

func (f *frozen) Propose(s []Sense, a []Action) {
	for i, x := range s {
		k := x.Mode
		l := &f.books[i][k]
		gain := f.gains[i][k]
		if l.strikes >= 5 || f.tick < l.until || l.precision()*math.Exp2(-l.bits/10) < .1*f.books[i][Modes].precision() {
			k, gain = Modes, 0
		}
		f.selected[i] = k
		a[i] = Action{k, gain * x.Load}
	}
}

func (f *frozen) Settle(out []Outcome) {
	for i, o := range out {
		k := f.selected[i]
		if k == Modes {
			if o.Kept {
				f.books[i][k].kept++
			} else {
				f.books[i][k].missed++
			}
			continue
		}
		f.books[i][k].settle(f.tick, o.Kept)
	}
	f.tick++
}

type shared Bank

func Monolithic(initial []Bank, _ uint64) Arm {
	var best shared
	for k := range best {
		peak := -1.0
		for j := -40; j <= 40; j++ {
			g, total := float64(j)/40, 0.0
			for _, b := range initial {
				d := (g - b[k]) / .17
				total += 1 / (1 + d*d)
			}
			if total > peak {
				peak, best[k] = total, g
			}
		}
	}
	return best
}

func (b shared) Propose(s []Sense, a []Action) {
	for i, x := range s {
		a[i] = Action{x.Mode, b[x.Mode] * x.Load}
	}
}

func (shared) Settle([]Outcome) {}
