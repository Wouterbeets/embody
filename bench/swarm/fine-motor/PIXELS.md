# Brief: play one solved task from the camera images

The published DexJoCo policies see camera images. So far our bodies were told where things are. This closes that gap:
the body stays, and `kit/pixels.py` works out every pose, hinge angle and the table height from the benchmark's own pictures.

    cd bench/swarm/fine-motor/kit
    python pixels.py gather TASK ../TASK/body.py      # labelled practice pictures, about 20 minutes on 4 cores
    python pixels.py learn TASK 35 START              # START = a finished neighbour's eye.npz, if there is one
    python pixels.py check TASK ../TASK/body.py       # pose error and wins on 12 practice episodes
    python run.py ../TASK/body.py TASK --eyes pixels --seeds 0:20

Measured on hammer_nail: 9,000 pictures, 28 minutes of training, marks found to about half a pixel of 640 (median, fixed cameras). In one practice
episode the hammer was placed to 1.2 mm and 0.8 degrees (median). The unchanged body won 20 of 20 practice episodes. An episode takes 60 to 100 s, nearly all of it drawing.

1. Run the frozen body unchanged first and write that score down. It is the honest baseline.
2. If it fails, read `check` before touching the body. Is one object badly seen, seen late, or hidden by the hand? Fix the eye when the eye is wrong:
   more pictures from the stage that fails, or marks that show better. Fix the body when it asks for more than eyes can give.
   Patch the smallest reflex that explains the failure, and keep the rest as it was ([BRIEF.md](BRIEF.md) says how to keep a body patchable).
3. Freeze body and eye together (hash both, push), then confirm once with `--confirm --eyes pixels`, 150 episodes take 50 to 105 minutes on 4 cores, nearly all of it drawing.
   Use `--seeds 6000000:6000150` if your task's confirm seeds were already looked at, which is so for every task in this folder.
4. Run it again with `--touch` on the same seeds. This is the tier where touch has its best chance to matter.

**Rules.** Everything in [BRIEF.md](BRIEF.md) holds. Labels come from the simulator on practice seeds played by our own bodies, never from human demonstrations.
The body gets nothing from the scene but `obs`. Known object shapes and camera positions are allowed; say so in the report.
Do not put `eye.npz` files or pictures from another task's folder to work without saying so. Report the image score in its own column, next to the published number for `rand-obj`, and never average it with the pose tiers.

**What to expect, task by task.** With perfect marks the pose fit recovers every object to within about 1 mm on all eleven tasks, after at most one set of pictures, so what is left is how well the network sees.

| task | watch for |
|---|---|
| click_mouse | the wheel and buttons move by a millimetre or less, far below what pictures show: bet on the press, not on the reading |
| pick_bucket, pinch_tongs, fold_glasses, water_plant | the hand covers the object and its hinge; feel the grip and the hinge through the finger joints. pinch_tongs fell to 35 when it could not see its hand's work (`covered`), so expect to add this there |
| bimanual_unlock_ipad | one fixed camera only. The tablet is one part, so all ten buttons follow from its pose; a real tracker gets them all wrong together, which the camera tier did not test |
| bimanual_hanoi | the discs are square: a quarter turn looks the same. If yaw jumps, fold it to the nearest quarter in the labels and in the body |
| bimanual_assembly | one fixed camera, 2.4 mm to spare. The peg is round, so its spin is a guess; never use it |
| bimanual_microwave_cook | one fixed camera; the door closes to within 0.57 degrees, so feel it shut |
| bimanual_photograph | shutter and camera body are one part, so its small marks help each other |

## The harder setting: `rand-full`

The benchmark moves one camera (`front` at one-arm tables, `back` at two-arm tables) by up to about 70 degrees, and changes the lights and the table top.
The other cameras stay where they were. On average the best trained policy falls from 54.1 to 40.3 there, and the best published method, PyRUA-Dex, from 88.5 to 81.0. The body still stays as it is; add `--full` to every command:

    python pixels.py gather TASK ../TASK/body.py --full        # 12,000 pictures, 23 minutes
    python pixels.py learn TASK 45 ../TASK/eye.npz --full      # starts from your normal eye, writes eye-full.npz
    python pixels.py check TASK ../TASK/body.py --full         # also says how far off the moved camera was placed
    python run.py ../TASK/body.py TASK --eyes pixels --full --seeds 0:20

Confirm on `--confirm --full --seeds 8000000:8000150`. Play it in blocks of 25 seeds, each with its own `--out`: `run.py` writes only at the end, and machines do stop. Run one command at a time: each already uses every core, and two together run out of memory.

What the kit does for you, and why:

- **It is never told where the moved camera stands.** It works that out from the arm (joint readings say where each link is), the table, and the things
  the fixed cameras can place. On hammer_nail the typical error is 8 mm.
- **It distrusts a view its own arm blocks.** Hidden behind the arm, the nail was still reported with confidence, up to 4 cm off. That lost both failed practice episodes.
  Marks more than 8 cm behind the arm now count a tenth, and a thing stays where it was unless something clearly shows it moved.
- **It skips table marks beside or behind a lens.** One misread mark there could move the table height by 5 to 48 cm for a whole episode (click_mouse and
  pinch_tongs, found separately). Fixed in commit 866812b. If you froze an older `kit/pixels.py`, finish on it, say so, and check `table_z` first when an episode is lost.
- To find such faults, record what the eye read in a failed episode and refit it offline. Twenty episodes refit in 45 seconds, against minutes for playing them.

**Two-arm tables are harder,** because the moved camera is the only one that is not on a wrist, and an arm often stands in front of it. iPad and photograph went through
with their bodies unchanged. Hanoi (0 of 12), peg (4 of 14) and microwave (9 of 12) did not. What repaired those in practice, none of it confirmed yet:

- place a resting thing by the median of its looks before the first grasp, not by the mean or the first look;
- while a thing is held, let the hand say where it is;
- take a close look with the wrist camera before grasping something the fixed view cannot see.

**Give the body slack where the eye is weakest.** The glasses body broke when the table was read 4 mm too low. Taking the middle of three readings (table, glasses, case) fixed it.

**Still not identical to the published setting:** our eye is trained on simulator labels, and it knows each object's shape and where the fixed cameras stand.
The published policies had neither. They had 100 human demonstrations, which we did not.

**Deliver** in `TASK/`: `eye.npz`, `PIXELS.md` (half a page), the confirm JSONs, and any changed body as `body_pixels.py`.
