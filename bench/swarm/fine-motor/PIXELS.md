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

**Still not identical to the published setting:** our eye is trained on simulator labels, and it knows each object's shape and where the fixed cameras stand.
The published policies had neither. They had 100 human demonstrations, which we did not.

**Deliver** in `TASK/`: `eye.npz`, `PIXELS.md` (half a page), the confirm JSONs, and any changed body as `body_pixels.py`.
