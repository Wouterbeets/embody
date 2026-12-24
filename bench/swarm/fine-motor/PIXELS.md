# Brief: play one solved task from the camera images

The published DexJoCo policies see camera images. So far our bodies were told where things are. This closes that gap:
the body stays, and `kit/pixels.py` works out every pose, hinge angle and the table height from the benchmark's own pictures.

    cd bench/swarm/fine-motor/kit
    python pixels.py gather TASK ../TASK/body.py      # labelled practice pictures, about 20 minutes on 4 cores
    python pixels.py learn TASK 35 START              # START = a finished neighbour's eye.npz, if there is one
    python pixels.py check TASK ../TASK/body.py       # pose error and wins on 12 practice episodes
    python run.py ../TASK/body.py TASK --eyes pixels --seeds 0:20

1. Run the frozen body unchanged first and write that score down. It is the honest baseline.
2. If it fails, read `check` before touching the body. Is one object badly seen, seen late, or hidden by the hand? Fix the eye when the eye is wrong:
   more pictures from the stage that fails, or marks that show better. Fix the body when it asks for more than eyes can give.
3. Freeze body and eye together (hash both, push), then confirm once with `--confirm --eyes pixels`, about 150 episodes in 20 to 40 minutes.
   Use seeds from 6000000 if your task's confirm seeds were already looked at.
4. Run it again with `--touch` on the same seeds. This is the tier where touch has its best chance to matter.

**Rules.** Everything in [BRIEF.md](BRIEF.md) holds. Labels come from the simulator on practice seeds played by our own bodies, never from human demonstrations.
The body gets nothing from the scene but `obs`. Known object shapes and camera positions are allowed; say so in the report.
Report the image score in its own column, next to the published number for `rand-obj`, and never average it with the pose tiers.

**Still not identical to the published setting:** our eye is trained on simulator labels, and it knows each object's shape and where the fixed cameras stand.
The published policies had neither. They had 100 human demonstrations, which we did not.

**Deliver** in `TASK/`: `eye.npz`, `PIXELS.md` (half a page), the confirm JSONs, and any changed body as `body_pixels.py`.
