"""L13 follow-up: practise-alone world with a cost cap that binds (test 2 left the 320 cap slack, one step costs at most 4),
with and without distractors, and equal cost in the cheap-fall regimes. Different fresh seeds from test 2 via block offset."""
from l13_adversarial import *
import l13_adversarial as T


def job(j):
    kind, m, g, i, opt = j
    return run((kind, m, g, i + 100, opt))


if __name__ == "__main__":
    with Pool(4) as p:
        for dis in (2, 0):
            for label, g, budget in (("falls dear, cap 200", COST, (100000, 200., 3.)), ("falls cheap, cap 120", EASY, (100000, 120., .25)), ("falls cheap, cap 120", NEW, (100000, 120., .25))):
                opt = {"alone": 1, "distractors": dis, "budget": (*budget, L13.REGIMES[g][3])}
                z = p.map(job, [("x", m, g, i, opt) for m in ("base", "A", "G", "B") for i in range(BLOCKS)], 1)
                b = z[:BLOCKS]
                print(f"distractors {dis} | {label} | {g} | base {mean(b):.3f}", *(f"{m} {ci([x - y for x, y in zip(z[k * BLOCKS:(k + 1) * BLOCKS], b)])}" for k, m in enumerate("AGB", 1)), sep="  ", flush=True)
