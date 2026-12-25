"""Build one kitchen task once, keep the compiled model and the settled start. dump.py LAYOUT TASK..."""
import os, sys, json, time, pickle
os.environ.setdefault("MUJOCO_GL", "egl")
L = int(sys.argv[1]); assert L in {1,2,3,4,5,7,8,9,10,11,13,14,16,19,20,22,25,26,28,31,32,34,37,38,40,43,44,46,49,50,52}, "closed kitchen"
K = "/root/w/kit/kitchen/embody/bench"
os.makedirs(f"/tmp/d{L}", exist_ok=True); os.chdir(f"/tmp/d{L}")
sys.path[:0] = [K + "/robocasa", K + "/kitchen60/harness/fresh60", K + "/kitchen60/harness/fresh60/kit"]
import yaml
yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
import builtins, re, importlib.util
from pathlib import Path
builtins.IS_FLOOR = lambda n: bool(re.fullmatch(r"floor_(\d+_)?room_main", n))
for name in ("floor", "spawn"):
    p = Path(K + f"/kitchen60/harness/fresh60/kit/{name}.py")
    src, k = re.subn(r'(\b\w+) == "floor_room_main"', r"IS_FLOOR(\1)", p.read_text()); assert k == 1
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location(name, p)); sys.modules[name] = mod; exec(compile(src, str(p), "exec"), mod.__dict__)
import mujoco, numpy as np
from sim_env import make_sim_world
for T in sys.argv[2:]:
    out = f"/home/user/f2/scenes/{T}_{L}"
    if os.path.exists(out + ".pkl"): continue
    t = time.time()
    try: w = make_sim_world(task=T, seed=777, layout_id=L, style_id=L)
    except Exception as e: print(L, T, "FAILED", repr(e)[:300], flush=True); continue
    e = w.env; assert (e.layout_id, e.style_id) == (L, L), (e.layout_id, e.style_id)
    m, d = e.sim.model._model, e.sim.data._data
    f = e.fxtr if hasattr(e, "fxtr") else e.microwave
    mujoco.mj_saveModel(m, out + ".mjb")
    joints = list(getattr(f, "door_joint_names", []))
    info = dict(layout=L, task=T, lang=w.lang, kind=type(f).__name__, name=f.name, pos=list(map(float, f.pos)), rot=float(getattr(f, "rot", 0)), size=list(map(float, f.size)),
        joints={j: list(map(float, m.joint(j).range)) for j in joints}, prefix=f.naming_prefix, qpos=np.array(w._floor_spawn_qpos), spawn=np.array(w._floor_spawn_qpos[w.mmap["base_qpos_adr"]:][:7]),
        fwd=np.array(w._spawn_fwd), mmap={k: v for k, v in w.mmap.items()}, eef=int(e.robots[0].eef_site_id["right"]), grip=list(e.robots[0].gripper["right"].contact_geoms), handle=getattr(f, "handle_name", None),
        spec=json.load(open(w.spec_path)))
    pickle.dump(info, open(out + ".pkl", "wb"))
    print(L, T, info["kind"], info["name"], "size", np.round(info["size"], 2), "z", round(info["pos"][2], 2), info["joints"], f"{time.time()-t:.0f}s", flush=True)
    e.close()
