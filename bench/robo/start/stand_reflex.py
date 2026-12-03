#!/usr/bin/env python3
# when: always
# resident: jsonl
import json
import sys

STAND_CORE

for line in sys.stdin:
    s = json.loads(line)
    print(json.dumps({"u": torques(s)}), flush=True)
