# Adroit hammer

150 fresh seeds per row (3 x 50), body frozen first. "Any" is the environment's own success, "held" means driven in for more than 25 of 200 steps.

| eyes | touch | any | held | median first success |
|---|---|---:|---:|---:|
| exact | off | 100.0 | 100.0 | 0.58 s |
| exact | on | 100.0 | 100.0 | 0.58 s |
| camera | off | 99.3 | 99.3 | 0.58 s |
| camera | on | 99.3 | 99.3 | 0.58 s |

Best published without demonstrations: 99.0 (State-to-Visual DAgger, from images). Ours is given object poses, so this is not like for like.

**How it hammers.** Drop the open hand on the handle, close, lift while the grip is still closing, bring the head beside the nail, swing.

**What each sensor was worth** (40 development seeds)

- Touch: nothing. Using it to wait for a firm press before lifting was harmful (100 to 0 with exact eyes, 95 to 58 with the
  camera): a long squeeze pushes the handle out of the hand. In the final body it only notices an empty hand, which never decided a run.
- Knowing how old the picture is: everything. The body works out where the hammer sits in the hand by comparing the picture
  with where the hand *was* when it was taken. Without that the camera tier falls from 95 to 2.5.
- Averaging over frames: no measurable difference (97.5 without).

**Misses.** One camera seed. In development the camera misses were nails that stopped 2 to 4 mm short, and later swings did not finish them.

**Tuning.** The mind wrote the stages. The first grip that could lift came from a random search over 130 grips, and the
rest of the numbers were tuned on development seeds 0 to 299. The grip is brittle: numbers tuned for the camera alone scored 0 with
exact eyes, so the final ones were tuned on both.
