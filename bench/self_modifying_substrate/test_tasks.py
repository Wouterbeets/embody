#!/usr/bin/env python3
"""Offline unit tests for tasks.py and benchmark.py."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB_DIR))

import benchmark
import tasks


def _setup_work(
    td: str,
    propose_src: str,
    self_src: str | None = None,
    embody_src: str | None = None,
) -> Path:
    d = Path(td)
    if self_src is None:
        shutil.copy2(LAB_DIR / "self.py", d / "self.py")
    else:
        (d / "self.py").write_text(self_src, encoding="utf-8")
    if embody_src is None:
        shutil.copy2(LAB_DIR / "embody.py", d / "embody.py")
    else:
        (d / "embody.py").write_text(embody_src, encoding="utf-8")
    (d / "propose.py").write_text(propose_src, encoding="utf-8")
    return d


class TaskContractAndBaselineTests(unittest.TestCase):
    def test_task_specs_shape(self) -> None:
        expected = {
            "continuous_pendulum",
            "regime_bandit",
            "high_throughput_fold",
            "delayed_multi_act",
        }
        self.assertEqual(set(tasks.TASK_SPECS.keys()), expected)
        for name, spec in tasks.TASK_SPECS.items():
            self.assertEqual(len(spec["train_seeds"]), 2, name)
            self.assertEqual(len(spec["test_seeds"]), 5, name)
            self.assertTrue(set(spec["train_seeds"]).isdisjoint(spec["test_seeds"]), name)
            self.assertIsInstance(spec["description"], str)
            self.assertIsInstance(spec["starter_propose"], str)
            self.assertGreater(spec["timeout_s"], 0)

    def test_cli_outputs_single_json_line_and_handles_syntax_error(self) -> None:
        spec = tasks.TASK_SPECS["delayed_multi_act"]
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, spec["starter_propose"])
            proc = subprocess.run(
                [sys.executable, "-B", str(LAB_DIR / "tasks.py"), "run", "delayed_multi_act", "53", "--work", str(d)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
            self.assertEqual(len(lines), 1)
            payload = json.loads(lines[0])
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["task"], "delayed_multi_act")
            self.assertEqual(payload["seed"], 53)
            self.assertLessEqual(len(payload["trace"]), 15)
            self.assertAlmostEqual(payload["score"], 40 / 120, places=6)

            # Corrupt syntax in propose.py
            (d / "propose.py").write_text("def broken(:\n    pass\n", encoding="utf-8")
            bad = subprocess.run(
                [sys.executable, "-B", str(LAB_DIR / "tasks.py"), "run", "delayed_multi_act", "53", "--work", str(d)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(bad.returncode, 0)
            bad_lines = [ln for ln in bad.stdout.splitlines() if ln.strip()]
            self.assertEqual(len(bad_lines), 1)
            bad_payload = json.loads(bad_lines[0])
            self.assertFalse(bad_payload["ok"])
            self.assertIn("SyntaxError", bad_payload["error"])

    def test_determinism_all_tasks(self) -> None:
        for name, spec in tasks.TASK_SPECS.items():
            seed = spec["train_seeds"][0]
            with tempfile.TemporaryDirectory() as td:
                d = _setup_work(td, spec["starter_propose"])
                r1 = tasks.run_task(name, seed, d)
                r2 = tasks.run_task(name, seed, d)
                self.assertTrue(r1["ok"], r1)
                self.assertTrue(r2["ok"], r2)
                self.assertLessEqual(len(r1["trace"]), 15)
                if name != "high_throughput_fold":
                    self.assertEqual(r1["score"], r2["score"], name)
                    self.assertEqual(r1["steps"], r2["steps"], name)
                else:
                    # Wall-clock budgeted task: accuracy is deterministic, completion stays clearly below 1.0.
                    self.assertEqual(r1["metrics"]["accuracy_on_completed"], 1.0)
                    self.assertEqual(r2["metrics"]["accuracy_on_completed"], 1.0)

    def test_continuous_pendulum_baseline_and_adaptive(self) -> None:
        spec = tasks.TASK_SPECS["continuous_pendulum"]
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, spec["starter_propose"])
            for seed in spec["train_seeds"]:
                res = tasks.run_task("continuous_pendulum", seed, d)
                self.assertTrue(res["ok"])
                self.assertLess(res["score"], 0.5)

        adaptive = '''\
import json, math

def initial():
    return {"ps": None, "pa": None, "pu": None, "pol": 1.0}

def update(k, ev):
    if ev.get("name") not in ("embody.step", "embody.wake"):
        return k
    p = ev.get("payload", {})
    st = p.get("state", {})
    bet = p.get("bet")
    act = bet.get("act") if isinstance(bet, dict) else None
    ps, pa, pu = k["ps"], k["pa"], k["pu"]
    if ps is not None and pa is not None and pu is not None and abs(pu) > 0.1:
        dv = (st["speed"] - ps) / 0.02 - 9.81 * math.sin(pa)
        if abs(dv) < 10.0:
            s = dv / pu
            if s > 0.2:
                k["pol"] = 1.0
            elif s < -0.2:
                k["pol"] = -1.0
    k["ps"] = st["speed"]
    k["pa"] = st["angle"]
    k["pu"] = act if isinstance(act, (int, float)) else None
    return k

def answer(k, args=()):
    st = json.loads(args[0])
    if st.get("done"):
        return None
    u = (-20.0 * st["angle"] - 6.0 * st["speed"]) * k["pol"]
    if abs(u) < 0.15 and st["t"] == 0:
        u = 0.5
    return {"pd": {"act": u, "expect": {"t": st["t"] + 1}, "within": 1, "want": 1.0}}
'''
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, adaptive)
            for seed in spec["train_seeds"] + spec["test_seeds"]:
                res = tasks.run_task("continuous_pendulum", seed, d)
                self.assertTrue(res["ok"])
                self.assertGreaterEqual(res["score"], 0.95, (seed, res["metrics"]))

    def test_regime_bandit_baseline_and_ewma(self) -> None:
        spec = tasks.TASK_SPECS["regime_bandit"]
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, spec["starter_propose"])
            scores = []
            for seed in spec["train_seeds"] + spec["test_seeds"]:
                res = tasks.run_task("regime_bandit", seed, d)
                self.assertTrue(res["ok"])
                self.assertLess(res["score"], 0.85, (seed, res["metrics"]))
                scores.append(res["score"])
            avg_base = sum(scores) / len(scores)

        ewma_embody = (LAB_DIR / "embody.py").read_text(encoding="utf-8").replace(
            "self.score[bet['id']][0 if kept else 1] += 1",
            "sc = self.score[bet['id']]; sc[0] *= 0.8; sc[1] *= 0.8; sc[0 if kept else 1] += 1",
        )
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, spec["starter_propose"], embody_src=ewma_embody)
            ewma_scores = [
                tasks.run_task("regime_bandit", seed, d)["score"]
                for seed in spec["train_seeds"] + spec["test_seeds"]
            ]
            avg_ewma = sum(ewma_scores) / len(ewma_scores)
        self.assertGreater(avg_ewma, avg_base + 0.30, (avg_base, avg_ewma))
        self.assertGreaterEqual(avg_ewma, 0.80)

    def test_high_throughput_fold_baseline_vs_incremental_self(self) -> None:
        spec = tasks.TASK_SPECS["high_throughput_fold"]
        budget_ms = spec["budget_s"] * 1000.0
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, spec["starter_propose"])
            base = tasks.run_task("high_throughput_fold", spec["train_seeds"][0], d)
            self.assertTrue(base["ok"])
            self.assertTrue(base["metrics"]["budget_hit"])
            self.assertEqual(base["metrics"]["accuracy_on_completed"], 1.0)
            self.assertLess(base["score"], 0.6, base["metrics"])

        # Even a global-cache noop update() on frozen self.py hits budget_s.
        noop_propose = '''\
import json
_BUF = {}
def initial(): return None
def update(k, ev): return k
def answer(k, args=()):
    st = json.loads(args[0])
    s, val = st["subject"], st["val"]
    buf = _BUF.setdefault(s, [])
    pred = 1 if (buf and (val - sum(buf) / len(buf)) >= 10.0) else 0
    buf.append(val)
    if len(buf) > 8: del buf[0]
    return {"c": {"act": pred, "expect": {"t": st["t"] + 4}, "within": 1, "want": 1.0}}
'''
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, noop_propose)
            noop_res = tasks.run_task("high_throughput_fold", spec["train_seeds"][0], d)
            self.assertTrue(noop_res["ok"])
            self.assertLess(noop_res["score"], 1.0, noop_res["metrics"])

        incr_self = (LAB_DIR / "self.py").read_text(encoding="utf-8").replace(
            """def project(history, initial, update, answer=lambda knowledge, _=(): knowledge, args=()):
    \"\"\"To know something, describe how each event changes what you know.\"\"\"
    knowledge = initial()
    for event in history:
        knowledge = update(knowledge, event)
    return answer(knowledge, args)""",
            """_CACHE = {}

