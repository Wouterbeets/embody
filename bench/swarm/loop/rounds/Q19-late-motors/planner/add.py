"""Give a copy of the planner the part that measures its delay: add.py DIR   (a body or Q22's tools; run it once)

Copies hear.h and hooks it into think.h in six places. It only listens unless MEASURE = 1. With MEASURE = 0 the walker stays the same to the last digit.
Every place is matched by its text, so a think.h that has moved on either takes the part or says what is missing.
"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDITS = [
    ('#include "foresee.h"\n', '#include "foresee.h"\n#include "hear.h"\n'),
    ("double u[12]; Said said;", "double u[12]; Said said; Hear ear;"),
    ("wbc_forget(); think_reset(b);", "wbc_forget(); think_reset(b); hear_init(&b->ear, p[AGE], p[TAU]);"),
    ("b->said.t++; }", "b->said.t++; spoke(&b->ear, NULL); }"),
    ("  think_slip(b, s_->c, O_ + 10);\n",
     "  think_slip(b, s_->c, O_ + 10);\n  hear(&b->ear, s_->q, s_->c);\n"
     "  if (P_[MEASURE] == 1) { b->p[AGE] = b->ear.age; b->p[TAU] = b->ear.tau; }          /* 1: predict over the measured delay, not over a guess */\n"),
    ("say(&b->said, u, fmax(0, b->p[TAU]), b->p[FORCE]);", "say(&b->said, u, fmax(0, b->p[TAU]), b->p[FORCE]); spoke(&b->ear, u);"),
]


def add(d):
    d = Path(d)
    f = d / "think.h"
    s = f.read_text()
    for a, b in EDITS:
        if s.count(a) != 1:
            sys.exit(f"{f}: found {s.count(a)} times instead of once: {a!r}")
        s = s.replace(a, b)
    f.write_text(s)
    shutil.copy2(HERE / "hear.h", d / "hear.h")
    for name in ("fast.py", "export.py"):                          # the lists of files that belong to the body
        p = d / name
        if p.exists():
            p.write_text(p.read_text().replace('"foresee.h", ', '"foresee.h", "hear.h", '))


if __name__ == "__main__":
    add(sys.argv[1])
