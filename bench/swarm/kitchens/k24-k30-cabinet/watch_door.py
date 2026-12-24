"""DIAGNOSTIC REPLAY, NOT A SCORED VISIT. Runs the frozen visit.py on the OpenCabinet scene alone and also logs what the visit does not:
the true angle of every wall-cabinet door, and a picture each second. The body, the runner's physics and the scene are unchanged:
seed 1377 is what the scored visit (seed 777, seventh task) uses for this scene.
Usage: watch_door.py KITCHEN OUT_DIR SIM_SECONDS"""
import re, sys
from pathlib import Path
k, out, cap = sys.argv[1:]
RUNNER = Path("/home/user/kitchen-setup/visit.py")
src = RUNNER.read_text()
line = "        s = w.step(); clock.ticks += 1\n"
assert src.count(line) == 1
src = src.replace(line, line + "        _watch(w, s)\n")
sys.argv = [str(RUNNER), "--body", "/home/user/embody/bench/kitchen60/runs/2-unknown-k54/body", "--layout", k, "--style", k, "--seed", "1377",
            "--tasks", "OpenCabinet", "--cap-s", cap, "--out", out]
S = {}
def _watch(w, s):
    import json, mujoco, numpy as np
    from PIL import Image
    if s["tick"] % 25: return
    m, d, f = w.env.sim.model._model, w.env.sim.data._data, w.env.fxtr
    if not S:
        S["f"] = open("doors.jsonl", "w"); Path("pics").mkdir(exist_ok=True)
        js = [i for i in range(m.njnt) if m.jnt_type[i] == 3 and "cab" in m.joint(i).name and d.xanchor[i][2] > 1.1]
        S["j"] = js
        hs = [g for g in range(m.ngeom) if "handle" in m.body(m.geom_bodyid[g]).name and f.name in m.body(m.geom_bodyid[g]).name]
        info = dict(fixture=f.name, type=type(f).__name__, pos=np.round(f.pos, 3).tolist(), size=np.round(f.size, 3).tolist(), joints=f.door_joint_names,
            hinges={m.joint(i).name: dict(at=np.round(d.xanchor[i], 3).tolist(), axis=np.round(d.xaxis[i], 2).tolist(), range=np.round(m.jnt_range[i], 3).tolist(),
                                          damping=round(float(m.dof_damping[m.jnt_dofadr[i]]), 3), friction=round(float(m.dof_frictionloss[m.jnt_dofadr[i]]), 3)) for i in js},
            handles={m.geom(g).name: [np.round(d.geom_xpos[g], 3).tolist(), np.round(m.geom_size[g], 3).tolist()] for g in hs})
        Path("door_info.json").write_text(json.dumps(info, indent=1))
        S["r"] = mujoco.Renderer(m, 360, 480); c = S["c"] = mujoco.MjvCamera(); c.type = mujoco.mjtCamera.mjCAMERA_FREE
        c.lookat[:] = [f.pos[0], f.pos[1], 1.25]
        import math
        p = d.xpos[w.mmap["pelvis_body_id"]]; c.azimuth = math.degrees(math.atan2(f.pos[1] - p[1], f.pos[0] - p[0])) + 35; c.elevation = -12; c.distance = 2.3
    b = s["body"]
    S["f"].write(json.dumps(dict(tick=s["tick"], ok=s["task"]["success"], pelvis=[round(v, 3) for v in b["pelvis_pos"]], up=b["upright"],
        q={m.joint(i).name: round(float(d.qpos[m.jnt_qposadr[i]]), 3) for i in S["j"]})) + "\n"); S["f"].flush()
    if s["tick"] % 500 == 0:
        S["r"].update_scene(d, camera=S["c"], scene_option=w._vopt); Image.fromarray(S["r"].render()).save(f"pics/{s['tick']:06d}.jpg")
exec(compile(src, str(RUNNER), "exec"), {"__name__": "__main__", "__file__": str(RUNNER), "_watch": _watch})
