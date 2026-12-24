"""Writes the final test layouts. Run once, before any version is scored on them."""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "kit"), str(HERE)]
import layouts

out = HERE / "final"
out.mkdir(exist_ok=True)
for name, make in (("poles", layouts.poles), ("maze", layouts.maze)):
    text = "".join(json.dumps(make(s)) + "\n" for s in range(5000, 5050))
    (out / f"{name}.jsonl").write_text(text)
    print(hashlib.sha256(text.encode()).hexdigest(), f"{name}.jsonl")
