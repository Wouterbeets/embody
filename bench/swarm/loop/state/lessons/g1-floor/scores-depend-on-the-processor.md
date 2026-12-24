---
track: g1-floor
claim: The same G1 body scores differently on another kind of processor
status: practice
evidence: champion on 20 practice trials against the shared record: 0 of 20 identical, sd 0.012 per trial, largest 0.036, mean +0.001, falls 1 against 2; old and new loop code on one machine: 20 of 20 identical
breaks: the walkers, which compile without -march=native, are identical everywhere tried (48 of 48)
---
The network is compiled with -march=native -ffast-math, so rounding differs, and contact physics amplifies it. Compare practice runs only within one machine. The judge
now refuses to finish an exam on another kind of processor.
