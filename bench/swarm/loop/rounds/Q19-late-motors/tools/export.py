"""Put numbers found by the search into a body: export.py SEARCH.json BODY_DIR (or 'champion' for the old numbers)."""
import json
import shutil
import sys
from pathlib import Path

import fast

p = fast.P0.tolist() if sys.argv[1] == "champion" else json.load(open(sys.argv[1]))["p"]
p += [0.] * (fast.NP - len(p))
body = Path(sys.argv[2])
rows = [", ".join(f"{v:.17g}" for v in p[i:i + 10]) for i in range(0, len(p), 10)]
(body / "gait.h").write_text("/* Written by tools/export.py. The order is that of walk.h: 48 gait numbers, steering, turning, torque tables, changes while turning, changes with the delay, predictor. */\n"
                             "static const double GAIT[NP] = {\n  " + ",\n  ".join(rows) + "};\n")
for f in ("walk.h", "walk.c"):
    shutil.copy2(fast.HERE / f, body / f)
