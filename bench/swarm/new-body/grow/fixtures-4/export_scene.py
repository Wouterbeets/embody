"""Freeze one kitchen task into a plain MuJoCo model plus everything a trial needs, so trials never load RoboCasa.
  MUJOCO_GL=egl /home/user/sim/venv/bin/python export_scene.py OUT TASK LAYOUT [LAYOUT ...]
Held-out kitchens are refused."""
import builtins, importlib.util, json, os, re, sys, tempfile, time
from pathlib import Path
import numpy as np
import yaml
yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
KIT = Path(os.environ.get("KITCHEN", "/root/w/kit/kitchen")); E = KIT / "embody"; H = E / "bench/kitchen60/harness/fresh60"
sys.path[:0] = [str(E / "bench/robocasa"), str(H), str(H / "kit")]
import mujoco, world
builtins.IS_FLOOR = lambda n: bool(re.fullmatch(r"floor_(\d+_)?room_main", n))      # as visit_senses.py does for layouts above 10
for name in ("floor", "spawn"):
    src = re.sub(r'(\b\w+) == "floor_room_main"', r"IS_FLOOR(\1)", (H / "kit" / f"{name}.py").read_text())
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location(name, H / "kit" / f"{name}.py"))
    sys.modules[name] = mod; exec(compile(src, name, "exec"), mod.__dict__)
import sim_env
MAKE = world.robosuite.make


def export(task, layout, seed, out):
    assert layout % 6, "held out"
    t0 = time.time()
    make = MAKE
    def only(*a, **k):
        if (k.get("layout_ids"), k.get("style_ids")) != (layout, layout): raise ValueError("substitution refused")
        return make(*a, **k)
    sim_env._ORIG_MAKE = only
    w = sim_env.make_sim_world(task, seed=seed, layout_id=layout, style_id=layout)
    env, m, d = w.env, w.env.sim.model._model, w.env.sim.data._data
    assert (w.layout_id, w.style_id) == (layout, layout)
    M = w.mmap
    meta = dict(task=task, layout=layout, seed=seed, lang=w.lang, spawn_moved=getattr(w, "spawn_moved", None),
                **{k: np.asarray(M[k]).tolist() for k in ("actuator_ids", "qpos_adr", "qvel_adr", "q_min", "q_max", "effort_limit")},
                **{k: int(M[k]) for k in ("pelvis_body_id", "base_qpos_adr", "base_qvel_adr", "l_foot_body", "r_foot_body")},
                l_foot_geoms=sorted(M["l_foot_geoms"]), r_foot_geoms=sorted(M["r_foot_geoms"]), lite=bool(env.lite_physics))
    names = [m.geom(g).name for g in range(m.ngeom)]
    if "Drawer" in task:
        dr = env.drawer; j = m.joint(f"{dr.name}_slidejoint")
        meta.update(joint=int(j.qposadr[0]), full=float(dr.size[1] * 0.55), fixture=dr.name, size=[float(x) for x in dr.size],
                    geoms=[g for g, n in enumerate(names) if n.startswith(dr.name + "_door_handle")], rot=float(dr.rot))
    elif "Faucet" in task:
        s = env.sink; j = m.joint(f"{s.naming_prefix}handle_joint"); b = int(j.bodyid[0])
        meta.update(joint=int(j.qposadr[0]), jid=int(j.id), range=j.range.tolist(), axis=d.xaxis[j.id].tolist(), anchor=d.xanchor[j.id].tolist(), fixture=s.name, rot=float(s.rot),
                    geoms=[g for g in range(m.ngeom) if m.geom_bodyid[g] == b])
        sp = int(m.joint(f"{s.naming_prefix}spout_joint").bodyid[0]); meta["spout"] = [g for g in range(m.ngeom) if m.geom_bodyid[g] == sp]
    elif "Coffee" in task:
        c = env.coffee_machine
        meta.update(geoms=[m.geom(c.naming_prefix + n).id for n in c._start_button_names], fixture=c.name, rot=float(c.rot),
                    eef=int(env.robots[0].eef_site_id["right"]),
                    gripper=[m.geom(n).id for n in env.robots[0].gripper["right"].contact_geoms])
    elif "Microwave" in task:
        mw = getattr(env, "microwave", None) or env.fxtr; pre = mw.naming_prefix; j = m.joint(mw.door_joint_names[0])
        meta.update(joint=int(j.qposadr[0]), jid=int(j.id), range=j.range.tolist(), axis=d.xaxis[j.id].tolist(), anchor=d.xanchor[j.id].tolist(), fixture=mw.name, rot=float(mw.rot),
                    xml=str(getattr(mw, "file", "")), size=[float(x) for x in mw.size],
                    handle=[g for g, n in enumerate(names) if n.startswith(pre) and "handle" in n],
                    start=m.geom(pre + "start_button").id, stop=m.geom(pre + "stop_button").id,
                    eef=int(env.robots[0].eef_site_id["right"]),
                    gripper=[m.geom(n).id for n in env.robots[0].gripper["right"].contact_geoms])
        meta["geoms"] = meta["handle"] if task == "OpenMicrowave" else [meta["start"]]
    r = env.sim.data
    stem = Path(out) / f"{task}-{layout}-{seed}"
    mujoco.mj_saveModel(m, str(stem) + ".mjb")
    np.savez(str(stem) + ".npz", qpos=w._floor_spawn_qpos, qvel=d.qvel, spawn_fwd=w._spawn_fwd)
    Path(str(stem) + ".json").write_text(json.dumps(meta))
    if os.environ.get("SPEC"): Path(os.environ["SPEC"]).write_text(Path(w.spec_path).read_text())
    print(stem.name, "ok", round(time.time() - t0, 1), "s", meta["lang"], "moved", meta["spawn_moved"], "joint", meta.get("joint"), len(meta["geoms"]), m.ngeom, m.nmesh, flush=True)
    env.close()


if __name__ == "__main__":
    out, task = sys.argv[1:3]
    for L in map(int, sys.argv[3:]):
        try: export(task, L, int(os.environ.get("SEED", 777)), out)
        except Exception as e: print(task, L, "FAILED", type(e).__name__, e, flush=True)
