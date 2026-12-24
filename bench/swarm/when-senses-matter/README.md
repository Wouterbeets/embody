# When do touch and notes matter?

**When something is hidden *and* no other channel says it.** Hiding alone was not enough: with perfect joints, touch gained nothing even with
everything hidden. With joints as imperfect as real ones may be, it gained 31 points.

![Parts found, by how much is hidden, with clean and rough joints](result.svg)

A hand looks for a light part in a pocket it can't see into. 400 fresh places, everything decided in [PLAN.md](PLAN.md) before they were drawn. Gain in the share done within 12 s:

| how much is hidden | 0% | 25% | 50% | 75% | 100% | 95% interval at 100% |
|---|---:|---:|---:|---:|---:|---|
| touch, clean joints | 0 | +1 | +1 | +1 | **0** | -2 to +2 |
| touch, rough joints | 0 | +8 | +19 | +25 | **+31** (63 to 94%) | +26 to +36 |
| own note, rough joints, no touch | 0 | | +17 | | **+32** (63 to 96%) | +28 to +38 |
| own note, rough joints, with touch | 0 | | +2 | | **+5** (94 to 100%) | +3 to +8 |

"Clean" joints have no friction the robot can't predict, as in the simulators used so far. "Rough" ones have friction that wanders by 1 N. The part needs 0.2 N to move.

## What this says about the null results

The first guess was that touch, notes and teachers added little because the tests told the robot nearly everything. That is half of it.
[What the nulls share](WHAT-THE-NULLS-SHARE.md) shows that touch also gained nothing in 1,310 episodes where things *were* hidden or blurred, and 101 of them failed.
The simulated finger that stops short of its command had already said "contact". So those results measured how much perfect joints carry. They weren't failures of touch.

## The same on a benchmark that wasn't built for this

The iPad task of `../fine-motor`, where a press is about half a newton. Same physics, same camera-like poses, 60 fresh seeds per arm:

| joint readings | without touch | with touch |
|---|---:|---:|
| perfect, as published | 60 of 60 | 60 of 60 |
| finger angles wander by 0.01 rad, wrist force by 0.5 N | **31 of 60** | **60 of 60** |

The gain grows by 48 points [+35, +62]. "Touch was worth nothing here" was true, and true only for perfect joints. The body without touch was told how rough its joints are and got the best of five
thresholds for it; a body designed for rough joints from the start might do better.

## What else came out

- **A sense needs a skill that uses it.** The same touch without the search move gained 10 points instead of 31.
- **Touch and notes stand in for each other.** Three earlier visits to a place were worth as much as touch (96 against 94%). Having both added 5.
  Part of that is the ceiling, but at 8 s, far from it, a note still gave less to the body with touch (31 points against 48).
- **It depends on the clock.** Under 6 s touch *loses*, by about 24 points at 4 s, because feeling around is slower than a lucky grab. At 30 s nearly everybody gets there and the gain is 2.
- **A wrong note costs 8 to 14 points,** although the body doubts every note a little. Touch did not protect against it.
- **The change comes early.** Without touch, joints that wander by 0.05 N did as well as clean ones (94%), 0.1 N gave 88% and 0.2 N, the weight of the part's own friction, 64%.

## Limits

- **How rough real joints are is my assumption.** That a rough joint hides a light touch is built in. The sizes, and that hiding alone is not enough, are measured.
- The 12 s limit was chosen in practice, where the arms differ most. A shorter or much longer one gives a smaller or opposite answer (right panel).
- One world, one part, one body with two moves. A better plan for the body without touch may exist; I tried forcing it to sweep and to push until the part jams, and both did much worse.
- Notes were tested where the part returns to nearly the same spot. In a place without habits they would be worth nothing.

## Next

Measure it on the robot: move each finger slowly through air and record how far its motor current strays from the model. That one number says whether the no-touch results of the
fine-motor benches will survive on hardware. In simulation, give every bench a rough-joint setting before asking what touch is worth.

## Files

`pocket.py` world, `body.py` body, `trial.py` places and notes, `run.py` all arms, `analyse.py` every number and the call ([results.txt](results.txt)), `figure.py`,
`nulls.py` the pooled table, `real_bench.py` and `ipad_fair.py` the iPad test, `test_pocket.py` checks. `rehearsal.jsonl` is practice, `final.jsonl` the scored run, `DRAW.txt` how the places were drawn.

    pip install mujoco==4.2.0 numpy
    python test_pocket.py && python run.py out.jsonl 12284530 400 && python analyse.py out.jsonl      # about 15 minutes on 4 cores
