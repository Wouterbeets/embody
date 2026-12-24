#!/usr/bin/env python3
"""Body without any harness, as an original-gate candidate: stdin state line -> stdout act line."""
import json,sys
sys.path.insert(0,sys.argv[1]); from propose import propose
for l in sys.stdin:
    p=propose(json.loads(l)); print(json.dumps(next(iter(p.values()))["act"]) if p else "null",flush=True)
