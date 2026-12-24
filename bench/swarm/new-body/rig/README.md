# Rig

The kitchen's G1 on a plain floor, a fast training version of it, and the bench that judges a body. Read `../notes/RUNTIME.md` for how to use them.

`pip install mujoco==3.3.1 numpy scipy torch`. `model/` is generated: `build_model.py model` exports it from robosuite's `robosuite-sonic` branch (commit 96da5da). After exporting, wall geoms and textures were removed, and `spec.json` lists the joints with the left hand before the right.

`reference/previous_body.json` is the previous body's own getup and walking policies in this bench: getup 12/12 in a median 1.68 s, beside counters 8/8, pushes 6/8 (both 600 N shoves fell), walking 9/9.

The `front` trials were added at 15:00 UTC on 24 December, after the previous body's policies had left this machine. They have no reference score yet.
