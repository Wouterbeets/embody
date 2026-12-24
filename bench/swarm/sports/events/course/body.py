"""One body, five terrains. It recognises the course it stands on, offers the skill for it, and bets on the next mark."""
from pathlib import Path

import mujoco
import numpy as np

import event
from skill import Net

HERE = Path(__file__).parent
SIGNS = {"stair_50_layer_0": "stair", "pole_r1_c1": "pole", "block_collision_00": "maze", "left_wall": "crawl"}
SKILL = {"stair": event.Climber, "slide": event.Slider, "pole": event.Lane, "maze": event.Route, "crawl": event.Tunnel}


def terrain(m):
    names = {m.geom(g).name for g in range(m.ngeom)}
    for sign, name in SIGNS.items():
        if sign in names:
            return name
    return "slide" if mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "slides") >= 0 else "flat"


class Skills:
    def __init__(self, model, data):
        self.where = terrain(model)
        hands = "h1hand" if model.nu > 19 else "h1"
        path = HERE / "policies" / f"{hands}-{self.where}.npz"
        self.net = Net(SKILL[self.where], path if path.exists() else HERE / "policies" / f"h1-{self.where}.npz", model, data)
        self.ev, self.held = self.net.ev, 0
        if self.where in ("stair", "slide"):
            self.ev.v[:] = self.ev.SPEED

    def facts(self):
        e, w = self.ev, self.where
        x, y = e.qpos[0, :2]
        f = {"terrain": w, "speed": round(float(e.com_v[0, 0]), 2), "x": round(float(x), 2), "y": round(float(y), 2)}
        if w == "maze":
            f.update(mark=int(e.stage[0]) + self.held // 50, clear=not bool(e.hit[0]))      # then whole seconds on the last mark
        else:
            f["mark"] = int(x // (0.6 if w == "stair" else 1.0))
        if w == "pole":
            f["clear"] = not bool(e.hit[0])
        if w == "crawl":
            f["up"] = bool(0.5 < e.pz[0] < 1.05 and 0.5 < e.headz[0] < 1.05)
        else:
            f["up"] = bool(e.headz[0] - e.ground(e.qpos[:, 0])[0] > 1.2 and e.upright[0] > 0.6)
        return f

    def propose(self, s):
        w, nxt = s["terrain"], {"mark": s["mark"] + 1, "up": True}
        slow = s["speed"] < 0.5
        if w == "maze" and s["mark"] >= 4:
            return {"stand": {"act": w, "within": 120 if s["mark"] == 4 else 60, "want": 1, "expect": nxt}}
        if w == "maze":
            return {f"corridor {s['mark']}": {"act": w, "within": 220, "want": 1, "expect": dict(nxt, clear=True)}}
        if w == "crawl" and not s["up"]:
            return {"fold": {"act": w, "within": 90, "want": 1, "expect": {"up": True}}}
        if w == "pole":
            nxt["clear"] = True
        return {f"{w} {'start' if slow else 'on'}": {"act": w, "within": 120 if slow else 90, "want": 1, "expect": nxt}}

    def act(self, command):
        return self.net.act()

    def after(self):
        self.net.after()
        if self.where == "maze":
            on = self.ev.stage[0] == 4 and np.hypot(*(self.ev.at[0] - event.GOALS[4])) < 0.4
            self.held = self.held + 1 if on else 0
