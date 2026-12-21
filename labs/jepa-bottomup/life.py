import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

from body import A_DIM, HZ, S_DIM, TICKS, Body, drive, vec
from bujepa import Learner
import embody

EVAL_SEEDS = list(range(9001, 9011))
CFG = {
    "horizon": 4, "cem_n": 32, "cem_iters": 2, "sigma": 0.3, "gamma": 0.98,
    "beta": 1.0, "beta_go": 2.0, "eta": 2.0, "goal_w": 5.0, "act_noise": 0.05,
    "world_every": 1, "actor_every": 1, "value_every": 100, "lam": 0.5,
    "round_s": 60.0, "verify_s": 6.0, "verify_seeds": 2, "margin_s": 0.02,
    "elite_eps": 6, "elite_frac": 0.5, "qw": 0.0, "bcw": 1.0, "share_cap": 2000, "babble_theta": 0.15, "babble_sigma": 0.3, "frontier": 1, "ratchet": 1,
}


def hear(home, name, payload):
    if not home:
        return
    env = dict(os.environ, SELF_HOME=str(home))
    line = json.dumps({"name": name, "payload": payload}) + "\n"
    subprocess.run(["self", "hear"], input=line, text=True, env=env, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=False)


class Babble:
    def __init__(self, seed, theta, sigma):
        self.rng = np.random.default_rng(seed)
        self.a = np.zeros(A_DIM, np.float32)
        self.theta, self.sigma = theta, sigma

    def __call__(self, s=None):
        self.a += -self.theta * self.a + self.sigma * self.rng.normal(0, 1, A_DIM)
        self.a = np.clip(self.a, -1, 1)
        return self.a.astype(np.float32)


def run_trial(policy, seed, seconds, raw=False):
    b = Body(seed, seconds, reset_s=0.5)
    o = b.obs()
    while not b.done():
        if o["status"] != "ok":
            o = b.wait_up()
            continue
        a = np.asarray(policy(o if raw else vec(o)), np.float32)
        if not np.all(np.isfinite(a)):
            a = np.zeros(A_DIM, np.float32)
        o, _ = b.step(np.clip(a, -1, 1))
    return b.summary()


def verify_weights(L, weights, seeds, seconds):
    keep = L.get_actor()
    L.set_actor(weights)
    try:
        res = [run_trial(L.act, sd, seconds) for sd in seeds]
    finally:
        L.set_actor(keep)
    return float(np.mean([r["feet_only_stand_s"] for r in res])), res


class Frontier:
    def __init__(self, rng, bucket_s=0.25):
        self.cells = {}
        self.rng = rng
        self.bucket = bucket_s

    def add(self, z, s, depth_s, score):
        key = (int(depth_s / self.bucket), int(z[0] > 0) | (int(z[1] > 0) << 1) | (int(z[2] > 0) << 2))
        c = self.cells.get(key)
        if c is None or score > c["score"]:
            self.cells[key] = {"s": s.copy(), "depth": depth_s, "score": score, "visits": c["visits"] if c else 0}

    def pick(self):
        if not self.cells:
            return None
        top = max(k[0] for k in self.cells)
        cand = [k for k in self.cells if k[0] >= top - 1]
        w = np.array([1.0 / math.sqrt(1 + self.cells[k]["visits"]) for k in cand])
        k = cand[int(self.rng.choice(len(cand), p=w / w.sum()))]
        self.cells[k]["visits"] += 1
        return self.cells[k]

    def depth(self):
        return max((c["depth"] for c in self.cells.values()), default=0.0)


class Swarm:
    def __init__(self, root, name, n):
        self.root = Path(root)
        self.name, self.n = name, n
        self.home = self.root / "self"
        self.ex = self.root / "exchange"
        self.ex.mkdir(parents=True, exist_ok=True)
        self.home.mkdir(parents=True, exist_ok=True)

    def publish(self, rnd, trans, weights, score):
        f = self.ex / f"r{rnd:03d}-{self.name}.npz"
        tmp = f.with_suffix(".tmp.npz")
        np.savez(tmp, trans=trans.astype(np.float32), weights=weights.astype(np.float32))
        os.replace(tmp, f)
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        hear(self.home, "swarm.share", {"robot": self.name, "round": rnd, "file": f.name, "sha256": sha,
                                       "verified_stand_s": score, "n_transitions": int(len(trans))})

    def gather(self, rnd, timeout_s=300.0):
        t0 = time.time()
        ev = self.home / "events.jsonl"
        while True:
            shares = {}
            if ev.exists():
                for line in ev.read_text().splitlines():
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    p = e.get("payload", {})
                    if e.get("name") == "swarm.share" and p.get("round") == rnd:
                        shares[p["robot"]] = p
            if len(shares) >= self.n or time.time() - t0 > timeout_s:
                break
            time.sleep(0.5)
        out = []
        for robot, p in sorted(shares.items()):
            if robot == self.name:
                continue
            f = self.ex / p["file"]
            if hashlib.sha256(f.read_bytes()).hexdigest() != p["sha256"]:
                continue
            d = np.load(f)
            out.append((robot, p, d["trans"], d["weights"]))
        return out, len(shares)


