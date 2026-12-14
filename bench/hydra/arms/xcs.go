package arms

import "math/rand/v2"

type rule struct {
	low, high, gain, hits, trials, value float64
}

func (r rule) fitness() float64 { return (r.hits + 1) / (r.trials + 2) * r.value }

type niche struct {
	rules  [4]rule
	chosen int
	load   float64
}

type genetic struct{ population[niche] }

func XCS(initial []Bank, noise uint64) Arm {
	return &genetic{spawn(initial, noise, func(g float64) niche {
		var c niche
		for i, v := range []float64{g, -g, 0, g / 2} {
			c.rules[i] = rule{0, 2.4, v, 0, 0, .5}
		}
		c.rules[0].value = 1
		return c
	})}
}

func (p *genetic) Propose(s []Sense, a []Action) {
	for i, x := range s {
		c := p.selectCue(i, x.Mode)
		c.load = x.Load
		best := -1.
		for j, r := range c.rules {
			if x.Load < r.low || x.Load > r.high {
				continue
			}
			if score := r.fitness() + .08*p.rng.Float64(); score > best {
				best, c.chosen = score, j
			}
		}
		if best < 0 {
			c.rules[c.chosen].low, c.rules[c.chosen].high = 0, 2.4
		}
		a[i] = Action{x.Mode, c.rules[c.chosen].gain * x.Load}
	}
}

func (c *niche) parent(rng *rand.Rand) rule {
	a, b := c.rules[rng.IntN(len(c.rules))], c.rules[rng.IntN(len(c.rules))]
	if a.fitness() > b.fitness() {
		return a
	}
	return b
}

func (c *niche) breed(rng *rand.Rand) {
	weak := 0
	for j, v := range c.rules {
		if v.fitness() < c.rules[weak].fitness() {
			weak = j
		}
	}
	a, b := c.parent(rng), c.parent(rng)
	mix := rng.Float64()
	g := mix*a.gain + (1-mix)*b.gain
	if rng.Float64() < .08 {
		g = 2*rng.Float64() - 1
	}
	lo, hi := a.low+.12*rng.NormFloat64(), b.high+.12*rng.NormFloat64()
	c.rules[weak] = rule{min(lo, c.load), max(hi, c.load), bounded(g + .15*rng.NormFloat64()), 0, 0, .45}
}

func (p *genetic) Settle(out []Outcome) {
	for i, o := range out {
		c := p.active[i]
		r := &c.rules[c.chosen]
		r.trials = .7*r.trials + 1
		r.hits *= .7
		if o.Kept {
			r.hits++
		}
		r.value += .3 * (o.Reward - r.value)
		if !o.Kept || p.rng.Float64() < .15 {
			c.breed(p.rng)
		}
	}
}
