# What the "it added nothing" results have in common

**In almost every one, the robot already had the fact from somewhere else.** That is a wider statement than "the tests hide nothing", and the numbers
favour it: where the tests did hide things, touch still added nothing.

Written before the experiment in this folder was designed.

## The first guess, tested

*Guess: touch, notes and teachers add little because the tests tell the robot nearly everything.*

`nulls.py` pairs every published run with touch to its twin without, seed by seed: same body, same scenes.

| what the body saw | pairs of runs | episodes | failed without touch | only touch won | only no touch won | gain from touch, points [95%] |
|---|---:|---:|---:|---:|---:|---|
| exact poses | 28 | 4,200 | 1 | 1 | 0 | +0.02 [-0.02, +0.07] |
| camera-like poses | 28 | 4,200 | 12 | 3 | 8 | -0.12 [-0.27, +0.04] |
| object hidden by the hand, or camera error x2 to x5 | 14 | 1,310 | 101 | 13 | 10 | **+0.23 [-0.49, +0.95]** |

- **For the first two rows the guess is right.** Nothing was hidden, almost nothing failed, nothing was left to add.
- **For the third row it is not enough.** Things were hidden or badly blurred, 101 episodes failed, and touch rescued 13 while losing 10. So
  hiding alone doesn't make touch pay. More trials won't change that much: a gain above one point is already unlikely there.
  (These bodies and stress levels were chosen by their authors, and one body can appear in several runs.)

## What fits better: is the fact new, and does anything hang on it?

An extra sense or note pays only if it passes every one of these. Each null fails at least one.

| It fails because | Where we saw it |
|---|---|
| **1. Nothing is missing** | Exact and camera tiers above |
| **2. Another channel already says it** | *Touch:* a finger that stops short of its command says "contact", and simulated joints are perfect. The clearest case is bimanual_unlock_ipad: version 04 won 20 of 20 with touch and **0 of 20** without. Then the body learned to read its own knuckle, and it was 20 of 20 both ways. In bimanual_assembly, taking out the pads costs nothing while the wrist still feels, and taking out finger angles as a ruler costs 42 points. *A teacher (Q04):* 34 of 100 told, 36 with no teacher, because the model already knew the squat. *Notes (Q03):* 0.834 with notes, 0.856 cold. Each mind had 60 practice trials, enough to find out what the notes said |
| **3. It is new, but nothing hangs on it** | *Wrist cameras* cut the aim error from 1.5 to 0.4 cm, yet 39 against 34 of 40 kitchens is not settled, because second tries succeed anyway. *Late look (Q08):* 3 mm of aim buys little when the sweep starts 8.5 cm behind the object. click_mouse still won with touch *and* finger lag removed |
| **4. It is new and it matters, but it is used badly** | Adroit hammer: waiting for firm touch took it from 100 to 0. pinch_tongs: a touch reflex lost 3 of 40 that were won without it. L05: contact by the wrong link taught a good eye a wrong distance |

**Added after the page was first written: 600 lifts by the regrown body** (its own thread publishes the report; 50 lifts per cell, so read differences with care).

| error of the told place | neither sense | touch | wrist cameras | both |
|---|---:|---:|---:|---:|
| 2 cm | 38 | 46 | 49 | 50 |
| 4 cm | 29 | 28 | 42 | 45 |

More was hidden at 4 cm, and touch was worth *less*. That goes against "the more hidden, the more touch pays" and has a plain cause of kind 4: after a miss, that body
searches in a fixed ring and doesn't use what it felt. At 2 cm touch paid mostly on a sponge that slips, which fits a fact the joints don't show, though nobody tested that.

"The controllers never learned to use touch" (4) is real but can't be the main story: the iPad body used touch, needed it, and stopped needing it when a
second channel opened.

**Two results that need care.** Tongs hidden from view fell to 35 of 100, but nobody ran that with touch, so it says nothing either way. The kitchen
grasp's 31 against 28 of 32 comes from a faulty empty-hand rule in the no-touch arm, as its authors found themselves. With that rule removed, on 64 new kitchens
with thin objects, no touch carried 44 and touch 38 (p = 0.11).

## So are they failures?

Not of touch. They measure how much the robot's other channels already carry, and one of those channels is suspect: **simulated joints have no friction
that wanders and no backlash.** On a real arm, the finger-lag trick may drown. If so, the nulls are a fact about clean joints, not about hands.

## What would tell the explanations apart

A part to be found by feel, with two dials instead of one:

| | hiding, with clean joints | hiding, with rough joints |
|---|---|---|
| "Only hiding matters" predicts | touch pays | touch pays |
| "Another channel already says it" predicts | touch adds nothing, even fully blind | touch pays |
| "Nothing hangs on it" predicts | a gain only when time is short | the same |

Notes about one particular setup go through the same test: they should pay when the place is hidden, and pay less for a body that can find it cheaply by feel.
