"""Reviewer helpers. KIT = a kit copy holding the delivered studies/L13.py and L15.py, unmodified."""
import os, random, sys
from statistics import mean
KIT = os.environ.get("KIT", os.path.expanduser("~/w/kit"))
sys.path[:0] = [KIT + "/studies", KIT + "/public", KIT]


def ci(d, n=4000):
    r = random.Random(1)
    b = sorted(mean(r.choices(d, k=len(d))) for _ in range(n))
    return f"{mean(d):+.3f} [{b[int(.025 * n)]:+.3f},{b[int(.975 * n)]:+.3f}] {sum(x > 0 for x in d)}/{len(d)}"
