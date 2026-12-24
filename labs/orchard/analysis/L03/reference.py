"""References and sensitivity for L03, outside campaign.py. Usage: python3 -I -B reference.py KIT OUT.json WORKERS"""
import json, sys
from multiprocessing import Pool
K = sys.argv[1]
sys.path[:0] = [K, K + "/public", K + "/studies"]
import L03, campaign
R = ["fixed delay", "jitter and dropouts", "drifting clock"]


class SlowLearn(L03.Policy):
    """Base clock; ignores the seen palm for bias learning while the hand moved more than 6 px in the plausible window."""
    def hear(self, m, now, truth=None):
        px = [self.hist[i]["px"] for i in self.window(now)]
        if px and max(abs(a[k] - px[-1][k]) for a in px for k in (0, 1)) > 6.0:
            m = dict(m, palm=None)
        super().hear(m, now, truth)


NORMAL = L03.Policy
WORLDS = {"no waist sway": {"sway": 0.0}, "still targets": {"target": 0.0}, "noise x2": {"noise": 2.0},
          "no signal": {"sway": 0.0, "delay_sd": 0.0, "jitter": 0.0, "offset": 0.0, "drift": 0.0}, "delay sd 40 ms": {"delay_sd": 0.040}}


def job(a):
    arm, regime, seed, name = a
    L03.Policy = SlowLearn if arm == "slowlearn" else NORMAL
    m = {"slowlearn": "base", "perfect": "base", "random sign": "placebo"}.get(arm, arm)
    return [arm, regime, name, seed, L03.block(m, regime, seed, oracle=arm == "perfect", **WORLDS.get(name, {}))]


if __name__ == "__main__":
    h = campaign.make_header("L03")
    seeds = sorted({(r, s) for _, _, r, s in campaign.keys(h)})
    jobs = [(m, r, s, "official") for m in ("perfect", "lagfit", "random sign", "slowlearn") for r, s in seeds]
    jobs += [(m, R[1], f"sens-{i}", w) for w in WORLDS for m in ("base", "E", "G", "slowlearn") for i in range(4)]
    with Pool(int(sys.argv[3])) as p:
        json.dump(p.map(job, jobs, chunksize=1), open(sys.argv[2], "w"))
