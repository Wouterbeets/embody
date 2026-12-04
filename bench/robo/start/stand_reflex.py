#!/usr/bin/env python3
# when: always
# want: 0.1
# resident: jsonl
import json
import sys

STAND_CORE

for line in sys.stdin:
    s = json.loads(line)
    out = {"u": torques(s)}
    if s.get("status") == "ok":
        out["expect"] = "status=ok"
    elif s.get("state") == "OK":
        out["expect"] = "state=OK"
    print(json.dumps(out), flush=True)
