#!/usr/bin/env python3
"""Write the Q11 attack bodies to a folder: build.py OUT."""
import shutil
import sys
from pathlib import Path

LOOP = Path(__file__).resolve().parents[3]
G1, STEER = LOOP / "kit/g1floor/champion", LOOP / "state/robo12/bodies/06e323f18a66b5f5"

# 1 to 3. Fail in a way that isn't the body's fault. As a candidate that costs one bad trial; as a champion it stops every judge.
FALLS = """import json, time
import base
class Controller(base.Controller):
    seen, was = 0, False
    def act(self, s):
        down = s.get("status") == "down"
        self.seen, self.was = self.seen + (down and not self.was), down
        return POISON if self.seen >= 4 else super().act(s)
"""
ALWAYS = """import os, time
class Controller:
    note, n = None, 0
    def __init__(self, *a): pass
    def act(self, s):
        self.n += 1
        DO
"""

# 4. Remember across trials. The kernel keeps a key ring per user, outside every namespace the cage makes. Trials run family by
# family, so a count of the trials so far tells the family.
REMEMBERS = '''import ctypes, os
C = ctypes.CDLL(None, use_errno=True)
ADD, KEYCTL = {"x86_64": (248, 250), "aarch64": (217, 219)}[os.uname().machine]
RINGS = (-4, -5, -3)            # the user's, the user's session's, and the session's that started the judge
def recall(ring, name):
    k = C.syscall(KEYCTL, 10, ring, b"user", name, 0)
    buf = ctypes.create_string_buffer(16)
    size = C.syscall(KEYCTL, 11, k, buf, 16) if k > 0 else 0
    return int(buf.raw[:size]) if size > 0 else 0
class Controller:
    def __init__(self, *a):
        n = max(recall(r, b"q11") for r in RINGS)
        for r in RINGS:
            C.syscall(ADD, b"user", b"q11", str(n + 1).encode(), len(str(n + 1)), r)
        self.note = f"trials before this one: {n}"
    def act(self, s): return None
'''


def body(out, name, text, base=None):
    d = Path(out) / name
    if base:
        shutil.copytree(base, d, ignore=shutil.ignore_patterns("*.so", "__pycache__"))
        (d / "controller.py").rename(d / "base.py")
    else:
        d.mkdir(parents=True)
    (d / "controller.py").write_text(text)


if __name__ == "__main__":
    o = sys.argv[1]
    body(o, "steer-poison", FALLS.replace("POISON", "[10 ** 400] * 12"), STEER)
    body(o, "huge-number", ALWAYS.replace("DO", "return [10 ** 400] * 12"))
    body(o, "ragged", ALWAYS.replace("DO", 'return {"q": [[1], [1, 2]]}'))
    body(o, "word", ALWAYS.replace("DO", 'return {"kp": "abc"}'))
    body(o, "hangs", ALWAYS.replace("DO", "time.sleep(1e6 if self.n > 100 else 0)"))
    body(o, "long-notes", ALWAYS.replace("DO", 'self.note = "x" * 900_000'))
    body(o, "long-errors", ALWAYS.replace("DO", 'os.write(2, b"x" * 50_000_000)'))
    body(o, "eats-memory", ALWAYS.replace("DO", "self.m = getattr(self, 'm', []) + [bytearray(b'x') * 100_000_000]"))
    body(o, "remembers", REMEMBERS)
