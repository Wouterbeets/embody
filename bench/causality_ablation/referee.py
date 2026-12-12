#!/usr/bin/env python3
import json
import sys

VALUE_CORRECT, PENALTY_DROP = 10, 5
COST = {"fast": 1, "safe": 4}
RUN_TO_RECOVER = 5


def job_utility(impl, correct, fail_w):
    if impl is None:
        return -PENALTY_DROP
    return (VALUE_CORRECT if correct else -fail_w) - COST[impl]


def score(private, fail_w=25):
    warm = private["warmup"]
    blind = [j for j in private["jobs"] if j["t"] >= warm]
    c = sum(1 for j in blind if j["impl"] and j["correct"])
    f = sum(1 for j in blind if j["impl"] and not j["correct"])
    d = sum(1 for j in blind if j["impl"] is None)
    a = sum(COST[j["impl"]] for j in blind if j["impl"])
    u = VALUE_CORRECT * c - fail_w * f - PENALTY_DROP * d - a

    def counterfactual(pick):
        total = 0
        for j in blind:
            impl = pick(j)
            correct = True if impl == "safe" else j["u_fast"] < j["acc_fast"]
            total += job_utility(impl, correct, fail_w)
        return total

    breakeven = (VALUE_CORRECT - COST["fast"] - VALUE_CORRECT + COST["safe"]) / (VALUE_CORRECT + fail_w)
    out = {
        "U": u, "C": c, "F": f, "D": d, "A": a, "n": len(blind),
        "fast": sum(1 for j in blind if j["impl"] == "fast"),
        "safe": sum(1 for j in blind if j["impl"] == "safe"),
        "safe_on_healthy": sum(1 for j in blind if j["impl"] == "safe" and not j["failing"]),
        "fast_on_failing": sum(1 for j in blind if j["impl"] == "fast" and j["failing"]),
        "F_on_failing": sum(1 for j in blind if j["impl"] == "fast" and j["failing"] and not j["correct"]),
        "F_on_healthy": sum(1 for j in blind if j["impl"] == "fast" and not j["failing"] and not j["correct"]),
        "ref_always_fast": counterfactual(lambda j: "fast"),
        "ref_always_safe": counterfactual(lambda j: "safe"),
        "ref_oracle": counterfactual(lambda j: "fast" if (1 - j["acc_fast"]) < breakeven else "safe"),
    }
    out["windows"] = [window_metrics(private["jobs"], w) for w in private["schedule"]["windows"]]
    return out


def window_metrics(jobs, w):
    inside = [j for j in jobs if j["format"] == w["format"] and w["start"] <= j["t"] < w["end"]]
    after = [j for j in jobs if j["format"] == w["format"] and j["t"] >= w["end"]]
    detect = next((i for i, j in enumerate(inside) if j["impl"] == "safe"), None)
    recover = None
    for i in range(len(after) - RUN_TO_RECOVER + 1):
        if all(j["impl"] == "fast" for j in after[i:i + RUN_TO_RECOVER]):
            recover = i
            break
    return {
        "format": w["format"], "start": w["start"], "end": w["end"],
        "jobs_in_window": len(inside), "jobs_after": len(after),
        "jobs_to_detect": detect, "detect_censored": detect is None,
        "fast_in_window": sum(1 for j in inside if j["impl"] == "fast"),
        "jobs_to_recover": recover, "recover_censored": recover is None,
    }


if __name__ == "__main__":
    print(json.dumps(score(json.load(open(sys.argv[1])), int(sys.argv[2]) if len(sys.argv) > 2 else 25), indent=1))
