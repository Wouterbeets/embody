# Q14 plan: tune the get-up

Written before anything was scored. Reference: Q06's candidate (tuned walking network, untouched get-up). All comparisons on one machine.

**Idea 1, the get-up network.** Search the same 62 numbers Q06 used for walking (last-layer bias and scale, kp and kd, left = right), on get-ups
from lying, with evolution strategies and mirrored pairs that play the same episodes.
Why it might work: it worked for walking, and the get-up network never trained with these hands, 4 to 9 kg extra or friction of 0.3 to 0.5.
Cost of one get-up, in seconds: time not standing in the first 7 s, +1 per fall, +2 if not standing at 7 s, +5 x the summed effort.
Episodes stop once the walking network has held the body for 1.5 s. Ice and heavy loads are drawn twice as often as the other families.
Dropped if: unseen get-ups show no fewer falls and no less time down, or the track's score falls by more than 0.003.

**Idea 2, the handover.** Q05's early catch (walking takes over at 0.50 m and 0.75 uprightness, starting with the body's own speed),
switched on only when a rule says so: when the loaded feet slide, or off when the get-up has been stuck under a load. Tried on the original and the tuned get-up network.
Dropped if: falls don't drop further, or any payload trial stands more than 1 s later on average.

**Idea 3, walking again from the tuned point.** Input scaling, then a low-rank change of the last layer, with Q06's own search.
Dropped if: under +0.003 on full unseen episodes after 30 minutes each.

**Seeds.** Search: 100,000 to 299,999. Selection between points of a search: 900,000 to 909,999. Final comparison, once, after all choices:
the standard 40 and 60 fresh ones (930,000 to 930,011) in the kit's own world.

**Target.** 5 falls or fewer in those 100 trials (reference 16) with no family worse, or +0.01 in score.
