"""Put numbers found by the search into a body: export.py SEARCH.json|grown BODY_DIR"""
import shutil
import sys
from pathlib import Path

import fast

p, body = fast.P0 if sys.argv[1] == "grown" else fast.load(sys.argv[1]), Path(sys.argv[2])
rows = [f"  [{n}] = {float(v)!r}," for n, v in zip(fast.NAMES, p)]
(body / "gait.h").write_text("/* Written by tools/export.py. What each number does is in think.h. */\nstatic const double GAIT[NP] = {\n" + "\n".join(rows) + "\n};\n")
for f in ("think.h", "foresee.h", "hear.h", "wbc.h"):
    shutil.copy2(fast.HERE / f, body / f)
