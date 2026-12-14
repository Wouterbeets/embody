package arms

import "math"

const particles = 17
const spacing = 2.0 / (particles - 1)
const speed, selection, noiseFloor, probeSize, reversal = .0038, .7, .008, .035, .018

type swarmCell struct {
	gain float64
	mass [particles * 2]float64
	last int
}

type sample struct{ target, command, reward float64 }

type channel struct {
	center           [3]float64
	uncertain        float64
	history          [probeTicks]sample
	peer             int
	mix, drive, load float64
	fitness          [particles]float64
	mean, variance   float64
}

type swarm struct {
	population[swarmCell]
	channels []channel
	groups   [][]int
	tick     int
	average  float64
	peak     float64
	low      int
	moving   bool
}

func Swarm(initial []Bank, noise uint64) Arm {
	p := spawn(initial, noise, func(g float64) swarmCell {
		return swarmCell{gain: g}
	})
	return &swarm{population: p, channels: make([]channel, len(initial))}
}

func payoff(err float64) float64 {
	x := err / .17
	return 1 / (1 + x*x)
}

const probeTicks = 96

func (c *channel) fitCost(peer *channel, residual *[probeTicks]float64, mix float64, robust bool) float64 {
	cost, sum := 0., 0.
	for t, x := range c.history {
		d := residual[t] - payoff(x.command+mix*peer.history[t].command-x.target)
		if robust {
			cost += math.Min(.09, d*d)
		} else {
			sum += d
			cost += d * d
		}
	}
	return cost - sum*sum/float64(len(residual))
}

func (p *swarm) fit(group []int, weights []float64) {
	var residual [probeTicks]float64
	for _, i := range group {
		c := &p.channels[i]
		for t, x := range c.history {
			residual[t] += x.reward - payoff(x.command+c.mix*p.channels[c.peer].history[t].command-x.target)
		}
	}
	for _, i := range group {
		c := &p.channels[i]
		for t, x := range c.history {
			residual[t] += payoff(x.command + c.mix*p.channels[c.peer].history[t].command - x.target)
		}
		best := math.Inf(1)
		for _, j := range group {
			if i == j {
				continue
			}
			for _, mix := range weights {
				cost := c.fitCost(&p.channels[j], &residual, mix, len(weights) == 1)
				if cost < best {
					best, c.peer, c.mix = cost, j, mix
				}
			}
		}
		for t, x := range c.history {
			residual[t] -= payoff(x.command + c.mix*p.channels[c.peer].history[t].command - x.target)
		}
	}
}

func (p *swarm) calibrate() {
	if len(p.groups) == len(p.channels) {
		return
	}
	weights := []float64{-.5, -.4, -.3, -.2, -.1, 0, .1, .2, .3, .4, .5}
	for range 2 {
		for _, g := range p.groups {
			p.fit(g, weights)
		}
		weights = []float64{p.pooledWeight()}
		for _, g := range p.groups {
			if len(g) > 1 {
				for _, i := range g {
					p.channels[i].mix = weights[0]
				}
			}
		}
	}
}

func (p *swarm) pooledWeight() float64 {
	best, weight := math.Inf(1), 0.
	for k := -25; k <= 25; k++ {
		mix, cost := float64(k)/50, 0.
		for _, g := range p.groups {
			var errors [probeTicks]float64
			for _, i := range g {
				c := &p.channels[i]
				for t, x := range c.history {
					errors[t] += x.reward - payoff(x.command+mix*p.channels[c.peer].history[t].command-x.target)
				}
			}
			for _, d := range errors {
				cost += math.Min(.09, d*d)
			}
		}
		if cost < best {
			best, weight = cost, mix
		}
	}
	return weight
}

func (p *swarm) predict(q *swarmCell) float64 {
	if !p.moving {
		return q.gain
	}
	shift := float64(p.tick-q.last) * speed / spacing
	q.last = p.tick
	old := q.mass
	n := len(old)
	k := n - int(shift)%n
	f := shift - math.Floor(shift)
	prev := old[k-1]
	for j := range q.mass {
		if k == n {
			k = 0
		}
		v := old[k]
		k++
		q.mass[j] = v + f*(prev-v)
		prev = v
	}
	best, peak := 0., 0
	left, mid := 0., q.mass[0]+q.mass[n-1]
	for j := range particles {
		right := q.mass[j+1] + q.mass[n-2-j]
		if j == particles-1 {
			right = 0
		}
		if score := mid + .55*(left+right); score > best {
			best, peak = score, j
		}
		left, mid = mid, right
	}
	gain := float64(peak)*spacing - 1
	if peak > 0 && peak < particles-1 {
		l := q.mass[peak-1] + q.mass[n-peak]
		r := q.mass[peak+1] + q.mass[n-2-peak]
		gain += spacing * (r - l) / best
	}
	return bounded(gain + probeSize*float64(2*p.rng.IntN(2)-1))
}

