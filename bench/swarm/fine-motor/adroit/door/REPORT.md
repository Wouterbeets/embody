# Adroit door

150 fresh seeds per row (3 x 50), body frozen first. "Any" is the environment's own success, "held" means open for more than 25 of 200 steps.

| eyes | touch | any | held | median first success |
|---|---|---:|---:|---:|
| exact | off | 100.0 | 100.0 | 1.06 s |
| exact | on | 100.0 | 100.0 | 1.06 s |
| camera | off | 100.0 | 99.3 | 1.29 s |
| camera | on | 100.0 | 99.3 | 1.29 s |

Best published without demonstrations: reaches 90 (DAPG paper, reinforcement learning from scratch, from state).

**How it opens the door.** Over the lever, fingers behind it, turn, pull to about 0.7 rad, straighten the fingers so they slide
off, go round the free edge, push from the inside. Pulling alone stalls near 1.1 rad.

**What each sensor was worth** (40 development seeds)

- Touch: nothing. The body never needed it, so its scores with and without are identical by construction.
- Joint feel under the camera: large. While the hand holds the lever, its own joints give the lever and door angle with no
  delay. Taking that out drops the camera tier from 100 to 67.5 (held: 37.5). Before tuning it was the difference between 2.5 and 92.5.

**Misses.** One camera seed opened the door only at the very end (5 steps held).

**Tuning.** The mind wrote the stages. 17 numbers were then tuned by random search on development seeds 0 to 299.
`history/` has the steps: turns the lever (0 %), pulls it ajar (0 %), pushes from inside (97 %), straight fingers (100 %),
feels the lever (camera 92.5 %), tuned for the camera (100 %).
