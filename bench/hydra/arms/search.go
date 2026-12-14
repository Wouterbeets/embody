package arms

import (
	"math"
	"math/rand/v2"
)

type population[T any] struct {
	pool   [][Modes]T
	active []*T
	rng    *rand.Rand
}

func spawn[T any](initial []Bank, noise uint64, init func(float64) T) population[T] {
	p := population[T]{make([][Modes]T, len(initial)), make([]*T, len(initial)), rand.New(rand.NewPCG(noise, 11))}
	for i, b := range initial {
		for k, g := range b {
			p.pool[i][k] = init(g)
		}
	}
	return p
}

func (p *population[T]) selectCue(i, k int) *T {
	p.active[i] = &p.pool[i][k]
	return p.active[i]
}

func bounded(g float64) float64 { return max(-1, min(1, g)) }

type probe struct {
	center, delta, loss, load, radius float64
}

type search struct{ population[probe] }

func SPSA(initial []Bank, noise uint64) Arm {
	return &search{spawn(initial, noise, func(g float64) probe { return probe{center: g, radius: .035} })}
}

func (p *search) Propose(s []Sense, a []Action) {
	for i, x := range s {
		q := p.selectCue(i, x.Mode)
		q.load = x.Load
		if q.delta == 0 {
			q.delta = q.radius * float64(2*p.rng.IntN(2)-1)
			a[i] = Action{x.Mode, bounded(q.center+q.delta) * x.Load}
		} else {
			a[i] = Action{x.Mode, bounded(q.center-q.delta) * x.Load}
		}
	}
}

func (p *search) Settle(out []Outcome) {
	for i, o := range out {
		q := p.active[i]
		loss := (1/o.Reward - 1) * .17 * .17 / (q.load * q.load)
		if q.loss == 0 {
			q.loss = max(loss, 1e-16)
			continue
		}
		u, v := bounded(q.center+q.delta), bounded(q.center-q.delta)
		gradient := (q.loss - loss) / (u - v)
		step := min(.5*math.Abs(gradient), math.Sqrt(loss)+q.radius)
		q.center = bounded((u+v)/2 - math.Copysign(step, gradient))
		q.radius = min(.13, .035+.26*step)
		q.delta, q.loss = 0, 0
	}
}
