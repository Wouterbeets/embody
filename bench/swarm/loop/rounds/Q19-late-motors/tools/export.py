"""Put numbers found by the search into a body: export.py SEARCH.json BODY_DIR (or 'champion' for the old numbers)."""
import json
import shutil
import sys
from pathlib import Path

import fast
from names import NAMES

p = fast.P0.tolist() if sys.argv[1] == "champion" else json.load(open(sys.argv[1]))["p"]
p += [0.] * (fast.NP - len(p))
body = Path(sys.argv[2])
rows = [f"  [{i}] = {v:.17g},".ljust(34) + f"/* {NAMES[i]} */" for i, v in enumerate(p) if v]
(body / "gait.h").write_text("/* Written by tools/export.py: every number that isn't zero, with its name in tools/names.py. How far each may move is in results/ranges.json.\n"
                             "   Keep all digits: rounded to six, a trial with delays goes another way. */\n"
                             "static const double GAIT[NP] = {\n" + "\n".join(rows) + "\n};\n")
for f in ("walk.h", "walk.c"):
    shutil.copy2(fast.HERE / f, body / f)
