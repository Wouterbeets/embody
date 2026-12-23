"""Shared by the wave-2 reviewer tests. Fresh scratch seeds only: sha256 of 'review2/<lab>/<tag>/<regime>/<i>', never dev-v1 seeds."""
import hashlib, random, statistics as S
def seed(lab, tag, regime, i):
    return int(hashlib.sha256(f"review2/{lab}/{tag}/{regime}/{i}".encode()).hexdigest()[:13], 16)
def ci(d, n=3000, k=0):
    r = random.Random(k); b = sorted(S.mean(r.choices(d, k=len(d))) for _ in range(n)); return b[int(.025*n)], b[int(.975*n)-1]
def show(d):
    a, b = ci(d); return f"{S.mean(d):+.3f} [{a:+.3f},{b:+.3f}]"
