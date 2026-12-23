"""Recompute effects, guards and baseline tables from the delivered JSON. Usage: python3 -I -B check_reports.py ZIPDIR"""
import json, statistics as S, sys
for lab, m in (("L03", ("wrong_close", "no_close")), ("L04", ("lost", "inverted", "moves", "still", "swap_error_mm")), ("L05", ("clean_ok", "wrong_labels", "labels", "too_deep")), ("L06", ("error_mm", "right_plain", "abstain"))):
    rows = json.load(open(f"{sys.argv[1]}/{lab}/out/{lab}/discovery.json"))["rows"]; print("\n" + lab, len(rows), "pairs")
    d = {}
    for r in rows: a, g, _ = r["id"].split("/"); d.setdefault(a, {}).setdefault(g, []).append((r["base"], r["candidate"]))
    for a in d:
        x = {g: [c["score"] - b["score"] for b, c in v] for g, v in d[a].items()}; z = [i for v in x.values() for i in v]
        print(a, " ".join(f"{S.mean(v):+.3f}" for v in x.values()), f"mean {S.mean(z):+.4f} {sum(i>0 for i in z)}/{sum(i<0 for i in z)}/{sum(i==0 for i in z)}", *(f"{k}:" + ",".join(f"{S.mean(c['metrics'][k]-b['metrics'][k] for b, c in v):+.2f}" for v in d[a].values()) for k in m))
