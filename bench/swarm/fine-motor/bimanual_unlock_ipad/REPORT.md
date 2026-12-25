# Unlock an iPad with two hands

The left hand takes the tablet by its bottom edge and lifts it off its stand. The right index finger types 1, 2, 3.
A wrong digit, or the same digit twice, ends the episode.

**The final body unlocked 600 of 600 held-out tablets, 150 in each of four sensor setups.** In the two setups where we
also checked the hold, the tablet was off the stand and gripped by the thumb and two or more fingers at every digit, 300 of 300.

| success % on 3 x 50 seeds from 4000000 | no touch | touch | median time |
|---|---:|---:|---:|
| exact poses | 100 | 100 | 6.2 s |
| camera-like poses (15 Hz, late, biased) | 100 | 100 | 6.7 s |

Best policy trained on demonstrations: DP-C, 52.0. The best published method, PyRUA-Dex, scores 100 (see [PIXELS.md](PIXELS.md)).
**This is not a like-for-like win.** DP-C works from camera images and learned from
human demonstrations. Ours is handed the pose of the tablet and of every button, and its code was written for this task.

## The first 600 of 600 was not what it looked like

The success rule only asks which digits were touched. Our first frozen body also scored 600 of 600 (seeds from 1000000,
`results/first-freeze/`), but a separate contact check, `held.py`, found the tablet still leaning on its stand in 150 of 150
episodes. It had twisted about 35 degrees in the hand. The body was then changed, so the table above uses new seeds.
A search over grips on practice seeds cut the twist to 5 degrees: hand 3 cm closer, thumb pushing 9 N instead of 3.
We don't know how often the published policies lift the tablet clear, because the rule does not ask.

## What each part was worth (20 practice seeds each)

| taken out | sensors | success |
|---|---|---:|
| nothing | all four | 20/20 |
| waiting well back until the tablet stops moving | camera, touch | 0/20 |
| firm grip (back to the first body's hand) | camera, touch | 6/20 |
| firm grip | camera | 5/20 |
| wrist force and outer finger joints (knuckle only) | camera | 18/20 |
| averaging noisy poses | camera, touch | 20/20 |
| lifting straight up before carrying | camera, touch | 20/20 |
| left hand (tablet stays on the stand) | exact, touch | 0/20 |
| left hand | camera, touch | 8/20 |

The last two rows do not prove two hands are needed. The typing motion was tuned for a held tablet.

**Touch was worth nothing here** once the body without it got its own way to feel contact. A held tablet gives way, so a
press is only about half a newton. Finger lag and wrist force both show it. That relies on noise-free joint and force readings.

## Where it breaks

With the camera bias multiplied by 3 (9 mm, 6 deg) it wins 18/20 with touch and 17/20 without. At 6 times it wins 3/20 and
2/20. The camera tier also gives every button its own independent bias, and we aim at the button itself, which is kinder than
a real tracker that gets the whole tablet wrong at once. Tablet weight changed by up to 25%: 20/20 (camera, no touch).

The body does not recover from a dropped tablet, and it has never had to. No bet was missed in the final 600 episodes.

## How it got there (practice seeds, `history/`)

| body | change | result |
|---|---|---|
| 01 | grip, lift, type (rebuilt from 02 by undoing one line) | 0/8: right wrist jammed at its joint limit |
| 02 | roll the tablet to face up | 20/20 with exact poses and touch |
| 03 | average poses when the stand seems to move | camera 17/20 with touch, 14/20 without |
| 04 | correct fingertip length (1 cm short), wait for the tablet to settle | touch 20/20; without touch 0/20 |
| 05 | feel the knuckle, not the sum of all joints | 20/20 in all four |
| 06 | tidied; first freeze | 600/600 held out, never clear of the stand where checked |
| 07 | firm grip, lift clear, new holding spot, lighter touch sense; second freeze | 600/600 held out, clear of the stand |

## Lessons for another hand

- Check the thing you meant, not only the score.
- A finger waiting over a tablet that is about to rise will type on it. Keep it well back until the other hand stops.
- The arms trail a moving target by about 0.4 s. Sending the target ahead by velocity x 0.4 s removes most of it.
- Avoid holding spots where the right shoulder joint 2 is near zero. The arm controller stalled 3 cm short there.
- Finger joints bend in opposite directions on contact, so adding their errors hides a touch.

## Run it

    python kit/run.py bimanual_unlock_ipad/body.py bimanual_unlock_ipad --seeds 4000000:4000150 --eyes camera
    python bimanual_unlock_ipad/held.py camera 4000000:4000150
    ABLATE='firm grip' python kit/run.py bimanual_unlock_ipad/ablate.py bimanual_unlock_ipad --eyes camera
    python bimanual_unlock_ipad/stress.py 3 6

The confirm files say `"kind": "dev"` because the seeds were given by hand. The body's hash is in `FROZEN.sha256`.
