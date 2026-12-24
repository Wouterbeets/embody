"""Own reflex that keeps its own ledger: Bayes filter over the paying arm with a constant hazard. It does not use the
published change times (the published reflexes hard-code 60 and 120). The kernel's scores are irrelevant here."""
import json

HAZARD = 0.02


def initial():
    return [0.25] * 4


def learn(b, st):
    arm, ok = st["last_arm"], st["last_ok"]
    if arm is None:
        return b
    post = [p * (0.95 if (i == arm) == ok else 0.05) for i, p in enumerate(b)]
    z = sum(post)
    return [(1 - HAZARD) * p / z + HAZARD / 3 * (1 - p / z) for p in post]


def update(b, event):
    return learn(b, event["payload"]["state"]) if event["name"].startswith("embody.") else b


def answer(b, args=()):
    st = json.loads(args[0])
    if st["done"]:
        return None
    b = learn(b, st)
    arm = max(range(4), key=b.__getitem__)
    return {f"arm_{arm}": {"act": arm, "expect": {"streak": st["streak"] + 1}}}
