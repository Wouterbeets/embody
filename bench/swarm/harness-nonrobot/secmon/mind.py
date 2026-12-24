#!/usr/bin/env python3
"""SCRIPTED mind (no LLM). Reads only the wake packet and the visible event log.

--policy eager     installs every detector for a source as soon as that source is seen (upper bound: it carries my prior)
--policy evidence  installs parsers when a shape is seen, but a detector only once a breach event has named that attack kind
--delay S          sleep first, standing in for thinking time
--no-ledger        do not rebuild the reflex's memory from the log
"""
import argparse, importlib, json, os, re, sys, time
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--policy", default="evidence")
p.add_argument("--delay", type=float, default=0)
p.add_argument("--no-ledger", action="store_true")
a = p.parse_args()
sys.stdin.read()
time.sleep(a.delay)
wake = json.loads(Path(os.environ["HH_WAKE_FILE"]).read_text())
work = Path(os.environ["HH_WORK"])
log = []
for line in (Path(os.environ["HH_STATE"]) / "events.jsonl").open():
    e = json.loads(line)
    if e["name"] in ("embody.step", "embody.wake"):
        log.append(e["payload"]["state"])
src = (work / "propose.py").read_text()
caps = eval(re.search(r"^CAPS = (.*)$", src, re.M).group(1))
old = json.dumps(caps)
kinds = set()
for s in log + [wake["state"]]:
    caps["xff"] = caps["xff"] or "net" in s["raw"]
    if s["src"] not in caps["srcs"]:
        caps["srcs"].append(s["src"])
    kinds |= {e["payload"]["kind"] for e in s.get("events", []) if e["name"] == "breach"}
if a.policy == "eager" and "auth" in caps["srcs"]:
    kinds |= {"cred_stuffing", "session_hijack"}
caps["cred"] = caps["cred"] or "cred_stuffing" in kinds
caps["hijack"] = caps["hijack"] or "session_hijack" in kinds
if wake["state"]["sla_drops"]:
    caps["watch_sla"] = False   # no edit to propose.py can buy back harness latency: stop betting on it
if json.dumps(caps) == old:
    print("nothing to learn; body left unchanged")
    sys.exit(0)
(work / "propose.py").write_text(re.sub(r"^CAPS = .*$", lambda _: "CAPS = " + repr(caps), src, count=1, flags=re.M))
if not a.no_ledger:   # replay the log through the new eyes
    (work / "ledger.json").unlink(missing_ok=True)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(work))
    mod = importlib.import_module("propose")
    for s in log:
        try:
            mod.sense(s)
        except mod.Odd:
            pass
    (work / "ledger.json").write_text(json.dumps(mod.L))
print("installed", caps)
