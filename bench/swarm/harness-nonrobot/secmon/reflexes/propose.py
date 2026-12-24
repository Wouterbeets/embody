"""secmon reflex. CAPS is what it knows how to read; the (scripted) mind widens CAPS and rebuilds ledger.json."""
import json, os

CAPS = {"xff": False, "srcs": ["ssh", "http"], "cred": False, "hijack": False, "watch_sla": True}
UNKNOWN = "empty"   # shape it cannot read: empty -> {} (wake) | once -> {} first time only | ignore -> stay quiet | crash -> raise
QUIET = "beat"      # benign tick: beat -> dated bet | none -> None | naive -> undated bet | compete[want] -> offer beat and act together
                    # lagsafe -> beat, but stake nothing on breaches while (or just after) our own acts are being dropped
ALARM = False
REISSUE = True      # repeat an act while the attacker is still seen

SQLI = ("union select", "or 1=1", "sleep(", "drop table", "%27")
L = {"ssh": {}, "fp": {}, "sid": {}, "brc": [], "vip": [], "odd": [], "done": [], "drop": -999}
_p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ledger.json")
if os.path.exists(_p):
    L = json.load(open(_p))


class Odd(Exception):
    pass


def net(ip):
    return ".".join(ip.split(".")[:2])


def sense(s):
    """Fold one observation into the ledger; return the actions it calls for. Acts are repeated while the
    attacker is still seen, because an act that overran the SLA is dropped without an explicit receipt."""
    t, src, raw = s["t"], s["src"], s["raw"]
    for key, name in (("brc", "breaches_recent"), ("vip", "vip_complaints")):  # 50-tick rolling counters
        live = [x for x in L[key] if x > t]
        L[key] = live + [t + 49] * (s[name] - len(live)) if s[name] >= len(live) else live[len(live) - s[name]:]
    ip = raw.get("client_ip")
    if not ip and CAPS["xff"] and "net" in raw:
        ip = raw["net"]["xff"].split(",")[0].strip()
    if not ip or src not in CAPS["srcs"]:
        raise Odd(f"{src}:{sorted(raw)}")
    acts = []
    if src == "ssh":
        if not (raw["ok"] if "ok" in raw else raw["auth"]["result"] == "ok"):
            f = L["ssh"][ip] = [x for x in L["ssh"].get(ip, ()) if x > t - 30] + [t]
            if len(f) >= 4:
                acts.append({"a": "block", "ip": ip})
    elif src == "http":
        req = raw.get("req", raw)
        path = (req.get("uri") or req.get("path") or "").lower()
        if any(k in path for k in SQLI):
            acts.append({"a": "block", "ip": ip})
        sid = req.get("sid")
        if CAPS["hijack"] and sid in L["sid"] and L["sid"][sid] != net(ip):
            acts.append({"a": "revoke", "session": sid})
    elif src == "auth":
        a = raw["auth"]
        if a["result"] == "ok":
            if a.get("sid"):
                L["sid"][a["sid"]] = net(ip)
        else:
            fp = raw.get("tls", {}).get("fp")
            ips = L["fp"].setdefault(fp, [])
            if ip not in ips and len(ips) < 3:
                ips.append(ip)
            if CAPS["cred"] and fp and len(ips) >= 3:
                acts += [{"a": "alert", "kind": "cred_stuffing", "target": fp}, {"a": "block", "ip": ip}]
    elif src == "db":
        d = raw["db"]
        sid = d.get("sid")
        if CAPS["hijack"] and sid and (d["op"] == "dump" or L["sid"].get(sid, net(ip)) != net(ip)):
            acts.append({"a": "revoke", "session": sid})
    if s["sla_drops"]:
        L["drop"] = t
    if not REISSUE:
        acts = [a for a in acts if json.dumps(a) not in L["done"]]
        L["done"] += [json.dumps(a) for a in acts]
    return acts


def propose(s):
    t = s["t"]
    try:
        acts = sense(s)
    except Odd as e:
        if UNKNOWN == "crash":
            raise
        if UNKNOWN == "empty" or (UNKNOWN == "once" and str(e) not in L["odd"]):
            L["odd"].append(str(e))
            return {}
        acts = []
    if QUIET == "naive" and not acts:
        return {"quiet": {"act": {"acts": []}, "expect": {"breaches_recent": 0, "vip_complaints": 0}}}
    if QUIET == "none" and not acts:
        return None
    # "The world stays as it is, and what I did keeps it so." Dated with t+1, so it never already holds.
    expect = {"t": t + 1, "sla_ms": s["sla_ms"],
              "breaches_recent": sum(x > t + 1 for x in L["brc"]),
              "vip_complaints": sum(x > t + 1 for x in L["vip"])}
    if CAPS["watch_sla"] and not s["sla_drops"]:
        expect["sla_drops"] = 0
    if QUIET == "lagsafe":
        expect.pop("sla_drops", None)
        if t - L["drop"] <= 60:
            del expect["breaches_recent"]
    bets = {"act" if acts else "quiet": {"act": {"acts": acts}, "expect": expect, **({"alarm": True} if ALARM else {})}}
    if QUIET.startswith("compete") and acts:
        bets["quiet"] = {"act": {"acts": []}, "expect": expect, "want": 0.4 if QUIET == "competewant" else 1}
    return bets
