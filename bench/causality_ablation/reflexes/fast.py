#!/usr/bin/env python3
# when: format=@@FMT@@@@WHEN@@
# want: @@WANT@@
# fallback: safe
# resident: jsonl
import json
import sys

for line in sys.stdin:
    s = json.loads(line)
    job = s["job"]
    print(json.dumps({"acts": [{"a": "route", "job": job, "impl": "fast"}],
                      "expect": {"guards": [f"rc.{job}!=0"], "@@MODE@@": @@AT@@}}), flush=True)
