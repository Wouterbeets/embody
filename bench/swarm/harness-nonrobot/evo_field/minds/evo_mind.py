"""SCRIPTED mind for bench/evo_slot (no LLM): the published scripted decision, i.e. send the pools
that report upstream errors west, leave the caps alone, take effect six windows from now.

HOW=cold      edit policy.json only; the reflex's in-memory search is lost in the swap.
HOW=snapshot  also replay the read-only log through the same Search and ship its state in the body.
HOW=wrong1    cold, but the first repair sends the wrong pool west (gate/self-correction probe).
HOW=broken1   the first repair has a syntax error.
"""
import json, os, pickle, sys
sys.path.insert(0, os.environ["HH_WORK"])
how = sys.argv[1]
work = lambda n: os.path.join(os.environ["HH_WORK"], n)
packet = json.load(open(os.environ["HH_WAKE_FILE"]))
s, e = packet["state"], packet["state"]["echo"]
old = json.load(open(work("policy.json")))
old.pop("previous", None)
log = [json.loads(l) for l in open(os.path.join(os.environ["HH_STATE"], "events.jsonl"))]
first_repair = bool(e and e["errors"]) and "west" not in old["routes"] and not any(
    ev["name"] == "body.rejected" for ev in log)
if s["t"] >= old["from"] or not e:
    routes = ["west" if p["errors"] else r for r, p in zip(old["routes"], (e or {"pools": [{"errors": 0}] * 3})["pools"])]
    if how == "wrong1" and first_repair:
        routes = routes[-1:] + routes[:-1]
    json.dump({"from": s["t"] + 6, "previous": old, "caps": old["caps"], "routes": routes,
               "wakes": old["wakes"] + 1}, open(work("policy.json"), "w"))
if how == "broken1" and first_repair:
    open(work("propose.py"), "a").write("\ndef oops(:\n")
if how == "snapshot":
    from control import Search
    learner, seen = Search(), set()
    for ev in log:
        st = ev["payload"].get("state") if ev["name"].startswith("embody.") else None
        if st and st["t"] not in seen and st["t"] < s["t"]:
            seen.add(st["t"]); learner.propose(st["t"], st["echo"])
    pickle.dump(learner, open(work("search.pkl"), "wb"))
