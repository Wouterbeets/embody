"""Pool every with/without-touch pair the fine-motor folder has published. Same body, same seeds, one JSON each."""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent / "fine-motor"


def load(path):
    try:
        d = json.loads(path.read_text())
    except (ValueError, UnicodeDecodeError):
        return None
    return d if isinstance(d, dict) and "success_pct" in d else None


def rows(d):
    for key in ("results", "rows", "episodes_list", "runs", "per_seed"):
        if isinstance(d.get(key), list) and d[key] and isinstance(d[key][0], dict):
            return {r["seed"]: bool(r["success"]) for r in d[key]}
    return None


def main():
    groups = defaultdict(list)
    for path in sorted(ROOT.rglob("*.json")):
        if "touch" not in path.name:
            continue
        plain = path.with_name(re.sub(r"--?touch|touch-", "", path.name))
        a, b = (load(plain) if plain != path and plain.exists() else None), load(path)
        if not a or not b or a["body_sha256"] != b["body_sha256"] or a["episodes"] != b["episodes"]:
            print("no partner:", path.relative_to(ROOT), file=sys.stderr)
            continue
        name = path.name
        hidden = "covered" in name
        blur = re.search(r"blur-?(\d+)|x(\d+)", name)
        kind = "hidden or blurred" if hidden or blur else ("exact" if "exact" in name else "camera")
        groups[kind].append((str(path.relative_to(ROOT)), a, b))
    for kind, pairs in groups.items():
        n = off = on = only_on = only_off = paired = 0
        for name, a, b in pairs:
            n += a["episodes"]
            off += round(a["success_pct"] * a["episodes"] / 100)
            on += round(b["success_pct"] * b["episodes"] / 100)
            ra, rb = rows(a), rows(b)
            if ra and rb and ra.keys() == rb.keys():
                paired += len(ra)
                only_on += sum(rb[s] and not ra[s] for s in ra)
                only_off += sum(ra[s] and not rb[s] for s in ra)
            if kind == "hidden or blurred":
                print(f"  {name:62s} off {a['success_pct']:5.1f} on {b['success_pct']:5.1f} of {a['episodes']}")
        d = (only_on - only_off) / max(paired, 1)
        se = np.sqrt(max((only_on + only_off) / max(paired, 1) - d * d, 0) / max(paired, 1))
        print(f"{kind}: {len(pairs)} pairs, {n} episodes, off {off}, on {on}; seed by seed on {paired}: "
              f"only touch won {only_on}, only no touch won {only_off}, gain {100*d:+.2f} points, "
              f"95% [{100*(d-1.96*se):+.2f}, {100*(d+1.96*se):+.2f}]")


if __name__ == "__main__":
    main()
