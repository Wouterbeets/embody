package arms

import "math"

type specialist struct {
	gain, mass, sum float64
}

type contest struct {
	options  [5]specialist
	chosen   int
	surprise float64
}

type bandits struct {
	population[contest]
	broadcast float64
}

func Thompson(initial []Bank, noise uint64) Arm {
	return &bandits{population: spawn(initial, noise, func(g float64) contest {
		return contest{options: [5]specialist{{g, 3, 3}, {bounded(g - .1), 0, 0}, {bounded(g + .1), 0, 0}, {-g, 0, 0}, {0, 0, 0}}}
	})}
}

func (p *bandits) Propose(s []Sense, a []Action) {
	for i, x := range s {
		c := p.selectCue(i, x.Mode)
		best := math.Inf(-1)
		for j, v := range c.options {
			precision := 1 + v.mass
			sample := (v.sum+.4)/precision + (.1+.2*p.broadcast)*p.rng.NormFloat64()/math.Sqrt(precision)
			if sample > best {
				best, c.chosen = sample, j
			}
		}
		a[i] = Action{x.Mode, c.options[c.chosen].gain * x.Load}
	}
}

func (p *bandits) Settle(out []Outcome) {
	total := 0.
	for i, o := range out {
		c := p.active[i]
		v := &c.options[c.chosen]
		err := math.Abs(o.Reward - (v.sum+.4)/(v.mass+1))
		total += err
		c.surprise += .3 * (err - c.surprise)
		decay := .96 - .75*c.surprise
		weak, low := -1, math.Inf(1)
		for j := range c.options {
			b := &c.options[j]
			b.mass *= decay
			b.sum *= decay
			if j != c.chosen && b.sum < low {
				weak, low = j, b.sum
			}
		}
		v.mass++
		v.sum += o.Reward
		if !o.Kept || o.Reward < .85 {
			g := bounded(v.gain + (.06+.38*(1-o.Reward))*p.rng.NormFloat64())
			c.options[weak] = specialist{g, 0, 0}
		}
	}
	p.broadcast += .2 * (total/float64(len(out)) - p.broadcast)
}
