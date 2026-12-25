# An ear for the planner

A small part that lets Q22's walker measure its own delay while walking and predict over that, instead of over a fixed guess of 5 + 5 ms.
Same 120 fresh trials per line, untuned planner, fast loop with real ice ([all figures](../results/planner-ear.txt)):

| Delay | Without the ear | With it | Told the true delay | Falls without, with | Ear's error after 5 s, mean |
|---|---|---|---|---|---|
| none | 0.732 | **0.754** | 0.753 | 0.00, 0.01 | 0.01 ms |
| drawn, 4 to 16 ms | 0.757 | 0.758 | 0.757 | 0.03, 0.03 | 0.43 ms |
| 10 + 10 ms | 0.367 | **0.677** | 0.673 | 2.51, 0.46 | 0.21 ms |

**On version 4 it gains nothing** (+0.000 ± 0.004): the planner's fixed guess sits in the middle of what is drawn, and it bears being 6 ms off.
It pays outside that range. It hears as well as needed: being told the truth is no better. What is still lost at 20 ms is lost to the delay itself.

**Use.** `python add.py DIR` on a body or on a copy of Q22's tools, then `MEASURE = 1`. With `MEASURE = 0` three kit trials came out the same as without the part.
`hear_check.c` tests the part alone in a second; `compare.py 20` makes the table in about 15 minutes on 4 cores.

**First try, wrong.** The ear of Q19's own walker takes the ankle for a wheel on its own. On the planner it heard 4 to 5 ms too little, because the swinging shank
drags the foot along in step with the commands. Filtering out sensor noise, my first suspicion, made it worse. With the ankle's whole row of the mass matrix the error fell to 0.3 ms.

**Change first.** The time constants are a grid with steps of 1.5 to 4 ms (`TAUGRID`); a finer one is the cheapest gain in accuracy, though no score asks for it yet.
**Breaks with** more than 16 ms of age or a foot that carries something the mass matrix doesn't know. The last wasn't tested.
