#!/usr/bin/env python3
# when: always
# want: @@SAFEWANT@@
# resident: jsonl
import json
import sys

for line in sys.stdin:
    s = json.loads(line)
    print(json.dumps({"acts": [{"a": "route", "job": s["job"], "impl": "safe"}]}), flush=True)
