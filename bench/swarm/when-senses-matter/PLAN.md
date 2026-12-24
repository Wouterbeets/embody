# Plan, written before the final places were drawn

**Question.** What has to be true before touch, or a note about a place, is worth something?

**World** (`pocket.py`, MuJoCo). A light part (40 g, 24 mm wide) stands somewhere in a pocket 30 cm wide and 16 cm deep. A two-finger hand must find it, grip it
and bring it out. Sliding the part takes 0.2 N. Dials:

- **Hidden**, 0 to 100%: the eye names a region that contains the part. At 0% it is a point, at 100% it is the size of the whole pocket.
- **Joints**: *clean*, as in the simulators used so far, or *rough*, with friction that wanders by 1 N rms along the way. The body knows the size of that noise, not its value.

**One body** (`body.py`) for all arms. It keeps a map of where the part may be and picks between two moves: *grab* (go in open, close, see whether the fingers stop)
and *sweep* (cross the pocket until something is felt). It sweeps only if it can feel 0.2 N, by touch or by its joints. So the body is built to search with touch, and
the body without touch gets the best plan I found for it: with rough joints, forcing it to sweep or to push the part until it jams did much worse in practice.

**Arms.** Clean or rough joints x with or without touch, at 0, 25, 50, 75 and 100% hidden, without notes. At 0, 50 and 100%, also with a **note**: where the body's own hand
closed on the part in 3 earlier visits to that place (mean and spread). Within a place the part returns to within 12 mm (sd). Extras: a note from another
place; a touch body that never sweeps; joints of 0.05, 0.1, 0.2 and 0.5 N without touch.

**Trials.** 400 new places, one scored visit per place and arm, the same places for all arms. The first place number is 1,000,000 plus the first six hex digits
of the commit that contains this plan, so nobody could pick it. Practice used places 90000 to 94059. No arm is repeated, and no places are added.

**Score.** Share of visits done within **12 s**. I picked that limit in practice because the arms differ most around there, so a yes means
"there is a time limit at which it pays", not "it always pays". Each visit runs to 30 s, and every other limit is reported too.

## The call

Touch gain = done with touch minus done without, no notes, in points. Intervals are 95%, resampling places.

- **A.** Rough joints, all hidden: gain at least 10 and interval above 0. If not, touch doesn't pay here and nothing is decided.
- **B.** That gain is larger than with nothing hidden (interval above 0).
- **C.** That gain is larger than with clean joints (interval above 0), *and* with clean joints the interval lies within -8 to +8.

| result | call |
|---|---|
| A, B and C | **"Another channel already says it" holds: hiding is needed and not enough** |
| A and B, and with clean joints also at least 10 with the interval above 0 | "Hiding is enough": the first guess was right |
| anything else | unsettled |

`analyse.py` prints the call. Secondary, read as leads: **D** does the gain shrink when there is time to spare (30 s)? **E** does touch pay without the search that uses it?
**F** do notes gain more when more is hidden? **G** do notes gain less for a body that has touch? **H** what does a wrong note cost?

## What I expect, and what I have already seen

Practice already showed A, B, C, D and E at 12 s in most batches of 60 to 80 places, so the final test confirms rather than discovers them. The last rehearsal used a 10 s limit,
and there the gain with everything hidden was only 3 [-13, +20]. So the size depends strongly on the limit, and the report must show the whole curve.
Practice showed notes gaining about 25 points when all is hidden, with or without touch, so I expect F and not G. A body that searches is *slower* than a lucky
blind grab: below about 6 s, touch should lose.

**What this can't show.** I chose the roughness and the weight of the part, so *that* a rough joint can hide a light touch is built in. Whether the
pattern of past results needs this explanation, and how large each effect is under one honest controller, is what is measured.
How rough real G1 joints are has to be measured on a G1.

## Second test, added after the first was scored: a benchmark and a body not made for this question

The pocket is my own world. `real_bench.py` asks the same of the iPad task in `../fine-motor`, with its frozen body. A press there is only about half a newton. Physics stays as it is, but
every finger angle the body reads wanders by 0.01 rad rms and the wrist force by 0.5 N rms.

- **A fair no-touch body.** The frozen one takes 0.009 rad for contact, so it would fail for a silly reason. `ipad_fair.py` asks for 3.5 times the wander instead, the best of 0, 2, 3.5, 5 and 7
  in practice (4 of 6; the others 0 or 1 of 6). With touch nothing is changed.
- **Trials.** Seeds 7,100,000 to 7,100,059, camera-like poses, four arms: clean or rough joints, with or without touch.
- **Rule.** The pattern repeats if the touch gain with rough joints is larger than with clean joints, 95% interval above 0. Seen in practice: 5 seeds at 0.02 rad with the unchanged body,
  5 of 5 with touch and 0 of 5 without.
