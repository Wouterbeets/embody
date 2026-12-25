"""Plugs in what others grew. A part that is missing leaves its place empty; a part that is present but broken fails loudly.

getup.py  class GetUp(): tick(state) -> command, done(state)          walk.py  class Walk(): tick(state, vel) -> command
getup_b.py, if there, is another network for the same: it takes over from one that does not get up, see nav.Recover.
Either may offer reset(). Files sit beside this one, weights with them.
"""
import importlib
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name, cls):
    if not (HERE / f"{name}.py").exists():
        return None
    was, os.environ["G1_SPEC"] = os.environ.get("G1_SPEC"), str(HERE / "spec.json")     # policies want the poses and gains they were trained with
    try:
        return getattr(importlib.import_module(name), cls)()
    finally:
        os.environ.pop("G1_SPEC") if was is None else os.environ.update(G1_SPEC=was)


def build(ctx):
    for name, cls in (("getup", "GetUp"), ("getup_b", "GetUp"), ("walk", "Walk")):
        ctx.parts.setdefault(name, None)
        if ctx.parts[name] is None:
            ctx.parts[name] = load(name, cls)
    import nav
    mods = {"room": nav.Room(), "recover": nav.Recover(ctx), "nav": nav.Navigator(ctx)}
    if (HERE / "tasks.py").exists():
        import tasks
        import works
        mods = {"room": mods["room"], "eye": eye_part(), **{k: mods[k] for k in ("recover", "nav")}, "tasks": tasks.Tasks(ctx), "works": works.Works(ctx)}
    return mods


def eye_part():
    """The grown eye if its weights are here. EYE=stand-in keeps the plain tracker, which benches feed with places instead of pictures."""
    if (HERE / "eye.npz").exists() and os.environ.get("EYE") != "stand-in":
        import sight
        return sight.Sight(threaded=os.environ.get("EYE") != "in-step")
    import eye
    return eye.Eye()
