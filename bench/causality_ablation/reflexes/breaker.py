#!/usr/bin/env python3
# sense: always
# resident: jsonl
import json
import sys

sys.path.insert(0, "@@BENCH@@")
from cb import Breaker

cb = Breaker(**json.loads('@@CB@@'))
for line in sys.stdin:
    s = json.loads(line)
    cb.observe(s)
    route = cb.route(s["format"], s["job"], s["tick"])
    print(json.dumps({"cb_fast": 1 if route == "fast" else 0}), flush=True)
