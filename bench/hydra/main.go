package main

import (
	"encoding/json"
	"flag"
	"log"
	"os"
	"slices"
	"time"

	"github.com/wouterbeets/embody/bench/hydra/arms"
)

type run struct {
	Seed     uint64     `json:"seed"`
	Score    float64    `json:"score"`
	Phase    [4]float64 `json:"phases"`
	Recovery int        `json:"recovery_ticks"`
	Cost     float64    `json:"us_per_tick"`
}

func mean(xs []float64) float64 {
	sum := 0.
	for _, x := range xs {
		sum += x
	}
	return sum / float64(len(xs))
}

func summarize(w *world, scores []float64) run {
	a, b, c := w.boundaries[0], w.boundaries[1], w.boundaries[2]
	r := run{Score: mean(scores), Recovery: -1, Phase: [4]float64{mean(scores[:a]), mean(scores[a:b]), mean(scores[b:c]), mean(scores[c:])}}
	threshold := .8 * mean(scores[b-100:b])
	for end := b + 32; end <= c; end++ {
		if mean(scores[end-32:end]) >= threshold {
			r.Recovery = end - b
			break
		}
	}
	return r
}

type reference struct {
	w        *world
	bank     []arms.Bank
	tick     int
	periodic bool
}

func (r *reference) Propose(s []arms.Sense, a []arms.Action) {
	if !r.periodic || (r.tick%600 == 0 && r.tick < r.w.boundaries[2]) {
		r.w.calibrate(r.bank)
	}
	for i, x := range s {
		a[i] = arms.Action{Reflex: x.Mode, Output: r.bank[i][x.Mode] * x.Load}
	}
	r.tick++
}

func (*reference) Settle([]arms.Outcome) {}

func player(w *world, name string, noise uint64) arms.Arm {
	initial := make([]arms.Bank, len(w.organs))
	w.calibrate(initial)
	switch name {
	case "oracle", "periodic":
		return &reference{w: w, bank: initial, periodic: name == "periodic"}
	case "monolithic":
		return arms.Monolithic(initial, noise)
	default:
		return arms.Contestants[name](initial, noise)
	}
}

func simulate(w *world, p arms.Arm) run {
	n := len(w.organs)
	s, a, out := make([]arms.Sense, n), make([]arms.Action, n), make([]arms.Outcome, n)
	scores := make([]float64, ticks)
	start := time.Now()
	for t := range ticks {
		w.observe(t)
		copy(s, w.sense)
		clear(a)
		p.Propose(s, a)
		scores[t] = w.step(a, out)
		p.Settle(out)
	}
	elapsed := time.Since(start)
	r := summarize(w, scores)
	r.Cost = float64(elapsed.Nanoseconds()) / 1000 / ticks
	return r
}

func tournament(seeds []uint64) map[int]map[string][]run {
	names := []string{"monolithic", "periodic", "oracle"}
	for name := range arms.Contestants {
		names = append(names, name)
	}
	slices.Sort(names)
	table := make(map[int]map[string][]run)
	for _, n := range []int{16, 64, 128} {
		rows := make(map[string][]run)
		for _, seed := range seeds {
			for _, name := range names {
				w := newWorld(n, seed)
				r := simulate(w, player(w, name, 9173))
				r.Seed = seed
				rows[name] = append(rows[name], r)
			}
		}
		table[n*arms.Modes] = rows
	}
	return table
}

func main() {
	dev := flag.Bool("dev", false, "use development seeds")
	flag.Parse()
	seeds := []uint64{101, 102, 103, 104, 105}
	if *dev {
		seeds = []uint64{31, 47, 59}
	}
	if err := json.NewEncoder(os.Stdout).Encode(tournament(seeds)); err != nil {
		log.Fatal(err)
	}
}
