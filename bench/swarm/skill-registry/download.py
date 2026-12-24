"""Fetch the three skills from the public repository for real and check them: `python download.py [TIMES]`"""
import json
import sys
import tempfile
from pathlib import Path

import install
from picker import cards, misfit

out = {}
for name, card in cards().items():
    if not misfit(card):
        t = [install.fetch(card, Path(tempfile.mkdtemp()), "https") for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 5)]
        assumed = sum(install.TRIP + f["bytes"] / install.RATE for f in card["files"])
        out[name] = {"mb": round(sum(f["bytes"] for f in card["files"]) / 1e6, 2), "seconds": [round(x, 2) for x in t], "assumed_s": round(assumed, 2)}
        print(name, out[name])
(install.HERE / "results/download.json").write_text(json.dumps(out) + "\n")
