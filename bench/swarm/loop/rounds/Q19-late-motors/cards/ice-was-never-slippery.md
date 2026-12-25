---
track: robo12
claim: Lowering only the floor's friction changes nothing in MuJoCo, so the ice of versions 1 to 3 was ordinary floor
status: practice
evidence: the contacts kept a friction of 1.0 while the floor was at 0.24; with the feet lowered too, Q12's walker without delays drops from 0.78 to 0.14 at 0.25 (12 trials)
breaks: a floor geom with a higher priority than the feet decides alone; then lowering it is enough
---
MuJoCo gives a contact the larger friction of its two geoms unless one has priority. Another thread found it by reading d.contact. A family on which every body scores like on plain floor deserves that look.
With real ice, walkers so far stay up above about 0.55 and fall over and over below 0.45. After 40 generations with real ice in the search the walker scores 0.575 on 0.4 to 0.6, against 0.351 before it.
