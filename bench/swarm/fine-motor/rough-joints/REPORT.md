# Does touch matter once joints read imperfectly?

Our bodies gained nothing from touch, but the simulator's joints are perfect: a finger that stops short of its command already says "contact".
[when-senses-matter](../../when-senses-matter/README.md) found that touch saves the iPad body when joints wander. We ran the same wander on four more frozen bodies.

Every finger angle the body reads wanders by 0.01 rad (rms) and the wrist force by 0.5 N, forgotten after half a second. Physics is unchanged. Camera-like poses, 60 fresh seeds per cell.

| body | perfect joints, no touch / touch | rough joints, no touch | rough joints, touch |
|---|---:|---:|---:|
| bimanual_unlock_ipad (measured by when-senses-matter) | 60 / 60 | 31 | **60** |
| hammer_nail | 60 / 60 | 60 | 60 |
| pinch_tongs | 60 / 60 | 56 | 56 |
| water_plant, frozen | 60 / 60 | 0 | 0 |
| water_plant, one tolerance widened (60 new seeds) | not rerun | 60 | 60 |
| bimanual_assembly | 60 / 60 | 22 | 21 |

**Touch helped on one body of five.** Rough joints cost the tongs 4 wins of 60 and hurt three others badly, each in its own way:

- **Contact too light for the joints to feel** (iPad, about half a newton per press). Touch fixes this completely.
- **Joints used as a ruler** (assembly). The body works out where the peg sits from its finger angles. Touch says that there is contact, not where to a millimetre,
  so it cannot help. This is our explanation; we did not isolate it.
- **A check that assumed perfect joints** (water_plant). It waited until no finger reading moved by more than 0.004 rad, which never happened, so it never lifted.
  Widening that one number fixed it with or without touch.

So "touch adds nothing" holds with perfect joint readings, and should be tested again on hardware.

**Limits.** How rough real joints are is an assumption. These bodies were not designed for rough joints: a body rebuilt for them, with or without touch, may do better.
The iPad body without touch was given a threshold for its roughness; the frozen ones here were not. With 60 seeds, a gain under about 10 points could be missed where scores sit mid-range.

Run: `python ../../when-senses-matter/real_bench.py TASK 0.01 7000000 60 OUT.json`, and `python run.py water_plant.py water_plant 0.01 7100000 60 water_plant.json`.
