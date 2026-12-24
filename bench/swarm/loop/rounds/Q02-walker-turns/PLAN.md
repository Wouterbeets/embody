# Plan: corners at speed

Written before any candidate was scored. Only the two known bodies had been run, on the 48 standard practice trials
(8 per family): champion 0.416 with 3.48 falls per trial, round one's steering body 0.574 with 3.10.

**What the spent exam logs show.** The steering body loses points in two separate ways.

1. *Orbits.* In about half of its trials it passes a waypoint at 1.0 to 2.5 m, just outside the 1 m it needs, and then circles
   it at a radius of 3.2 m until the clock runs out. One miss can cost everything after it.
2. *Fall chains.* Under payload, a biased tilt sensor and a weak knee, one fall is followed by another every 3 to 5 s.

**Ideas, one at a time, in this order**

| | Idea | Why it might work | Drop it if |
|---|---|---|---|
| A | Get out of orbits: when the waypoint is inside the turning circle, walk straight until it is outside, then turn | geometry alone, the gait is untouched | orbits stay, or falls rise |
| B | Steer by the course really travelled, not by the frame's heading, and lead the turn | the walker drifts sideways, so its heading is not its course | misses per trial don't drop |
| C | Slow down when the waypoint is far off to the side, by adding to the forward speed the gait sees | turning radius is speed over turning rate | falls rise at the lower speed |
| D | Turn less when tilted or just shoved | falls should follow tilt | falls don't drop at equal score |
| E | Small search over step time, target speed and side placement through `WALK_P` | the gait was tuned for a straight line | gain vanishes on seeds it was not tuned on |

**Seeds.** Sweeps use practice seeds 100000 and up. The 48 standard trials are for the final comparison only.

**Target.** +0.15 over the champion on those 48 with no more falls than the champion. Unknown telemetry formats (`new_firmware`)
belong to another brief, so that family is left out of the sweeps but not out of the final comparison.