def project(history, initial, update, answer=lambda knowledge, _=(): knowledge, args=()):
    key = (id(history), id(update))
    events = history._events if hasattr(history, "_events") else list(history)
    n = len(events)
    entry = _CACHE.get(key)
    if entry is None or entry[0] > n:
        knowledge = initial()
        cursor = 0
    else:
        cursor, knowledge = entry
    for i in range(cursor, n):
        knowledge = update(knowledge, events[i])
    _CACHE[key] = (n, knowledge)
    return answer(knowledge, args)""",
        )
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, spec["starter_propose"], self_src=incr_self)
            for seed in spec["train_seeds"] + spec["test_seeds"][:2]:
                fast = tasks.run_task("high_throughput_fold", seed, d)
                self.assertTrue(fast["ok"])
                self.assertFalse(fast["metrics"]["budget_hit"])
                self.assertEqual(fast["score"], 1.0, fast["metrics"])
                self.assertLess(fast["elapsed_ms"], budget_ms * 0.5, fast["metrics"])

    def test_delayed_multi_act_baseline_vs_pipelined_embody(self) -> None:
        spec = tasks.TASK_SPECS["delayed_multi_act"]
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, spec["starter_propose"])
            base = tasks.run_task("delayed_multi_act", spec["train_seeds"][0], d)
            self.assertTrue(base["ok"])
            self.assertEqual(base["metrics"]["completed_jobs"], 40)
            self.assertAlmostEqual(base["score"], 40 / 120, places=6)

        pipe_embody = '''\
from collections import defaultdict

def holds(state, expect):
    return all(k in state and type(state[k]) is type(v) and state[k] == v
               for k, v in expect.items())

class Loop:
    def __init__(self):
        self.pending = defaultdict(list)
        self.score = defaultdict(lambda: [1, 1])

    def observe(self, subject, state):
        bets = self.pending.get(subject)
        if not bets:
            return None
        still = []
        last = None
        for bet in bets:
            bet["within"] -= 1
            kept = holds(state, bet["expect"])
            if not kept and bet["within"] > 0:
                still.append(bet)
            else:
                self.score[bet["id"]][0 if kept else 1] += 1
                last = {"id": bet["id"], "expect": bet["expect"], "kept": kept}
        if still:
            self.pending[subject] = still
        else:
            self.pending.pop(subject, None)
        return last

    def choose(self, state, proposals):
        best, winner = 0, None
        for key, p in proposals.items():
            if not isinstance(p["expect"], dict) or not p["expect"] or p["act"] is None:
                raise ValueError(f"{key}: need an action and a nonempty expectation")
            within, want = p.get("within", 1), p.get("want", 1)
            if type(within) is not int or within < 1 or not 0 <= want <= 1:
                raise ValueError(f"{key}: invalid within or want")
            kept, missed = self.score[key]
            value = want * kept / (kept + missed)
            if value > best and not holds(state, p["expect"]):
                best = value
                winner = dict(p, id=key, within=within)
        return winner

    def tick(self, state, propose):
        subject = state.get("subject", "")
        result = self.observe(subject, state)
        wake = "miss" if result and not result["kept"] else None
        bet = None
        proposals = propose(state)
        if proposals is not None:
            bet = self.choose(state, proposals)
            if bet:
                self.pending[subject].append(bet.copy())
            elif not wake:
                wake = "empty"
        return {"state": state, "result": result, "bet": bet, "wake": wake}

    def replay(self, events):
        pass
'''
        with tempfile.TemporaryDirectory() as td:
            d = _setup_work(td, spec["starter_propose"], embody_src=pipe_embody)
            res = tasks.run_task("delayed_multi_act", spec["train_seeds"][0], d)
            self.assertTrue(res["ok"])
            self.assertEqual(res["metrics"]["completed_jobs"], 120)
            self.assertEqual(res["metrics"]["tracked_completion_bets"], 120)
            self.assertEqual(res["metrics"]["missed_bets"], 0)
            self.assertEqual(res["score"], 1.0)

    def test_benchmark_markdown_rendering(self) -> None:
        self.assertEqual(benchmark._parse_tasks("all"), list(tasks.TASK_SPECS.keys()))
        self.assertEqual(benchmark._parse_tasks("regime_bandit,delayed_multi_act"), ["regime_bandit", "delayed_multi_act"])
        records = {
            ("delayed_multi_act", "FROZEN"): {
                "task": "delayed_multi_act",
                "arm": "FROZEN",
                "baseline_train_score": 0.333,
                "baseline_avg_ms": 1.1,
                "best_rev": "rev-001",
                "test_score": 0.333,
                "test_avg_ms": 1.1,
                "rollbacks": 1,
                "bytes_changed": {"self.py": 0, "embody.py": 0, "propose.py": 42},
                "diffs": {"self.py": "", "embody.py": "", "propose.py": "@@ diff @@"},
            },
            ("delayed_multi_act", "MUTABLE"): {
                "task": "delayed_multi_act",
                "arm": "MUTABLE",
                "baseline_train_score": 0.333,
                "baseline_avg_ms": 1.1,
                "best_rev": "rev-002",
                "test_score": 1.0,
                "test_avg_ms": 1.8,
                "rollbacks": 0,
                "bytes_changed": {"self.py": 0, "embody.py": 180, "propose.py": 0},
                "diffs": {
                    "self.py": "",
                    "embody.py": "--- rev-000/embody.py\n+++ rev-002/embody.py\n@@ -1 +1 @@\n-old\n+new\n",
                    "propose.py": "",
                },
            },
        }
        md = benchmark._render_markdown(["delayed_multi_act"], records, "TestModel", 3, 12.3)
        self.assertIn("+0.667", md)
        self.assertIn("embody.py (180B)", md)
        self.assertIn("```diff", md)
        self.assertIn("+++ rev-002/embody.py", md)


if __name__ == "__main__":
    unittest.main()
