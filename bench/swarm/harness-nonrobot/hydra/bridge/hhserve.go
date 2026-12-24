package hydra

// Bridge: serves the unchanged hydra world over line JSON. Added file; world.go/main.go/arms are untouched.

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"

	"github.com/wouterbeets/embody/bench/hydra/arms"
)

// Batch line: everything an arm would see this tick (Sense) plus the Outcome of the previous tick.
type hhTick struct {
	T      int            `json:"t"`
	Calib  []arms.Bank    `json:"calib,omitempty"`
	Mode   []int          `json:"mode,omitempty"`
	Load   []float64      `json:"load,omitempty"`
	Cue    [][3]float64   `json:"cue,omitempty"`
	Reward []float64      `json:"reward,omitempty"`
	Kept   []bool         `json:"kept,omitempty"`
	Out    []float64      `json:"out,omitempty"` // echo of the previous outputs
	Done   bool           `json:"done"`
	Sum    map[string]any `json:"summary,omitempty"`
}

// ServeHH plays `limit` ticks (3200 = full run). batch: one line per tick, reply is a JSON array of outputs.
// Otherwise: one line per organ per tick with subject=organ, reply is one number (null = 0, as the referee's
// cleared action slice). All organs of a tick are observed before the world steps, exactly like simulate().
func ServeHH(in io.Reader, dst io.Writer, n int, seed uint64, hidden, batch bool, limit int) error {
	w := newWorld(n, seed)
	if hidden {
		w.hide(seed)
	}
	calib := make([]arms.Bank, n)
	w.calibrate(calib)
	r := bufio.NewReaderSize(in, 1<<20)
	o := bufio.NewWriterSize(dst, 1<<20)
	enc := json.NewEncoder(o)
	a, out := make([]arms.Action, n), make([]arms.Outcome, n)
	last := make([]arms.Sense, n)
	var scores []float64
	ask := func(v any, reply any) error {
		if err := enc.Encode(v); err != nil {
			return err
		}
		if err := o.Flush(); err != nil {
			return err
		}
		if reply == nil {
			return nil
		}
		line, err := r.ReadBytes('\n')
		if err != nil {
			return err
		}
		return json.Unmarshal(line, reply)
	}
	for t := 0; t <= limit; t++ {
		done := t == limit
		var sum map[string]any
		if done {
			sum = map[string]any{"score": mean(scores), "ticks": limit, "seed": seed, "organs": n}
			if limit == ticks {
				s := summarize(w, scores)
				sum["phases"], sum["recovery_ticks"], sum["half_ticks"] = s.Phase, s.Recovery, s.Half
			}
			sum["boundaries"] = w.boundaries // reported only after the last action
		} else {
			w.observe(t)
		}
		if batch {
			m := hhTick{T: t, Done: done, Sum: sum}
			if t == 0 {
				m.Calib = calib
			} else {
				for _, x := range out {
					m.Reward, m.Kept = append(m.Reward, x.Reward), append(m.Kept, x.Kept)
				}
				for _, x := range a {
					m.Out = append(m.Out, x.Output)
				}
			}
			if done {
				return ask(m, nil)
			}
			for _, x := range w.sense {
				m.Mode, m.Load = append(m.Mode, x.Mode), append(m.Load, x.Load)
				if hidden {
					m.Cue = append(m.Cue, x.Cue)
				}
			}
			var ys []float64
			if err := ask(m, &ys); err != nil {
				return err
			}
			if ys == nil {
				ys = make([]float64, n)
			}
			if len(ys) != n {
				return fmt.Errorf("got %d actions", len(ys))
			}
			for i, y := range ys {
				a[i].Output = y
			}
		} else {
			for i := range n {
				m := map[string]any{"subject": fmt.Sprintf("o%d", i), "organ": i, "t": t, "done": done}
				if t == 0 {
					m["calib"] = calib[i]
				} else {
					m["reward"], m["kept"] = out[i].Reward, out[i].Kept
					m["last"] = []any{last[i].Mode, last[i].Load, a[i].Output}
				}
				if !done {
					m["mode"], m["load"] = w.sense[i].Mode, w.sense[i].Load
					if hidden {
						m["cue"] = w.sense[i].Cue
					}
				} else if i == n-1 {
					m["summary"] = sum
				}
				var y *float64
				if err := ask(m, &y); err != nil {
					return err
				}
				last[i] = w.sense[i]
				// out[i] and a[i] of the previous tick are no longer needed once organ i has been told
				a[i].Output = 0
				if y != nil {
					a[i].Output = *y
				}
			}
			if done {
				return nil
			}
		}
		scores = append(scores, w.step(a, out))
	}
	return nil
}
