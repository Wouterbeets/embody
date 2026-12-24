"""Serial, resumable runner. Usage: python3 -I -B run.py KIT RECEIPT NONCE BLOCKS POLICY[,POLICY...] [--seconds 270] [--knobs JSON]

Every policy sees the same worlds for a given nonce, condition and block. An existing receipt is only continued if source,
kit and arguments match. Each finished block is written with an atomic rename.
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(sys.argv[1])
sys.path[:0] = [KIT + "/public", HERE]
import interaction as I  # noqa: E402

REACHES = 48


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def seed(nonce, condition, block):
    return int.from_bytes(hashlib.sha256(f"{nonce}|{condition}|{block}".encode()).digest()[:7], "big")


def make(name):
    return I.policy(name) if name in I.ARMS else I.reference(name)


def main():
    out, nonce, blocks, names = sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5].split(",")
    options = dict(zip(sys.argv[6::2], sys.argv[7::2]))
    seconds, knobs = float(options.get("--seconds", 270)), json.loads(options.get("--knobs", "{}"))
    head = {"nonce": nonce, "blocks": blocks, "reaches": REACHES, "knobs": knobs, "policies": names, "conditions": list(I.CONDITIONS),
            "python": sys.version.split()[0], "source": {n: sha(f"{HERE}/{n}") for n in ("interaction.py", "run.py")},
            "kit": {n: sha(f"{KIT}/public/{n}") for n in ("prim_arm_fk.py", "prim_bodyview.py", "prim_spec.py")}}
    data = {"head": head, "rows": {}}
    if os.path.exists(out):
        with open(out) as f:
            data = json.load(f)
        if data["head"] != head:
            sys.exit("receipt belongs to another source, kit or plan")
    began, todo = time.time(), []
    for b in range(blocks):
        for c in I.CONDITIONS:
            todo += [(b, c, n) for n in names if f"{c}|{b}|{n}" not in data["rows"]]
    for b, c, n in todo:
        if time.time() - began > seconds:
            break
        data["rows"][f"{c}|{b}|{n}"] = I.block(lambda: make(n), c, seed(nonce, c, b), REACHES, knobs)
        with open(out + ".tmp", "w") as f:
            json.dump(data, f, indent=0, sort_keys=True)
        os.replace(out + ".tmp", out)
    total = blocks * len(I.CONDITIONS) * len(names)
    print(f"{len(data['rows'])} of {total} rows, {time.time() - began:.0f} s this call")


main()
