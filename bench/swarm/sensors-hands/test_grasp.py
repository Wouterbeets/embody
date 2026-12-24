"""The grasp's promises that need no kitchen.   python test_grasp.py BODY      (BODY: from make_body.py; ../sensors on the path)"""
import copy
import os
import sys

os.environ["GRASP"] = "touch"
import plain_kitchen as K

w = K.PlainKitchen(0, ("tactile",))
p = K.Player(w, sys.argv[1], 0)
import grasp

rung, task = p.body.ctx.modules["task"], K.PlainKitchen.TASK
ids = lambda: [s["id"] for s in rung.pool[task]]
plain = ids()
assert not any(i.startswith("grasp") for i in plain)

state = w.step(None)
bare = {k: v for k, v in state.items() if k != "senses"}
p.body.observe(copy.deepcopy(bare))
assert ids() == plain, "no key: the champion's skills and no others"

felt = dict(bare, senses={"tactile": {"l": [0.0] * 33, "r": [0.0] * 33}})
p.body.observe(copy.deepcopy(felt))
assert ids()[:2] == ["grasp_top", "grasp_top_m"] and ids()[2:] == plain, "an apple is taken from above, the sweeps stay as a fallback"
tall = copy.deepcopy(felt)
tall["task"]["lang"] = "pick the bottle from the counter and place it in the sink"
p.body.observe(tall)
assert ids()[:2] == ["grasp_side", "grasp_side_m"], "a bottle from the side"

rung.choice = rung.pool[task][0]
rung.acting = "grasp_side"
rung.servo.start(rung.pool[task][0], rung.frame or grasp.manip.Frame(0.4, -0.4, 0.95, 0.0), state, rung.ctx.senses.kin)
rung.skill, rung.yaw0, rung.pace, rung.stalled, rung.after = rung.pool[task][0], 0.0, [], False, 0
p.body.observe(copy.deepcopy(bare))
assert ids()[0] == "grasp_side", "cells that die during a grasp do not take the skill away under the hand"
rung.servo.step(copy.deepcopy(bare))
assert rung.servo.cells is None
rung.acting = None
p.body.observe(copy.deepcopy(bare))
assert ids() == plain and (rung.choice is None or rung.choice["id"] in plain), "afterwards the body is the champion's again"

for a in (0.072, 0.05, 0.02, 0.0, -0.03):                   # the fingers' geometry stays inside the joints
    q = grasp.pinch(a)
    assert -0.72 <= q[1] <= 1.05 and 0 <= q[2] <= 1.75 and all(-1.57 <= q[j] <= 0 for j in (3, 5)) and all(-1.75 <= q[j] <= 0 for j in (4, 6)), (a, q)
assert not p.body.errors, p.body.pop_events()
print("ok")
