"""Plugs in what others grew. A part that is missing leaves its place empty; a part that is present but broken fails loudly.

getup.py  class GetUp(): tick(state) -> command, done(state)          walk.py  class Walk(): tick(state, vel) -> command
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
    for name, cls in (("getup", "GetUp"), ("walk", "Walk"), ("precise", "Precise")):
        ctx.parts.setdefault(name, None)
        if ctx.parts[name] is None:
            ctx.parts[name] = load(name, cls)
    import nav
    mods = {"room": nav.Room(), "recover": nav.Recover(ctx), "nav": nav.Navigator(ctx)}
    if (HERE / "tasks.py").exists():
        import eye
        import tasks
        mods = {"room": mods["room"], "eye": eye.Eye(), **{k: mods[k] for k in ("recover", "nav")}, "tasks": tasks.Tasks(ctx)}
    return mods
