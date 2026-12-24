#!/usr/bin/env python3
"""Scripted minds, one per world, so that runs repeat exactly.

A mind writes the best reflex we could think of that the version's own kernel can express. It looks for
each per-bet feature in the kernel source. Where a feature is missing it uses the best workaround.
"""
import json
import os
import random
import time
from pathlib import Path

work = Path(os.environ["HH_WORK"])
wake = json.loads(Path(os.environ["HH_WAKE_FILE"]).read_text())
name, seed = os.environ["WORLD"], os.environ.get("SEED", "0")
kernel = (work / "embody.py").read_text()
RANGE, HOLD, STEER = "'min'" in kernel, "'hold'" in kernel, "'steer'" in kernel
old = (work / "propose.py").read_text()
write = (work / "propose.py").write_text


def room_both():
    write('''
def propose(s):
    t = s["temp"]
    if t == 20: return None
    up = t < 20
    e = {"temp": t + 1 if up else t - 1}
    return {"normal": {"act": "heat" if up else "cool", "expect": e},
            "flipped": {"act": "cool" if up else "heat", "expect": e}}
''')


def room_clumsy():
    """Knows one wiring at a time and has to be woken for each flip. Half its edits are bad."""
    flipped = "FLIPPED = True" in old
    if wake["reason"] == "miss" and "FLIPPED" in old and not wake.get("rejected"):
        flipped = not flipped
    tries = Path(os.environ["HH_HISTORY"]) / "tries"
    k = int(tries.read_text()) if tries.exists() else 0
    tries.write_text(str(k + 1))
    rng = random.Random(f"{seed}/{k}")
    bad = rng.choice(["syntax", "crash", "gap", "wrong"]) if rng.random() < 0.5 else ""
    if bad == "wrong":
        flipped = not flipped
    guard = {"crash": '    if t < 18: return None["cold"]', "gap": "    if t < 19: return {}"}.get(bad, "")
    write(f'''FLIPPED = {flipped}  # edit {k} {bad}
def propose(s):
    t = s["temp"]
{guard}
    if t == 20: return None
    up = t < 20
    return {{"go": {{"act": "heat" if up != FLIPPED else "cool", "expect": {{"temp": t + 1 if up else t - 1}}}}}}
{"def (" if bad == "syntax" else ""}
''')


def arms(*names):
    bets = ", ".join(f'"{a}": {{"act": "{a}", "expect": {{"n": s["n"] + 1}}}}' for a in names)
    write(f"def propose(s): return {{{bets}}}\n")


def fog():
    flipped = "FLIPPED = True" in old
    if wake["reason"] == "miss":
        flipped = not flipped
    # A noisy float can't be predicted exactly, so without ranges the only sure bet is the step counter
    expect = '{"temp": {"min": t + 0.3} if up else {"max": t - 0.3}}' if RANGE else '{"step": s["step"] + 1}'
    write(f'''FLIPPED = {flipped}
def propose(s):
    t = s["temp"]
    if abs(t - 20) < 0.6: return None
    up = t < 20
    return {{"go": {{"act": "heat" if up != FLIPPED else "cool", "expect": {expect}}}}}
''')


def tank():
    pump = "B" if wake["reason"] == "miss" else "A"
    if STEER:
        bet = f'{{"act": "{pump}", "expect": {{"full": True}}, "within": 9, "steer": True}}'
    else:  # one action per bet, so the pump only stays on with one-step bets
        bet = f'{{"act": "{pump}", "expect": {{"step": s["step"] + 1}}}}'
    write(f'''def propose(s):
    if s["full"]: return {{"empty": {{"act": "{pump}", "expect": {{"full": False}}}}}}
    return {{"fill{pump}": {bet}}}
''')


def balance():
    # Without `hold` a bet on `upright` is skipped. A bet that can't come true still gets the action sent.
    expect = '{"upright": True}, "hold": True' if HOLD else '{"upright": "whatever happens"}'
    write(f'''def propose(s):
    f = 40 * s["th"] + 8 * s["thd"] + 1.0 * s["x"] + 2.0 * s["xd"]
    return {{"balance": {{"act": max(-10, min(10, f)), "expect": {expect}}}}}
''')


def clock():
    time.sleep(1.0)
    flip = ["b"] if wake["reason"] == "miss" else []
    write(f'''FLIPPED = {flip}
def propose(s):
    if s["level"] >= 20: return None
    act = "down" if s["subject"] in FLIPPED else "up"
    return {{s["subject"]: {{"act": act, "expect": {{"n": s["n"] + 1}}}}}}
''')


{"room": room_both, "room-fast": room_both, "room-clumsy": room_clumsy, "slip": lambda: arms("a"),
 "odds": lambda: arms("a", "b"), "cliff": lambda: arms("slow" if wake["reason"] == "miss" else "fast"),
 "fog": fog, "tank": tank, "balance": balance, "clock": clock}[name]()
