# Runtime: the rig, the wire, and the rules

**Rig** (`rig/`): `g1_world.World` is the judge. It is the kitchen's own robot (29 body joints, two 7-joint hands) at 500 Hz on a plain floor, optionally with boxes as furniture. The robot starts flat on its back with motors off. `batch.Batch` runs about a thousand simplified robots on CPU threads, about 8,500 decisions a second on 4 cores (4 ms physics, 50 Hz decisions). There is no GPU. `check_rig.py` shows how far the two agree: standing within 1 mm of height, lying within about 1.5 cm. Train in the batch, believe only the world.

**Wire.** State in, command out, every 2 ms: `q`, `dq`, `kp`, `kd`, `tau`, 43 numbers each. Order: left leg 6, right leg 6, waist 3, left arm 7, right arm 7, left hand 7, right hand 7. Fields you leave out keep their last value, torque included. Caps: kp 250 body and 25 fingers, kd 40 and 5, torque per `spec.json`. State keys: `body`, `motors`, `spatial.clearance_8`, `applied`, and `senses`.

**A body** is a folder whose `servo.py` has a class `Servo` with `tick(state) -> command or None`, and which also runs as a program over stdin and stdout. `goal.vel = [forward, left, turn]` in the state asks it to walk (m/s and rad/s in the pelvis heading frame); without it, stand. `embody.py` stays byte-identical.

**Judge.** `python rig/bench_loco.py --body DIR` runs fixed trials: getting up on open floor, beside counters and with the soles against a cabinet front, standing under pushes, tracking commands. Don't edit the rig or the bench; report a fault instead.

**Rules**
1. No simulator truth beyond the state dict. Benches and training rewards may use truth.
2. The notes are your only heritage. **Never open the previous body**: no `science` branch of the embody repository, no `bench/kitchen*`, no `/mnt/project-files/swarm/loop/`, `kitchen-setup/`, `sensors/hands/` or `sensors/wrist/`, and no downloaded G1 policies from the internet. One look spoils the experiment.
3. Kitchens 6, 12, 18 ... 60 are held out for the final comparison. Use any others. See `kitchen/README.md`.
4. Beside each weight file store its reward terms, curriculum, training minutes, samples and bench result. The last generation did not, and it had to be guessed.
5. Log with clock times. Milestones are compared with `TIMELINE.md`.
6. A failed idea is a result. Write down what it was and its numbers.

The previous body scores getup 12/12 (median 1.68 s), counter 8/8, push 6/8 and walk 9/9 in `rig/bench_loco.py`. That is the bar.

**Known gaps in the rig.** `batch.py` leaves out self-contact. Two growers lost most first tries in the judged world to hands striking hips; `grow/getup-2/selfcol.py` adds it. `g1_world` carries no `senses`; for those use `sensors/plain_kitchen.py`. Use the `sensors/` files from 24 December 13:06 UTC or later: older ones have a lidar that looks through worktop edges, and a head camera 10 mm too low.