def life(arm, seed, budget_s, out, swarm_dir="", swarm_n=0, cfg=CFG, eval_s=20.0, eval_mpc=True):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    home = out / "self"
    home.mkdir(exist_ok=True)
    name = f"{arm}-{seed:02d}"
    t_wall = time.time()
    rng = np.random.default_rng(seed * 1009 + 7)
    L = Learner(S_DIM, A_DIM, seed=seed)
    learned = arm in "BCD"
    frontier_on = arm in "CD" and bool(cfg["frontier"])
    ratchet_on = arm in "CD" and bool(cfg["ratchet"])
    sw = Swarm(swarm_dir, name, swarm_n) if arm == "D" else None
    babble = Babble(seed * 13 + 1, cfg["babble_theta"], cfg["babble_sigma"])
    budget_ticks = int(budget_s * HZ)
    verify_seeds = [7000 + 10 * seed + j for j in range(cfg["verify_seeds"])]
    verify_ticks_used = 0
    loop = embody.Loop()
    incumbent = L.get_actor()
    inc_id = "init"
    inc_score = 0.0
    ratchet_log = []
    if ratchet_on:
        inc_score, _ = verify_weights(L, incumbent, verify_seeds, cfg["verify_s"])
        verify_ticks_used += int(len(verify_seeds) * cfg["verify_s"] * HZ)
    body = Body(seed, budget_s + 1.0, reset_s=0.5)
    fr = Frontier(rng)
    episodes = []
    ep = []
    ep_r = 0.0
    ep_t0 = body.t
    goal = None
    goal_depth = 0.0
    elite = []
    peer_elite = []
    peer_best = None
    o = body.obs()
    step = 0
    rnd = 0
    next_round = int(cfg["round_s"] * HZ)
    pre = {"pred": 0.0, "persist": 0.0, "shuffled": 0.0, "n": 0}
    m = {}
    timeline = []
    nonfinite = 0
    plan_info_acc = []
    while body.t + verify_ticks_used < budget_ticks:
        if o["status"] != "ok":
            o = body.wait_up()
            ep_t0 = body.t
            ep, ep_r = [], 0.0
            if frontier_on:
                c = fr.pick()
                goal, goal_depth = (L.encode(c["s"]), c["depth"]) if c else (None, 0.0)
            continue
        s = vec(o)
        ep_time = (body.t - ep_t0) / HZ
        if not learned:
            a = babble()
        else:
            prior = L.act(s)
            if frontier_on and goal is not None and ep_time < goal_depth:
                a, info = L.plan(s, prior, cfg["horizon"], cfg["cem_n"], cfg["cem_iters"], cfg["gamma"],
                                 cfg["beta_go"], 0.0, goal, cfg["goal_w"], cfg["sigma"])
            else:
                a, info = L.plan(s, prior, cfg["horizon"], cfg["cem_n"], cfg["cem_iters"], cfg["gamma"],
                                 cfg["beta"], cfg["eta"], None, 0.0, cfg["sigma"])
            if step % 50 == 0:
                plan_info_acc.append(info)
            a = np.clip(a + cfg["act_noise"] * rng.normal(0, 1, A_DIM), -1, 1).astype(np.float32)
        if not np.all(np.isfinite(a)):
            nonfinite += 1
            a = np.zeros(A_DIM, np.float32)
        o2, fell = body.step(a)
        s2 = vec(o2)
        r = 0.0 if fell else drive(o2)
        done = 1.0 if fell else 0.0
        if not np.all(np.isfinite(s2)):
            nonfinite += 1
        m = L.learn(s, a, s2, r, done, True)
        if m["n_learned"] > 1:
            pre["pred"] += m["pred_mse"]
            pre["persist"] += m["persist_mse"]
            pre["shuffled"] += m["shuffled_mse"]
            pre["n"] += 1
        ep.append(np.concatenate([s, a, s2, [r, done]]).astype(np.float32))
        ep_r += r
        if frontier_on and not fell:
            fr.add(L.encode(s2), s2, (body.t - ep_t0) / HZ, ep_r / len(ep))
        step += 1
        nrep, _ = L.counts()
        if nrep >= 256 and step % cfg["world_every"] == 0:
            L.train_world(64, 1e-3, cfg["lam"], 16)
        if nrep >= 256 and step % cfg["value_every"] == 0:
            L.fit_value(1024, cfg["gamma"], 1e-3, 8)
        if learned and nrep >= 256 and step % cfg["actor_every"] == cfg["actor_every"] - 1:
            L.train_actor(64, 1e-3, cfg["gamma"], cfg["beta"], cfg["qw"], cfg["bcw"], cfg["elite_frac"] if frontier_on else 0.0)
        if fell:
            length = (body.t - ep_t0) / HZ
            episodes.append({"t": round(body.t / HZ, 2), "len_s": round(length, 3), "mean_drive": round(ep_r / max(1, len(ep)), 4)})
            if frontier_on:
                elite.append((length, np.stack(ep)))
                elite.sort(key=lambda x: -x[0])
                elite = elite[:cfg["elite_eps"]]
                L.clear_elite()
                for _, tr in elite + peer_elite:
                    for row in tr:
                        L.push_elite(row[:S_DIM], row[S_DIM:S_DIM + A_DIM], row[S_DIM + A_DIM:2 * S_DIM + A_DIM],
                                     row[-2], row[-1])
        o = o2
        if body.t >= next_round:
            next_round += int(cfg["round_s"] * HZ)
            rec = {"round": rnd, "sim_s": round(body.t / HZ, 1), "verify_s_used": round(verify_ticks_used / HZ, 1),
                   "episodes": len(episodes), "competence": m.get("competence"), "action_gain": m.get("action_gain"),
                   "frontier_depth_s": round(fr.depth(), 2) if frontier_on else None,
                   "recent_ep_len_s": round(float(np.mean([e["len_s"] for e in episodes[-20:]])) if episodes else 0.0, 3)}
            if ratchet_on:
                proposals = {f"self:r{rnd}": {"act": {"install": "self", "round": rnd}, "expect": {"verified_gain": True},
                                              "within": 1, "want": 1.0}}
                if peer_best is not None and peer_best[1]["verified_stand_s"] > inc_score:
                    proposals[f"peer:{peer_best[0]}"] = {"act": {"install": peer_best[0], "round": rnd},
                                                        "expect": {"verified_gain": True}, "within": 1, "want": 1.0}
                state = {"subject": "spine", "round": rnd, "incumbent": inc_id, "verified_gain": None}
                st = loop.tick(state, lambda _s: proposals)
                hear(home, "embody.wake" if st["wake"] else "embody.step", st)
                bet = st["bet"]
                if bet:
                    src = bet["act"]["install"]
                    cand = L.get_actor() if src == "self" else peer_best[2]
                    c_score, _ = verify_weights(L, cand, verify_seeds, cfg["verify_s"])
                    verify_ticks_used += int(len(verify_seeds) * cfg["verify_s"] * HZ)
                    gain = c_score > inc_score + cfg["margin_s"]
                    st2 = loop.tick({"subject": "spine", "round": rnd, "incumbent": inc_id, "verified_gain": gain},
                                    lambda _s: None)
                    hear(home, "embody.wake" if st2["wake"] else "embody.step", st2)
                    entry = {"round": rnd, "bet": bet["id"], "candidate_s": round(c_score, 3),
                             "incumbent_s": round(inc_score, 3), "kept": bool(st2["result"]["kept"])}
                    if st2["result"]["kept"]:
                        incumbent, inc_score, inc_id = cand.copy(), c_score, bet["id"]
                        L.set_actor(incumbent)
                        entry["action"] = "promote"
                    else:
                        if src == "self":
                            L.set_actor(incumbent)
                        entry["action"] = "rollback" if src == "self" else "reject_peer"
                    ratchet_log.append(entry)
                rec["incumbent"] = inc_id
                rec["incumbent_s"] = round(inc_score, 3)
            if sw is not None:
                share = [tr for _, tr in elite[:2]]
                trans = np.concatenate(share)[:cfg["share_cap"]] if share else np.zeros((0, 2 * S_DIM + A_DIM + 2), np.float32)
                sw.publish(rnd, trans, incumbent, inc_score)
                peers, seen = sw.gather(rnd)
                peer_elite = []
                peer_best = None
                for robot, p, tr, wts in peers:
                    for row in tr:
                        L.push_replay(row[:S_DIM], row[S_DIM:S_DIM + A_DIM], row[S_DIM + A_DIM:2 * S_DIM + A_DIM], row[-2], row[-1])
                    if len(tr):
                        peer_elite.append((0.0, tr[: max(1, cfg["share_cap"] // 4)]))
                    if peer_best is None or p["verified_stand_s"] > peer_best[1]["verified_stand_s"]:
                        peer_best = (robot, p, wts)
                rec["swarm_peers_seen"] = seen
                rec["swarm_imported"] = int(sum(len(x[2]) for x in peers))
            timeline.append(rec)
            rnd += 1
    train_summary = body.summary()
    if arm == "B":
        deployed = L.get_actor()
    else:
        deployed = incumbent if ratchet_on else L.get_actor()
    ev = {}
    if learned:
        L.set_actor(deployed)
        ev["actor"] = [run_trial(L.act, sd, eval_s) for sd in EVAL_SEEDS]
        if eval_mpc:
            def mpc(s):
                a, _ = L.plan(s, L.act(s), cfg["horizon"], cfg["cem_n"], cfg["cem_iters"], cfg["gamma"], cfg["beta"],
                              0.0, None, 0.0, cfg["sigma"])
                return a
            ev["mpc"] = [run_trial(mpc, sd, eval_s) for sd in EVAL_SEEDS]
    else:
        ev["babble"] = [run_trial(Babble(sd * 13 + 1, cfg["babble_theta"], cfg["babble_sigma"]), sd, eval_s) for sd in EVAL_SEEDS]
    n = max(1, pre["n"])
    res = {
        "arm": arm, "seed": seed, "budget_s": budget_s, "cfg": cfg, "wall_s": round(time.time() - t_wall, 1),
        "train_sim_s": round(body.t / HZ, 1), "verify_sim_s": round(verify_ticks_used / HZ, 1),
        "steps": step, "nonfinite": nonfinite, "train": train_summary,
        "episodes_n": len(episodes), "episodes": episodes,
        "ep_len_first20_s": float(np.mean([e["len_s"] for e in episodes[:20]])) if episodes else None,
        "ep_len_last20_s": float(np.mean([e["len_s"] for e in episodes[-20:]])) if episodes else None,
        "prequential": {"pred_mse": pre["pred"] / n, "persist_mse": pre["persist"] / n, "shuffled_mse": pre["shuffled"] / n,
                        "competence_life": 1 - pre["pred"] / max(1e-12, pre["persist"]),
                        "action_gain_life": 1 - pre["pred"] / max(1e-12, pre["shuffled"]),
                        "competence_final_ema": m.get("competence"), "action_gain_final_ema": m.get("action_gain"),
                        "n": pre["n"], "rejected": m.get("n_rejected")},
        "plan_info_mean": {k: float(np.mean([p[k] for p in plan_info_acc])) for k in plan_info_acc[0]} if plan_info_acc else None,
        "ratchet": ratchet_log, "incumbent": inc_id, "incumbent_verify_s": inc_score,
        "frontier_depth_s": fr.depth() if frontier_on else None, "frontier_cells": len(fr.cells) if frontier_on else None,
        "timeline": timeline, "eval": ev,
        "deployed_sha256": hashlib.sha256(deployed.tobytes()).hexdigest(),
    }
    np.save(out / "deployed_actor.npy", deployed)
    (out / "life.json").write_text(json.dumps(res, indent=1))
    return res


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--arm", required=True, choices=list("ABCD"))
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--budget-s", type=float, default=600.0)
    p.add_argument("--out", required=True)
    p.add_argument("--swarm-dir", default="")
    p.add_argument("--swarm-n", type=int, default=0)
    p.add_argument("--eval-s", type=float, default=20.0)
    p.add_argument("--no-eval-mpc", action="store_true")
    p.add_argument("--set", action="append", default=[])
    a = p.parse_args()
    cfg = dict(CFG)
    for kv in a.set:
        k, v = kv.split("=", 1)
        cfg[k] = type(CFG[k])(v)
    r = life(a.arm, a.seed, a.budget_s, a.out, a.swarm_dir, a.swarm_n, cfg, a.eval_s, not a.no_eval_mpc)
    ev = {k: round(float(np.mean([x["feet_only_stand_s"] for x in v])), 3) for k, v in r["eval"].items()}
    print(json.dumps({"arm": r["arm"], "seed": r["seed"], "wall_s": r["wall_s"], "episodes": r["episodes_n"],
                      "ep_first": r["ep_len_first20_s"], "ep_last": r["ep_len_last20_s"],
                      "competence": r["prequential"]["competence_life"], "action_gain": r["prequential"]["action_gain_life"],
                      "nonfinite": r["nonfinite"], "nan": r["train"]["nan_events"], "eval_feet_only_s": ev}))


if __name__ == "__main__":
    main()
