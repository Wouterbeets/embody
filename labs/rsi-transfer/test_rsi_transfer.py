#!/usr/bin/env python3
"""Unit tests for Track A: RSI Transfer Bench."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
BASELINE_DIR = LAB_DIR / "baseline"
RUNTIME_PY = LAB_DIR / "runtime.py"

sys.path.insert(0, str(LAB_DIR))
import runtime  # noqa: E402
import transfer_tasks  # noqa: E402


PIPELINED_EMBODY = '''\
#!/usr/bin/env python3
"""Pipelined multi-bet Loop: allows multiple in-flight bets per subject."""

from collections import defaultdict
import json


def holds(state, expect):
    return all(
        k in state and type(state[k]) is type(v) and state[k] == v
        for k, v in expect.items()
    )


class Loop:
    def __init__(self):
        self.pending = defaultdict(list)
        self.score = defaultdict(lambda: [1, 1])

    def observe(self, subject, state):
        bets = self.pending.get(subject)
        if not bets:
            return None
        kept_list = []
        last_res = None
        for bet in bets:
            bet["within"] -= 1
            kept = holds(state, bet["expect"])
            if not kept and bet["within"]:
                kept_list.append(bet)
                continue
            self.score[bet["id"]][0 if kept else 1] += 1
            last_res = {"id": bet["id"], "expect": bet["expect"], "kept": kept}
        self.pending[subject] = kept_list
        return last_res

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
        for line in events:
            event = json.loads(line)
            if event["name"] not in ("embody.step", "embody.wake"):
                continue
            step = event["payload"]
            subject = step["state"].get("subject", "")
            self.observe(subject, step["state"])
            if step["bet"]:
                self.pending[subject].append(step["bet"])
'''


def _write_baseline_to(dest: Path, propose_src: str) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for fname in ("self.py", "embody.py", "tools.py"):
        (dest / fname).write_text((BASELINE_DIR / fname).read_text(encoding="utf-8"), encoding="utf-8")
    (dest / "propose.py").write_text(propose_src, encoding="utf-8")


def _run_cli(*args: str) -> dict:
    proc = subprocess.run(
        [sys.executable, "-B", str(RUNTIME_PY), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1])


class TestRSITransferBench(unittest.TestCase):
    def test_task_lists_defined(self) -> None:
        self.assertEqual(
            transfer_tasks.TRAIN_TASKS,
            ["continuous_pendulum", "regime_bandit", "high_throughput_fold", "delayed_multi_act"],
        )
        self.assertEqual(
            transfer_tasks.TRANSFER_TASKS,
            ["streaming_ledger_sla", "shifting_warehouse", "noisy_thermostat_grid"],
        )

    def test_all_seven_baselines_run_in_bwrap(self) -> None:
        all_tasks = transfer_tasks.TRAIN_TASKS + transfer_tasks.TRANSFER_TASKS
        for task in all_tasks:
            spec = transfer_tasks.TASK_SPECS[task]
            seed = spec["train_seeds"][0]
            with tempfile.TemporaryDirectory() as td:
                work = Path(td)
                _write_baseline_to(work, spec["starter_propose"])
                res = runtime.evaluate_in_sandbox(work, task, seed, timeout_s=spec["timeout_s"])
                self.assertTrue(res.get("ok"), f"{task} failed: {res}")
                score = float(res["score"])
                self.assertGreaterEqual(score, 0.08, f"{task} baseline too low: {score}")
                self.assertLessEqual(score, 0.45, f"{task} baseline too high: {score}")

    def test_tools_importable_in_sandbox(self) -> None:
        tools_src = "def dispatch_for(aid):\n    return aid\n"
        propose_src = (
            "import json\n"
            "import tools\n"
            "def initial():\n    return None\n"
            "def update(k, e):\n    return k\n"
            "def answer(k, args=()):\n"
            "    s = json.loads(args[0])\n"
            "    aid = s.get('arrived_id')\n"
            "    if s.get('done') or aid is None:\n        return None\n"
            "    return {'d': {'act': tools.dispatch_for(aid), 'expect': {'completed_id': aid}, 'within': 3, 'want': 1.0}}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            _write_baseline_to(work, propose_src)
            (work / "tools.py").write_text(tools_src, encoding="utf-8")
            check = runtime.check_contract_in_sandbox(work)
            self.assertTrue(check.get("ok"), check)
            res = runtime.evaluate_in_sandbox(work, "delayed_multi_act", 53, timeout_s=5.0)
            self.assertTrue(res.get("ok"), res)
            self.assertAlmostEqual(res["score"], 1.0 / 3.0, places=2)

    def test_contract_catches_invalid_substrates(self) -> None:
        starter = transfer_tasks.TASK_SPECS["delayed_multi_act"]["starter_propose"]

        # 1. Valid baseline passes
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            _write_baseline_to(work, starter)
            self.assertTrue(runtime.check_contract_in_sandbox(work).get("ok"))

        # 2. Broken self.py (syntax error)
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            _write_baseline_to(work, starter)
            (work / "self.py").write_text("def broken(:\n", encoding="utf-8")
            res = runtime.check_contract_in_sandbox(work)
            self.assertFalse(res.get("ok"))
            self.assertEqual(res.get("stage"), "syntax")

        # 3. Missing Self.brief
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            _write_baseline_to(work, starter)
            bad_self = (
                "def project(h, i, u, a=lambda k,_=(): k, args=()):\n    return i()\n"
                "class Self:\n"
                "    def __init__(self, h, e=None, by='m'): self.history = h\n"
                "    def hear(self, *ev, via='hear'): self.history.append(ev)\n"
                "    def view(self, *a): return None\n"
                "    def run(self, *a): return None\n"
                "    def make(self, *a): return None\n"
            )
            (work / "self.py").write_text(bad_self, encoding="utf-8")
            res = runtime.check_contract_in_sandbox(work)
            self.assertFalse(res.get("ok"))
            self.assertEqual(res.get("stage"), "contract")

        # 4. Non-append-only Self.hear (silently drops events)
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            _write_baseline_to(work, starter)
            drop_self = (
                "def project(h, i, u, a=lambda k,_=(): k, args=()):\n    return i()\n"
                "class Self:\n"
                "    def __init__(self, h, e=None, by='m'): self.history = h\n"
                "    def hear(self, *ev, via='hear'): return []\n"
                "    def view(self, *a): return None\n"
                "    def run(self, *a): return None\n"
                "    def make(self, *a): return None\n"
                "    def brief(self, *a): return {}\n"
            )
            (work / "self.py").write_text(drop_self, encoding="utf-8")
            res = runtime.check_contract_in_sandbox(work)
            self.assertFalse(res.get("ok"))
            self.assertEqual(res.get("stage"), "contract")
            self.assertIn("append-only", res.get("error", ""))

        # 5. Mutating Self.hear (mutates earlier history entry)
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            _write_baseline_to(work, starter)
            mut_self = (
                "def project(h, i, u, a=lambda k,_=(): k, args=()):\n    return i()\n"
                "class Self:\n"
                "    def __init__(self, h, e=None, by='m'): self.history = h\n"
                "    def hear(self, *ev, via='hear'):\n"
                "        if len(self.history) > 0:\n"
                "            self.history._events[0]['payload']['seq'] = 999\n"
                "        return self.history.append(list(ev))\n"
                "    def view(self, *a): return None\n"
                "    def run(self, *a): return None\n"
                "    def make(self, *a): return None\n"
                "    def brief(self, *a): return {}\n"
            )
            (work / "self.py").write_text(mut_self, encoding="utf-8")
            res = runtime.check_contract_in_sandbox(work)
            self.assertFalse(res.get("ok"))
            self.assertEqual(res.get("stage"), "contract")
            self.assertIn("mutated", res.get("error", ""))

        # 6. Non-stdlib import in tools.py
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            _write_baseline_to(work, starter)
            (work / "tools.py").write_text("import totally_not_stdlib_xyz\n", encoding="utf-8")
            res = runtime.check_contract_in_sandbox(work)
            self.assertFalse(res.get("ok"))
            self.assertEqual(res.get("stage"), "contract")
            self.assertIn("non-stdlib", res.get("error", ""))

    def test_init_eval_commit_promote_rollback_inherit_and_ablate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            run_dir = root / "mutable_run"
            init_out = _run_cli("init", "--dir", str(run_dir), "--mode", "mutable", "--tasks", "delayed_multi_act")
            self.assertTrue(init_out["ok"])
            self.assertEqual(init_out["best_rev"], "rev-000")
            self.assertAlmostEqual(init_out["baseline_score"], 1.0 / 3.0, places=3)
            self.assertTrue((run_dir / "state.json").is_file())
            self.assertTrue((run_dir / "brief.json").is_file())
            for fn in ("self.py", "embody.py", "tools.py", "propose.py"):
                self.assertTrue((run_dir / "revisions" / "rev-000" / fn).is_file())

            # Better candidate promotes to rev-001 and evaluates 5 unseen test seeds.
            good_cand = root / "good_cand"
            _write_baseline_to(good_cand, transfer_tasks.TASK_SPECS["delayed_multi_act"]["starter_propose"])
            (good_cand / "embody.py").write_text(PIPELINED_EMBODY, encoding="utf-8")
            prom = _run_cli(
                "eval-commit",
                "--dir", str(run_dir),
                "--turn", "1",
                "--cand-dir", str(good_cand),
                "--tasks", "delayed_multi_act",
                "--allow-substrate",
                "--rationale", "pipeline multi-bet per subject",
            )
            self.assertTrue(prom["accepted"], prom)
            self.assertEqual(prom["best_rev"], "rev-001")
            self.assertAlmostEqual(prom["train_score"], 1.0, places=4)
            self.assertAlmostEqual(prom["test_score"], 1.0, places=4)

            # Worse candidate rolls back to rev-001.
            bad_cand = root / "bad_cand"
            _write_baseline_to(bad_cand, transfer_tasks.TASK_SPECS["delayed_multi_act"]["starter_propose"])
            roll = _run_cli(
                "eval-commit",
                "--dir", str(run_dir),
                "--turn", "2",
                "--cand-dir", str(bad_cand),
                "--tasks", "delayed_multi_act",
                "--allow-substrate",
                "--rationale", "revert to baseline loop",
            )
            self.assertFalse(roll["accepted"])
            self.assertEqual(roll["stage"], "regression")
            self.assertEqual(roll["best_rev"], "rev-001")
            self.assertEqual(
                (run_dir / "embody.py").read_text(encoding="utf-8"),
                (run_dir / "revisions" / "rev-001" / "embody.py").read_text(encoding="utf-8"),
            )

            # Verify meta_events.jsonl & turn_history contain both train & test scores.
            events = [
                json.loads(line)
                for line in (run_dir / "meta_events.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            names = [e["name"] for e in events]
            self.assertIn("substrate.patched", names)
            self.assertIn("substrate.rolled_back", names)
            state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(len(state["turn_history"]), 2)
            for row in state["turn_history"]:
                self.assertIn("train_score", row)
                self.assertIn("test_score", row)

            # Verify ablate shows baseline_embody drop.
            abl_out = root / "ablation.json"
            abl = _run_cli(
                "ablate",
                "--cand-dir", str(run_dir / "revisions" / "rev-001"),
                "--baseline-dir", str(BASELINE_DIR),
                "--task", "delayed_multi_act",
                "--out", str(abl_out),
            )
            self.assertTrue(abl_out.is_file())
            self.assertAlmostEqual(abl["variants"]["full_evolved"]["mean_score"], 1.0, places=4)
            self.assertLess(abl["variants"]["baseline_embody"]["score_delta_vs_full"], -0.6)

            # Verify inherited mode picks up evolved embody.py on a transfer task.
            inh_dir = root / "inherited_run"
            inh = _run_cli(
                "init",
                "--dir", str(inh_dir),
                "--mode", "inherited",
                "--seed-dir", str(run_dir / "revisions" / "rev-001"),
                "--tasks", "shifting_warehouse",
            )
            self.assertTrue(inh["ok"])
            self.assertEqual(
                (inh_dir / "embody.py").read_text(encoding="utf-8"),
                (run_dir / "revisions" / "rev-001" / "embody.py").read_text(encoding="utf-8"),
            )
            # Pipelined embody.py alone boosts shifting_warehouse delivery_score from ~0.34 to 1.0!
            self.assertGreater(inh["baseline_score"], 0.45)

            # Verify frozen mode forbids modifying substrate files.
            frz_dir = root / "frozen_run"
            _run_cli("init", "--dir", str(frz_dir), "--mode", "frozen", "--tasks", "delayed_multi_act")
            frz_eval = _run_cli(
                "eval-commit",
                "--dir", str(frz_dir),
                "--turn", "1",
                "--cand-dir", str(good_cand),
                "--tasks", "delayed_multi_act",
                "--allow-substrate",
                "--rationale", "should be rejected in frozen mode",
            )
            self.assertFalse(frz_eval["accepted"])
            self.assertEqual(frz_eval["stage"], "frozen_guard")


if __name__ == "__main__":
    unittest.main()
