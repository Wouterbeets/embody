#!/usr/bin/env python3
"""Copy the shared state into this folder's state/, for the repository: LOOP_HOME=... python3 mirror.py

Raw logs and single trials stay behind, and so do the judge's own remarks on a trial: they would tell the next builder what an exam holds.
Of a body's error only the kind goes along. The rest is the body's own words, and it may have said what it met.
"""
import json
import shutil
from pathlib import Path

import loop

SKIP = {"logs", "trials"}


def public(t):
    t = {k: v for k, v in t.items() if k != "judge"}
    return dict(t, error=t["error"].split(":")[0]) if "body_error" in t else t


def mirror(src, dst):
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if not p.is_file() or SKIP & set(rel.parts[:-1]) or any(x.startswith(".") for x in rel.parts):
            continue
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if p.name in ("champion.json", "candidate.json", "first.json"):
            out.write_text(json.dumps([public(t) for t in json.loads(p.read_text())], indent=1))
        elif not out.exists() or out.read_bytes() != p.read_bytes():
            shutil.copyfile(p, out)


if __name__ == "__main__":
    mirror(loop.HOME, loop.HERE / "state")
