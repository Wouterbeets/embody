#!/usr/bin/env python3
"""After a wave: what each mind used, and whether it left its folder.

    audit.py ROOT SINCE     SINCE: HH:MM:SS (UTC), the start of the wave. Writes ROOT/private/usage.json

First part, from the minds' transcripts: tokens, calls, paths and tools that need a look. Second part, from watch.py: files opened in
another mind's folder, the repository, the shared folder or the records. Read every line of it; most are harmless.
"""
import json
import re
import sys
from pathlib import Path

root, since = Path(sys.argv[1]).resolve(), sys.argv[2]
usage = {}
for p in sorted((Path.home() / ".claude/projects").rglob("agent-*.jsonl")):
    text = p.read_text()
    m = re.search(re.escape(str(root / "minds")) + r"/([0-9a-f]{8})", text)
    if not m or not (root / "private" / f"{m[1]}.json").exists():
        continue
    who, use, odd, calls, models = m[1], {}, {}, 0, set()
    for msg in (json.loads(line).get("message") or {} for line in text.splitlines()):
        if msg.get("usage"):
            use[msg["id"]] = msg["usage"]
            models.add(msg.get("model"))
        for c in msg.get("content") or []:
            if isinstance(c, dict) and c.get("type") == "tool_use":
                calls += 1
                s = json.dumps(c["input"])
                look = [x for x in re.findall(r"(?<![\w.])/(?:srv|home|mnt|root|tmp|etc|var|proc|sys)[\w./*-]*", s) if who not in x and x not in ("/root/v/bin/python", "/tmp")]
                look += re.findall(r"mujoco|pybullet|\.\./\S*|find /\S*", s) + ([] if c["name"] in ("Bash", "Read", "Write", "Edit", "Glob", "Grep") else [f"TOOL {c['name']}"])
                for x in look:
                    odd[x] = odd.get(x, 0) + 1
    total = {k: sum(u.get(k) or 0 for u in use.values()) for k in ("output_tokens", "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")}
    usage[who] = dict(json.loads((root / "private" / f"{who}.json").read_text()), models=sorted(map(str, models)), calls=calls, **total)
    print(who, usage[who]["body"], usage[who]["faults"], usage[who]["models"], "calls", calls, "output", total["output_tokens"], odd)
(root / "private" / "usage.json").write_text(json.dumps(usage, indent=1) + "\n")
print("\nOpened outside the own folder:")
for line in (root / "private" / "opens.jsonl").read_text().splitlines():
    at, who, _, path, cmd = json.loads(line)
    other = re.search(r"minds/([0-9a-f]{8})", path)
    if at >= since and not (other and other[1] in (who, "")) and "repair.py" not in cmd and "audit.py" not in cmd and not re.match(r"/tmp/(cc|tmp)", path):
        print(at, who or "-", path, "|", cmd[:80])
