"""Recompute part of the architecture file, and find the largest distance the measure can show. usage: arch_L14.py KIT ARCH.json"""
import sys, json, statistics as st, importlib.util
K, A = sys.argv[1:3]; sys.path.insert(0, K)
s = importlib.util.spec_from_file_location("an", K + "/out/L14/analyse_L14.py"); an = importlib.util.module_from_spec(s); s.loader.exec_module(an); L = an.L
old = {(r, x): v for r, x, v in json.load(open(A))}; seen = {}
for key in old: seen.setdefault(key[0], key)
for key in seen.values(): print(key[0], "recomputed rows equal delivered:", an.architecture(key)[2] == old[key])
for r in an.REGIMES:
    ls = [L.grow("base", r, 7800000, i, L.CONFIG) for i in range(10)]; n, f = [], []
    for (w, a), (_, b) in zip(ls, ls[1:]):
        p, q = set(L.anatomy(a)), set(L.anatomy(b)); n.append(1 - len(p & q) / len(p | q)); x, y = an.signals(w, a), an.signals(w, b); f.append(1 - (an.matched(x, y) + an.matched(y, x)) / (len(x) + len(y)))
    print(r, "libraries from unrelated worlds: name distance", round(st.mean(n), 3), "function distance", round(st.mean(f), 3))
