package hydra

import (
	"math"
	"math/rand/v2"

	"github.com/wouterbeets/embody/bench/hydra/arms"
)

const ticks = 3200

type organ struct {
	gain, velocity arms.Bank
	links          [3]int
	stress         float64
}

type world struct {
	rng        *rand.Rand
	organs     []organ
	boundaries [3]int
	sense      []arms.Sense
	target     []float64
	mode       []int
	bias       [][3]float64
	noise      *rand.Rand
}

func (w *world) hide(seed uint64) {
	w.noise = rand.New(rand.NewPCG(seed, 919))
	w.mode = make([]int, len(w.organs))
	w.bias = make([][3]float64, len(w.organs))
	for i := range w.bias {
		for j := range w.bias[i] {
			w.bias[i][j] = 2.4*w.noise.Float64() - 1.2
		}
	}
}

func (w *world) wire(i int) {
	o := &w.organs[i]
	for j := range o.links {
		for {
			p := w.rng.IntN(len(w.organs))
			if p != i && (j == 0 || p != o.links[0]) && (j < 2 || p != o.links[1]) && p != o.links[j] {
				o.links[j] = p
				break
			}
		}
	}
}

func newWorld(n int, seed uint64) *world {
	if n < 5 {
		panic("at least five organs required")
	}
	r := rand.New(rand.NewPCG(seed, 73))
	w := &world{rng: r, organs: make([]organ, n), sense: make([]arms.Sense, n), target: make([]float64, n)}
	for j := range w.boundaries {
		w.boundaries[j] = (j+1)*800 + r.IntN(161) - 80
	}
	for i := range w.organs {
		w.organs[i].links = [3]int{-1, -1, -1}
		w.wire(i)
		for k := range arms.Modes {
			w.organs[i].gain[k] = (.4 + .6*r.Float64()) * float64(2*r.IntN(2)-1)
			w.organs[i].velocity[k] = (.003 + .003*r.Float64()) * float64(2*r.IntN(2)-1)
		}
	}
	return w
}

func (w *world) calibrate(dst []arms.Bank) {
	for i := range dst {
		dst[i] = w.organs[i].gain
	}
}

func (w *world) evolve(i, t int) {
	o := &w.organs[i]
	if t < w.boundaries[0] {
		return
	}
	if t == w.boundaries[1] {
		w.wire(i)
		for k := range o.gain {
			o.gain[k] = -o.gain[k]
			o.velocity[k] *= float64(2*w.rng.IntN(2) - 1)
		}
		return
	}
	for k, v := range o.velocity {
		v = min(.006, max(-.006, v+.0006*(w.rng.Float64()-.5)))
		if math.Abs(o.gain[k]+v) > 1 {
			v = -v
		}
		o.gain[k] += v
		o.velocity[k] = v
	}
}

func (w *world) observe(t int) {
	drift := min(1., max(0., float64(t-w.boundaries[0])/float64(w.boundaries[1]-w.boundaries[0])))
	coupling := .2 + .45*drift
	if t >= w.boundaries[2] {
		coupling = 1.2
	}
	for i := range w.organs {
		w.evolve(i, t)
		o := &w.organs[i]
		a, b, c := w.organs[o.links[0]].stress, w.organs[o.links[1]].stress, w.organs[o.links[2]].stress
		load := .9 + .2*w.rng.Float64() + coupling*(a*b+c*c)/2
		k := w.rng.IntN(arms.Modes)
		w.sense[i] = arms.Sense{Mode: k, Load: load}
		if w.noise != nil {
			w.mode[i], w.sense[i].Mode = k, -1
			for j, v := range w.bias[i] {
				w.sense[i].Cue[j] = v + float64(2*((k>>j)&1)-1) + .55*w.noise.NormFloat64()
			}
		}
		w.target[i] = load*o.gain[k] + .18*coupling*(a*b-c*c)
	}
}

const interference = .22

func (w *world) step(a []arms.Action, out []arms.Outcome) float64 {
	total := 0.
	for i, x := range a {
		if !(math.Abs(x.Output) <= 2.4) {
			panic("invalid actuator")
		}
		y := x.Output
		if w.noise != nil {
			y += interference * a[i^1].Output
		}
		d := (y - w.target[i]) / .17
		reward := 1 / (1 + d*d)
		out[i] = arms.Outcome{Reward: reward, Kept: reward >= .5}
		o := &w.organs[i]
		o.stress = .7*o.stress + .3*(1-reward)
		total += reward
	}
	if w.noise != nil {
		for i := 0; i < len(a); i += 4 {
			r := (out[i].Reward + out[i+1].Reward + out[i+2].Reward + out[i+3].Reward) / 4
			for j := range 4 {
				out[i+j] = arms.Outcome{Reward: r, Kept: r >= .5}
			}
		}
	}
	return total / float64(len(a))
}
