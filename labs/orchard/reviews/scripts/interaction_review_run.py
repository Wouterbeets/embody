"""Reviewer's serial, resumable runner for the interaction test. Imports the delivered interaction.py unchanged.

Usage: python3 -I -B interaction_review_run.py KIT INTERACTION_DIR RECEIPT NONCE BLOCKS POLICY[,POLICY...] [KNOBS_JSON] [SECONDS]
Seeds, blocks and reaches follow the delivered run.py, so a delivered nonce reproduces the delivered worlds.
Extra policies, all built from delivered classes:
  <early|late> doubt only   arrival clock's TIME, fused clock's own uncertainty: is the gain a better time or a better weight?
  <early|late> time only    fused clock's TIME, arrival clock's fixed 30 ms uncertainty
  <early|late> sd<ms>       arrival clock with another assumed timing error (30 ms was tuned for the early control only)
"""
import hashlib
import json
import os
import sys
import time

KIT, SRC, OUT, NONCE, BLOCKS, NAMES = sys.argv[1:7]
KNOBS = json.loads(sys.argv[7]) if len(sys.argv) > 7 else {}
SECONDS = float(sys.argv[8]) if len(sys.argv) > 8 else 270
sys.path[:0] = [os.path.abspath(KIT) + "/public", os.path.abspath(SRC)]
import interaction as I  # noqa: E402


class DoubtOnly(I.FusedClock):
    def when(self, m, *rest):
        _, _, sd, _ = super().when(m, *rest)
        return self.base(m), self.base(m), sd, sd


class TimeOnly(I.FusedClock):
    def when(self, m, *rest):
        t, _, _, _ = super().when(m, *rest)
        return t, t, self.doubt, self.doubt


def make(name):
    if name in I.ARMS:
        return I.policy(name)
    look, clock = name.split(" ", 1)
    where = {"early": I.EarlyLook, "late": I.LateLook}[look]
    if clock == "doubt only":
        return I.Policy(where, DoubtOnly)
    if clock == "time only":
        return I.Policy(where, TimeOnly)
    if clock.startswith("sd"):
        return I.Policy(where, type("Sd", (I.ArrivalClock,), {"doubt": float(clock[2:]) / 1000}))
    return I.reference(name)


def seed(condition, block):
    return int.from_bytes(hashlib.sha256(f"{NONCE}|{condition}|{block}".encode()).digest()[:7], "big")


head = {"nonce": NONCE, "blocks": int(BLOCKS), "reaches": 48, "knobs": KNOBS, "policies": NAMES.split(","), "conditions": list(I.CONDITIONS),
        "interaction_sha256": hashlib.sha256(open(I.__file__, "rb").read()).hexdigest()}
data = {"head": head, "rows": {}}
if os.path.exists(OUT):
    data = json.load(open(OUT))
    if data["head"] != head:
        sys.exit("receipt belongs to another plan")
began = time.time()
for b in range(int(BLOCKS)):
    for c in I.CONDITIONS:
        for n in head["policies"]:
            key = f"{c}|{b}|{n}"
            if key in data["rows"] or time.time() - began > SECONDS:
                continue
            data["rows"][key] = I.block(lambda: make(n), c, seed(c, b), 48, KNOBS)
            with open(OUT + ".tmp", "w") as f:
                json.dump(data, f, indent=0, sort_keys=True)
            os.replace(OUT + ".tmp", OUT)
print(f"{len(data['rows'])} of {int(BLOCKS) * len(I.CONDITIONS) * len(head['policies'])} rows, {time.time() - began:.0f} s")
