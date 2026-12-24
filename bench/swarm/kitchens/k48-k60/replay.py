"""UNSCORED diagnostic: runs the frozen visit.py unchanged and also logs the target fixture's joints every 50 ticks.
Usage: diag.py visit.py <visit.py arguments>"""
import json, os, runpy, sys
from pathlib import Path
E = Path(__file__).resolve().parents[4]; H = E / "bench/kitchen60/harness/fresh60"
os.environ.setdefault("MUJOCO_GL", "egl")
sys.path[:0] = [str(E / "bench/robocasa"), str(H), str(H / "kit")]
import world
orig = world.RoboCasaG1World.step
def step(self):
    s = orig(self)
    if s["tick"] % 50 == 0:
        m, d = self.env.sim.model._model, self.env.sim.data._data
        fx = getattr(self.env, "fxtr", None) or getattr(self.env, "sink", None) or getattr(self.env, "microwave", None)
        pre = getattr(fx, "naming_prefix", "?")
        js = {}
        for j in range(m.njnt):
            n = m.joint(j).name
            if n.startswith(pre):
                js[n[len(pre):]] = [round(float(d.qpos[m.jnt_qposadr[j]]), 3), *[round(float(x), 2) for x in m.jnt_range[j]]]
        with open("private/joints.jsonl", "a") as f: print(json.dumps(dict(tick=s["tick"], fx=pre, ok=s["task"]["success"], j=js)), file=f)
    return s
world.RoboCasaG1World.step = step
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
