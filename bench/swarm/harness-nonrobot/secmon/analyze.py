#!/usr/bin/env python3
"""Print paired tables from results/*.json (bootstrap 95% CI over seeds)."""
import glob, json, os, random, statistics as st, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
load = lambda n: {r["seed"]: r for r in json.load(open(f"{R}/{n}.json"))["rows"]}
def ci(v):
    rng = random.Random(0); b = sorted(st.mean(rng.choices(v, k=len(v))) for _ in range(4000))
    return f"{st.mean(v):.0f} [{b[100]:.0f},{b[3900]:.0f}]"
med = lambda v: round(st.median(v)) if v else None
for f in sorted(glob.glob(R + "/*_*.json")):
    n = os.path.basename(f)[:-5]
    if n.startswith("builtin"): continue
    d = load(n); base = "builtin_long_" if n.startswith("long") else "builtin_"
    o, nv = load(base + "oracle"), load(base + "epoch1_naive"); r = [d[s] for s in d]
    lag = [[x["first_wake_lag"][e] for x in r if x["first_wake_lag"][e] is not None] for e in range(4)]
    print(f"{n}: n={len(r)} score {ci([x['score'] for x in r])} = {100*sum(x['score'] for x in r)/sum(o[s]['score'] for s in d):.0f}% oracle; "
          f"vs oracle {ci([d[s]['score']-o[s]['score'] for s in d])}; beats naive {sum(d[s]['score']>nv[s]['score'] for s in d)}/{len(d)}; f1 {st.mean(x['f1'] for x in r):.3f} min_score {min(x['score'] for x in r):.0f}\n"
          f"    ep_score {[round(st.mean(x['ep_score'][e] for x in r)) for e in range(4)]} sla/ep {[round(st.mean(x['ep_sla_misses'][e] for x in r),1) for e in range(4)]} wakes/ep {[round(st.mean(x['wakes_by_epoch'][e] for x in r),1) for e in range(4)]} "
          f"first-wake lag med/max {[(med(l), max(l), len(l)) if l else None for l in lag]} mind {st.mean(x['mind_calls'] for x in r):.1f} promo {st.mean(x['promotions'] for x in r):.1f}\n"
          f"    lat p50 {med([x['lat_p50'] for x in r])} p99 {med([x['lat_p99'] for x in r])} (max {max(x['lat_p99'] for x in r)}) ep4 {med([x['ep4_lat_p50'] for x in r])}/{med([x['ep4_lat_p99'] for x in r])} us quarters {[med([x['lat_by_quarter'][q] for x in r]) for q in range(4)]} wake_tick {med([x['wake_tick_ms'] for x in r if x['wake_tick_ms']])} ms log {med([x['log_mb'] for x in r])} MB load {st.mean(x['loadavg'] for x in r):.1f}")