func (c *channel) confidence(cue [3]float64, count int) {
	if cue != [3]float64{} {
		margin := math.Inf(1)
		for j, v := range cue {
			d := v - c.center[j]
			margin = min(margin, math.Abs(d))
			c.center[j] += d / float64(count)
		}
		c.uncertain = .5 * max(0, 1-2.5*margin)
	}
}

func (p *swarm) Propose(s []Sense, a []Action) {
	for i, x := range s {
		c := &p.channels[i]
		c.confidence(x.Cue, p.tick+1)
		c.load = x.Load
		c.drive = p.predict(p.selectCue(i, x.Mode)) * x.Load
		a[i] = Action{x.Mode, c.drive}
		if p.tick < probeTicks {
			a[i].Output = max(-2.4, min(2.4, a[i].Output+.28*(p.rng.Float64()-.5)))
			c.history[p.tick] = sample{target: c.drive, command: a[i].Output}
		}
	}
	if p.tick < probeTicks {
		return
	}
	for i := range p.channels {
		c := &p.channels[i]
		v := 0.
		j := i
		var chain [5]int
		for k := range chain {
			chain[k] = j
			j = p.channels[j].peer
		}
		for k := len(chain) - 1; k >= 0; k-- {
			d := &p.channels[chain[k]]
			v = d.drive - d.mix*v
		}
		a[i].Output = max(-2.4, min(2.4, v))
		if !p.moving {
			continue
		}
		sum, sq := 0., 0.
		q := p.active[i]
		for j := range particles {
			f := payoff(c.drive - (float64(j)*spacing-1)*c.load)
			c.fitness[j] = f
			m := q.mass[j] + q.mass[len(q.mass)-1-j]
			sum += m * f
			sq += m * f * f
		}
		c.mean = sum + c.uncertain*(.2-sum)
		c.variance = sq + c.uncertain*(.12-sq) - c.mean*c.mean
	}
}

func (p *swarm) evolve(group []int, out []Outcome) {
	delta, variance := 0., .008
	for _, i := range group {
		c := &p.channels[i]
		delta += out[i].Reward - c.mean
		variance += c.variance + noiseFloor
	}
	for _, i := range group {
		c := &p.channels[i]
		q := p.active[i]
		inv := selection / (variance - c.variance)
		total := 0.
		for j, f := range c.fitness {
			d := delta + c.mean - f
			z := 1 + .25*inv*d*d
			w := (1-c.uncertain)/(z*z*z*z) + c.uncertain*.45
			k := len(q.mass) - 1 - j
			a, b := q.mass[j], q.mass[k]
			q.mass[j] = w*((1-reversal)*a+reversal*b) + .000001
			q.mass[k] = w*((1-reversal)*b+reversal*a) + .000001
			total += q.mass[j] + q.mass[k]
		}
		scale := 1 / total
		for j := range q.mass {
			q.mass[j] *= scale
		}
	}
}

func (p *swarm) restart(flip bool) {
	for i := range p.pool {
		for k := range p.pool[i] {
			q := &p.pool[i][k]
			q.last = p.tick
			if flip {
				old := q.mass
				for j := range particles {
					v := (old[j] + old[len(old)-1-j]) * .5
					q.mass[particles-1-j] = v
					q.mass[particles+j] = v
				}
			} else {
				j := int(math.Round((q.gain + 1) / spacing))
				q.mass[j], q.mass[len(q.mass)-1-j] = .5, .5
			}
		}
	}
	p.moving = true
}

func (p *swarm) groupByReward(out []Outcome) {
	index := map[float64]int{}
	for i, o := range out {
		j, ok := index[o.Reward]
		if !ok {
			j = len(p.groups)
			index[o.Reward] = j
			p.groups = append(p.groups, nil)
		}
		p.groups[j] = append(p.groups[j], i)
	}
}

func (p *swarm) Settle(out []Outcome) {
	if p.tick == 0 {
		p.groupByReward(out)
	}
	p.tick++
	if p.tick <= probeTicks {
		for i, o := range out {
			p.channels[i].history[p.tick-1].reward = o.Reward
		}
		if p.tick == probeTicks {
			p.calibrate()
		}
		return
	}
	r := 0.
	for _, o := range out {
		r += o.Reward
	}
	r /= float64(len(out))
	p.average += .15 * (r - p.average)
	if !p.moving {
		p.peak = max(p.peak, p.average)
		if p.average < p.peak-.115 {
			p.restart(false)
		}
		return
	}
	if r < .72*p.average {
		p.low++
	} else {
		p.low = 0
	}
	if p.low == 3 {
		p.restart(true)
		p.average = r
		return
	}
	for _, g := range p.groups {
		p.evolve(g, out)
	}
}
