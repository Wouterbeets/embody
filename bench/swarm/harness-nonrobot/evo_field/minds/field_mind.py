"""SCRIPTED mind for bench/field (no LLM). Woken when the trusted rule misses its service bet, it
reads the read-only log, scores both rules over the last 30 ticks and edits config.json."""
import json, os, sys
sys.path.insert(0, os.environ["HH_WORK"])
from field_reflex import Eyes
eyes, last, marks = Eyes(), None, []
for line in open(os.path.join(os.environ["HH_STATE"], "events.jsonl")):
    ev = json.loads(line)
    s = ev["payload"].get("state") if ev["name"].startswith("embody.") else None
    if not s or s.get("subject") != "act":
        continue
    if last is not None and s["shock"] is not None:
        marks.append([last[0] == s["shock"], last[1] == s["shock"]])
    last = eyes.see(s)
recent = marks[-30:]
right = [sum(m[i] for m in recent) for i in (0, 1)]
path = os.path.join(os.environ["HH_WORK"], "config.json")
cfg = json.load(open(path))
if right[1 - cfg["who"]] > right[cfg["who"]]:
    cfg["who"] = 1 - cfg["who"]
    json.dump(cfg, open(path, "w"))
print(json.dumps({"right": right, "who": cfg["who"]}))
