#!/usr/bin/env python3
"""Practice trials for the controller in body/: status | check | run CASE:SEED ... | next"""
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
req = urllib.request.Request("http://127.0.0.1:8625/", json.dumps({"who": HERE.name, "do": sys.argv[1:] or ["status"]}).encode())
try:
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=1500) as r:
        for line in r:
            print(line.decode().rstrip(), flush=True)
except urllib.error.URLError as err:
    raise SystemExit(f"practice server: {err}")
