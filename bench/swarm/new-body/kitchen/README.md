# Real RoboCasa kitchens, without any earlier body

Files kept elsewhere in this repository are left out here: `embody/` (bench/robocasa/world.py and the bench/kitchen60 harness kit) and `g1_senses.py` (swarm sensors).

`bash setup.sh` (2 minutes, 12 GB) installs the simulator in `/home/user/sim`. Then:

    MUJOCO_GL=egl /home/user/sim/venv/bin/python visit_senses.py --body BODY --layout 3 --tasks OpenDrawer --cap-s 60 --senses tactile,lidar,wrist,imu --out /abs/new/folder

It is the frozen scoring runner with one addition, `--senses`. The body runs in a jail without network: its folder is `/app`, the robot spec `/run/robot/spec.json`, the head camera `/live/retina/retina.bin`, the new senses `/live/senses/*.bin` and `state["senses"]`. `servo.py` may answer with a bare command or with `{"bet": {"act": command}}`. `sim_env.make_sim_world(...)` in `embody/bench/kitchen60/harness/fresh60/kit/` builds a kitchen in-process for training data and benches.

Speed: 110 ticks a second without extra senses, 46 with all four. At most two visits at once on 16 GB.

**Held out:** kitchens 6, 12, 18, 24, 30, 36, 42, 48, 54 and 60, layouts and styles. Never train, tune or look at pictures there. The final comparison with the previous body runs in them.
