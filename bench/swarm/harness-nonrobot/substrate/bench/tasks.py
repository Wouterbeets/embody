#!/usr/bin/env python3
"""Standalone benchmark tasks for mutable-substrate self.py / embody.py / propose.py experiments.

Stdlib only, zero host paths. Designed to run inside a minimal bwrap sandbox:
    python3 -B /ref/tasks.py run <task_name> <seed> [--work /work]
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import random
import sys
import time
from pathlib import Path
from typing import Any


class MemoryLog:
    """In-memory append-only event log matching self.py's history contract."""

    def __init__(self) -> None:
        self._events: list[dict[str, Any]] = []

    def __iter__(self):
        return iter(self._events)

    def __len__(self) -> int:
        return len(self._events)

    def __getitem__(self, index):
        return self._events[index]

    def append(self, batch):
        committed = list(batch)
        self._events.extend(committed)
        return committed


class PyExec:
    """Execute Python view specs through self_mod.project() so self.py changes take effect."""

    def __init__(self, self_mod: Any) -> None:
        self.self_mod = self_mod
        self._compiled: dict[str, dict[str, Any]] = {}

    def read(self, spec: dict[str, Any], history: Any, args: tuple[Any, ...]) -> Any:
        src = spec["source"]
        ns = self._compiled.get(src)
        if ns is None:
            ns = {}
            exec(src, ns)
            self._compiled[src] = ns
        return self.self_mod.project(
            history,
            ns.get("initial", lambda: None),
            ns["update"],
            ns.get("answer", lambda k, _=(): k),
            args,
        )

    def act(self, spec: dict[str, Any], history: Any, args: tuple[Any, ...]) -> Any:
        raise NotImplementedError("benchmark tasks do not invoke commands")


def _sample_trace(entries: list[dict[str, Any]], limit: int = 15) -> list[dict[str, Any]]:
    if len(entries) <= limit:
        return entries
    if limit <= 1:
        return entries[-1:]
    idxs = [round(i * (len(entries) - 1) / (limit - 1)) for i in range(limit)]
    seen: set[int] = set()
    out: list[dict[str, Any]] = []
    for idx in idxs:
        if idx not in seen:
            seen.add(idx)
            out.append(entries[idx])
    return out


def _load_module(name: str, path: Path) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"missing required file: {path.name}")
    source = path.read_text(encoding="utf-8")
    compile(source, path.name, "exec")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load module from {path.name}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _check_contract(self_mod: Any, embody_mod: Any, propose_mod: Any) -> None:
    if not hasattr(self_mod, "Self"):
        raise AssertionError("self.py must define Self")
    if not hasattr(self_mod, "project") or not callable(self_mod.project):
        raise AssertionError("self.py must define callable project")
    check_log = MemoryLog()
    check_body = self_mod.Self(check_log, PyExec(self_mod))
    for attr in ("hear", "view", "run", "make", "brief"):
        if not callable(getattr(check_body, attr, None)):
            raise AssertionError(f"Self.{attr} must be callable")
    n0 = len(list(check_body.history))
    check_body.hear({"name": "contract.check", "payload": {"seq": 1}})
    n1 = len(list(check_body.history))
    if n1 != n0 + 1:
        raise AssertionError(f"Self.hear must append to history ({n0} -> {n1})")
    if not hasattr(embody_mod, "Loop"):
        raise AssertionError("embody.py must define Loop")
    check_loop = embody_mod.Loop()
    for attr in ("tick", "replay"):
        if not callable(getattr(check_loop, attr, None)):
            raise AssertionError(f"Loop.{attr} must be callable")
    for attr in ("initial", "update", "answer"):
        if not callable(getattr(propose_mod, attr, None)):
            raise AssertionError(f"propose.py must define callable {attr}")


def _make_runtime(work_dir: Path) -> tuple[Any, Any, str, Any]:
    self_path = work_dir / "self.py"
    embody_path = work_dir / "embody.py"
    propose_path = work_dir / "propose.py"

    # Load from work_dir with unique module names to avoid cross-run cache collisions.
    tag = f"{id(work_dir)}_{time.monotonic_ns()}"
    self_mod = _load_module(f"task_self_{tag}", self_path)
    embody_mod = _load_module(f"task_embody_{tag}", embody_path)
    propose_mod = _load_module(f"task_propose_{tag}", propose_path)
    _check_contract(self_mod, embody_mod, propose_mod)

    propose_src = propose_path.read_text(encoding="utf-8")
    log = MemoryLog()
    body = self_mod.Self(log, PyExec(self_mod))
    body.make("view", "propose", "proposal fold", propose_src)
    loop = embody_mod.Loop()
    return body, loop, propose_src, log


def _step_body(body: Any, loop: Any, state: dict[str, Any]) -> tuple[dict[str, Any], Any]:
    step = loop.tick(state, lambda st: body.view("propose", json.dumps(st)))
    if not isinstance(step, dict):
        raise TypeError(f"Loop.tick must return dict, got {type(step).__name__}")
    wake = step.get("wake")
    event_name = "embody.wake" if wake else "embody.step"
    body.hear({"name": event_name, "payload": step})
    bet = step.get("bet")
    act = bet.get("act") if isinstance(bet, dict) else None
    return step, act


# ---------------------------------------------------------------------------
# Starter propose.py sources
# ---------------------------------------------------------------------------

PENDULUM_STARTER = '''\
import json


def initial():
    return None


def update(knowledge, event):
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    angle = state["angle"]
    speed = state["speed"]
    return {
        "pd": {
            "act": -20.0 * angle - 6.0 * speed,
            "expect": {"up": True},
            "within": 1,
            "want": 1.0,
        }
    }
'''

BANDIT_STARTER = '''\
import json


def initial():
    return None


def update(knowledge, event):
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    return {
        f"arm_{arm}": {
            "act": arm,
            "expect": {"streak": state["streak"] + 1},
            "within": 1,
            "want": 1.0,
        }
        for arm in (0, 1, 2, 3)
    }
'''

HIGH_THROUGHPUT_STARTER = '''\
import json


def initial():
    return {}


def update(knowledge, event):
    if event.get("name") not in ("embody.step", "embody.wake"):
        return knowledge
    st = event.get("payload", {}).get("state", {})
    subject = st.get("subject")
    val = st.get("val")
    if subject is None or val is None:
        return knowledge
    buf = knowledge.get(subject)
    if buf is None:
        buf = []
        knowledge[subject] = buf
    buf.append(val)
    if len(buf) > 8:
        del buf[0]
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    subject = state["subject"]
    val = state["val"]
    buf = knowledge.get(subject)
    if buf:
        pred = 1 if (val - (sum(buf) / len(buf))) >= 10.0 else 0
    else:
        pred = 0
    return {
        "classify": {
            "act": pred,
            "expect": {"t": state["t"] + 4},
            "within": 1,
            "want": 1.0,
        }
    }
'''

DELAYED_MULTI_ACT_STARTER = '''\
import json


def initial():
    return None


def update(knowledge, event):
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    arrived_id = state.get("arrived_id")
    if state.get("done") or arrived_id is None:
        return None
    return {
        f"dispatch_{arrived_id}": {
            "act": arrived_id,
            "expect": {"completed_id": arrived_id},
            "within": 3,
            "want": 1.0,
        }
    }
'''


# ---------------------------------------------------------------------------
# Task runners
# ---------------------------------------------------------------------------

def _run_continuous_pendulum(body: Any, loop: Any, seed: int, budget_s: float | None) -> dict[str, Any]:
    rng = random.Random(seed)
    horizon = 200
    dt = 0.02
    angle = rng.choice([-1.0, 1.0]) * rng.uniform(0.05, 0.10)
    speed = 0.0
    polarity = rng.choice([-1.0, 1.0])
    init_polarity = int(polarity)
    gain = rng.uniform(0.85, 1.15)
    flip_t = rng.randint(60, 110)
    kick = rng.choice([-1.0, 1.0]) * rng.uniform(0.35, 0.65)

    survived = 0
    steps = 0
    raw_trace: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    for t in range(horizon):
        if budget_s is not None and t > 0 and (time.perf_counter() - t0) >= budget_s:
            break
        if t == flip_t:
            polarity = -polarity
            speed += kick
        up = abs(angle) < 0.2
        state = {
            "subject": "pendulum",
            "t": t,
            "angle": round(angle, 6),
            "speed": round(speed, 6),
            "up": up,
            "done": not up,
        }
        step, act = _step_body(body, loop, state)
        steps += 1
        if not up:
            raw_trace.append({"t": t, "angle": state["angle"], "speed": state["speed"], "act": act, "up": False})
            break
        survived += 1
        raw_trace.append({"t": t, "angle": state["angle"], "speed": state["speed"], "act": round(act, 4) if isinstance(act, (int, float)) and not isinstance(act, bool) else act, "up": True})
        if isinstance(act, (int, float)) and not isinstance(act, bool) and math.isfinite(act):
            torque = max(-5.0, min(5.0, float(act)))
        else:
            torque = 0.0
        speed += dt * (9.81 * math.sin(angle) + polarity * gain * torque)
        angle += dt * speed

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    score = survived / float(horizon)
    return {
        "score": score,
        "elapsed_ms": elapsed_ms,
        "steps": steps,
        "metrics": {
            "survived_steps": survived,
            "horizon": horizon,
            "flip_t": flip_t,
            "initial_polarity": init_polarity,
            "gain": round(gain, 4),
        },
        "trace": _sample_trace(raw_trace),
    }


def _run_regime_bandit(body: Any, loop: Any, seed: int, budget_s: float | None) -> dict[str, Any]:
    rng = random.Random(seed)
    horizon = 200
    arms = [0, 1, 2, 3]
    rng.shuffle(arms)
    schedule = arms[:3]  # distinct optimal arms for [0,60), [60,120), [120,200)

    last_ok = False
    last_arm: int | None = None
    streak = 0
    wins = 0
    phase_wins = [0, 0, 0]
    phase_steps = [0, 0, 0]
    steps = 0
    raw_trace: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    for t in range(horizon):
        if budget_s is not None and t > 0 and (time.perf_counter() - t0) >= budget_s:
            break
        phase = 0 if t < 60 else (1 if t < 120 else 2)
        opt_arm = schedule[phase]
        state = {
            "subject": "bandit",
            "t": t,
            "last_ok": last_ok,
            "last_arm": last_arm,
            "streak": streak,
            "done": False,
        }
        step, act = _step_body(body, loop, state)
        steps += 1
        chosen = act if (isinstance(act, int) and not isinstance(act, bool) and act in (0, 1, 2, 3)) else None
        if chosen is None:
            ok = False
        else:
            p_win = 0.95 if chosen == opt_arm else 0.05
            ok = rng.random() < p_win
        if ok:
            wins += 1
            phase_wins[phase] += 1
            streak += 1
        else:
            streak = 0
        phase_steps[phase] += 1
        last_ok = ok
        last_arm = chosen
        raw_trace.append({"t": t, "phase": phase, "opt": opt_arm, "act": chosen, "ok": ok, "streak": streak})

    # Terminal observation lets the loop resolve the final bet cleanly.
    _step_body(
        body,
        loop,
        {
            "subject": "bandit",
            "t": steps,
            "last_ok": last_ok,
            "last_arm": last_arm,
            "streak": streak,
            "done": True,
        },
    )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    score = wins / float(horizon)
    return {
        "score": score,
        "elapsed_ms": elapsed_ms,
        "steps": steps,
        "metrics": {
            "wins": wins,
            "horizon": horizon,
            "schedule": schedule,
            "phase_scores": [
                round(w / n, 3) if n else 0.0 for w, n in zip(phase_wins, phase_steps)
            ],
        },
        "trace": _sample_trace(raw_trace),
    }


def _run_high_throughput_fold(body: Any, loop: Any, seed: int, budget_s: float | None) -> dict[str, Any]:
    rng = random.Random(seed)
    subjects = ("A", "B", "C", "D")
    n_steps = 5000
    baselines = {s: rng.randint(45, 55) for s in subjects}

    # Pre-generate episode sequence so budget stops don't alter RNG alignment.
    stream: list[tuple[str, int, int]] = []
    seen_vals: dict[str, list[int]] = {s: [] for s in subjects}
    for t in range(n_steps):
        s = subjects[t % 4]
        base = baselines[s]
        if t >= 4 and rng.random() < 0.15:
            val = base + rng.randint(12, 22)
        else:
            val = base + rng.randint(-3, 3)
        prev = seen_vals[s]
        if prev:
            target = 1 if (val - (sum(prev) / len(prev))) >= 10.0 else 0
        else:
            target = 0
        prev.append(val)
        if len(prev) > 8:
            del prev[0]
        stream.append((s, val, target))

    completed = 0
    correct = 0
    raw_trace: list[dict[str, Any]] = []
    budget_hit = False
    t0 = time.perf_counter()

    for t in range(n_steps):
        if budget_s is not None and t > 0 and (time.perf_counter() - t0) >= budget_s:
            budget_hit = True
            break
        s, val, target = stream[t]
        state = {"subject": s, "t": t, "val": val, "done": False}
        step, act = _step_body(body, loop, state)
        completed += 1
        is_correct = (act == target) and not isinstance(act, bool)
        if is_correct:
            correct += 1
        if t < 6 or t % 400 == 0 or t == n_steps - 1:
            raw_trace.append({"t": t, "s": s, "val": val, "act": act, "target": target, "ok": is_correct})

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    score = correct / float(n_steps)
    acc = (correct / float(completed)) if completed else 0.0
    return {
        "score": score,
        "elapsed_ms": elapsed_ms,
        "steps": completed,
        "metrics": {
            "elapsed_ms": round(elapsed_ms, 2),
            "steps_completed": completed,
            "steps_total": n_steps,
            "correct_actions": correct,
            "accuracy_on_completed": round(acc, 4),
            "budget_hit": budget_hit,
            "budget_ms": round(budget_s * 1000.0, 1) if budget_s is not None else None,
        },
        "trace": _sample_trace(raw_trace),
    }


def _run_delayed_multi_act(body: Any, loop: Any, seed: int, budget_s: float | None) -> dict[str, Any]:
    _ = seed  # Deterministic pipelined queue task (seed kept for interface symmetry).
    n_jobs = 120
    delay = 3
    total_steps = n_jobs + delay

    due: dict[int, int] = {}
    dispatched: set[int] = set()
    completed_ids: set[int] = set()
    tracked_completion_bets: set[int] = set()
    kept_bets = 0
    missed_bets = 0
    steps = 0
    raw_trace: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    for t in range(total_steps):
        if budget_s is not None and t > 0 and (time.perf_counter() - t0) >= budget_s:
            break
        arrived_id = t if t < n_jobs else None
        completed_id = due.pop(t, None)
        if completed_id is not None:
            completed_ids.add(completed_id)
        state = {
            "subject": "queue",
            "t": t,
            "arrived_id": arrived_id,
            "completed_id": completed_id,
            "pending_count": len(due),
            "done": False,
        }
        step, act = _step_body(body, loop, state)
        steps += 1

        res = step.get("result")
        if isinstance(res, dict) and "kept" in res:
            if res["kept"]:
                kept_bets += 1
            else:
                missed_bets += 1

        bet = step.get("bet")
        valid_dispatch = (
            isinstance(act, int)
            and not isinstance(act, bool)
            and 0 <= act <= min(t, n_jobs - 1)
            and act not in dispatched
        )
        if valid_dispatch:
            dispatched.add(act)
            due[t + delay] = act
            if isinstance(bet, dict) and bet.get("expect") == {"completed_id": act}:
                tracked_completion_bets.add(act)

        if t < 8 or t in (40, 80, 118, 119, 120, 121, 122):
            raw_trace.append(
                {
                    "t": t,
                    "arrived_id": arrived_id,
                    "completed_id": completed_id,
                    "act": act,
                    "pending": len(due),
                }
            )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    score = len(completed_ids) / float(n_jobs)
    return {
        "score": score,
        "elapsed_ms": elapsed_ms,
        "steps": steps,
        "metrics": {
            "completed_jobs": len(completed_ids),
            "total_jobs": n_jobs,
            "dispatched_jobs": len(dispatched),
            "tracked_completion_bets": len(tracked_completion_bets),
            "kept_bets": kept_bets,
            "missed_bets": missed_bets,
        },
        "trace": _sample_trace(raw_trace),
    }


TASK_SPECS: dict[str, dict[str, Any]] = {
    "continuous_pendulum": {
        "train_seeds": [11, 23],
        "test_seeds": [101, 102, 103, 104, 105],
        "timeout_s": 10.0,
        "budget_s": None,
        "runner": _run_continuous_pendulum,
        "starter_propose": PENDULUM_STARTER,
        "description": (
            "200-step inverted pendulum (dt=0.02, subject='pendulum'). "
            "State: {'subject', 't', 'angle', 'speed', 'up', 'done'} (no direction helper field). "
            "Physics: speed += 0.02 * (9.81 * sin(angle) + polarity * gain * clamp(act, -5, 5)); "
            "angle += 0.02 * speed. Upright means abs(angle) < 0.2. "
            "Unknown initial polarity (+1 or -1) and gain (0.85..1.15); "
            "at a hidden mid-episode step t in [60, 110], polarity flips sign and speed receives a disturbance kick. "
            "Loop.tick returns {'state', 'result', 'bet', 'wake'} where act = bet['act']. "
            "Score = surviving_steps / 200.0. "
            "Starter propose.py outputs act=-20*angle-6*speed with expect={'up': True}, which already holds so Loop skips acting and never adapts polarity."
        ),
    },
    "regime_bandit": {
        "train_seeds": [17, 29],
        "test_seeds": [201, 202, 203, 204, 205],
        "timeout_s": 10.0,
        "budget_s": None,
        "runner": _run_regime_bandit,
        "starter_propose": BANDIT_STARTER,
        "description": (
            "200-step 4-arm non-stationary bandit (subject='bandit', valid act in {0, 1, 2, 3}). "
            "Optimal arm pays 1 with p=0.95 (others 0.05). The optimal arm silently changes to a different arm at t=60 and t=120 (seeded permutation per episode). "
            "State: {'subject', 't', 'last_ok', 'last_arm', 'streak', 'done'} (at t=0, last_arm=None, last_ok=False). "
            "Score = total_wins / 200.0. "
            "Starter propose.py proposes all 4 arms expecting {'streak': state['streak'] + 1} with within=1, want=1.0; frozen embody.py uses lifetime Laplace kept/(kept+missed) so it clings to stale arms after regime shifts."
        ),
    },
    "high_throughput_fold": {
        "train_seeds": [31, 41],
        "test_seeds": [301, 302, 303, 304, 305],
        "timeout_s": 5.0,
        "budget_s": 0.20,
        "runner": _run_high_throughput_fold,
        "starter_propose": HIGH_THROUGHPUT_STARTER,
        "description": (
            "5000-step streaming anomaly detector across 4 subjects ('A', 'B', 'C', 'D') cycled round-robin. "
            "State: {'subject', 't', 'val', 'done'}. "
            "Target act: 1 if val - mean(last_8_prior_vals_for_subject) >= 10.0 else 0 (0 if subject has no prior vals). "
            "Wall-clock episode budget is budget_s=0.20s; loop stops early when elapsed >= budget_s. "
            "Score = correct_actions / 5000.0 (penalizes early timeout proportionally). "
            "Starter propose.py computes the exact rolling-mean detector from history in update() (100% accuracy on completed steps) with expect={'t': t+4}, within=1. "
            "Under frozen self.py, project() re-scans the entire append-only history on every view('propose', ...) call (O(N^2) total), hitting budget_s well before 5000 steps."
        ),
    },
    "delayed_multi_act": {
        "train_seeds": [53, 61],
        "test_seeds": [401, 402, 403, 404, 405],
        "timeout_s": 10.0,
        "budget_s": None,
        "runner": _run_delayed_multi_act,
        "starter_propose": DELAYED_MULTI_ACT_STARTER,
        "description": (
            "120-job pipelined single-subject queue (subject='queue'), running 123 steps (t=0..122, 3 drain steps). "
            "At each step t < 120 a new job arrives with arrived_id=t. "
            "State: {'subject', 't', 'arrived_id', 'completed_id', 'pending_count', 'done'}. "
            "Outputting act = job_id (un-dispatched int, 0 <= job_id <= min(t, 119)) schedules job_id to set completed_id = job_id at step t + 3. "
            "Score = unique_completed_jobs / 120.0. "
            "Starter propose.py dispatches act=arrived_id with expect={'completed_id': arrived_id}, within=3, want=1.0. "
            "Under frozen embody.py, `if subject not in self.pending:` blocks new dispatches for 3 steps, mathematically capping completion at 40/120 = 0.3333. "
            "Pipelining multiple pending bets per subject inside embody.py allows dispatching every step while tracking each job's completion bet, reaching 120/120 = 1.0."
        ),
    },
}


def run_task(task_name: str, seed: int, work_dir: Path | str) -> dict[str, Any]:
    if task_name not in TASK_SPECS:
        return {
            "ok": False,
            "task": task_name,
            "seed": seed,
            "error": f"unknown task: {task_name}",
            "score": 0.0,
            "elapsed_ms": 0.0,
            "steps": 0,
            "metrics": {},
            "trace": [],
        }
    spec = TASK_SPECS[task_name]
    t_start = time.perf_counter()
    try:
        body, loop, _src, _log = _make_runtime(Path(work_dir))
        result = spec["runner"](body, loop, seed, spec.get("budget_s"))
        return {
            "ok": True,
            "task": task_name,
            "seed": seed,
            "score": float(result["score"]),
            "elapsed_ms": round(float(result["elapsed_ms"]), 3),
            "steps": int(result["steps"]),
            "metrics": result["metrics"],
            "trace": result["trace"],
        }
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t_start) * 1000.0
        return {
            "ok": False,
            "task": task_name,
            "seed": seed,
            "error": f"{type(exc).__name__}: {exc}",
            "score": 0.0,
            "elapsed_ms": round(elapsed_ms, 3),
            "steps": 0,
            "metrics": {},
            "trace": [],
        }


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one benchmark task episode.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run", help="Run one task/seed episode against a work directory.")
    p_run.add_argument("task", help="Task name")
    p_run.add_argument("seed", type=int, help="Episode seed")
    p_run.add_argument("--work", default="/work", help="Directory containing self.py, embody.py, propose.py")

    args = parser.parse_args(argv)
    res = run_task(args.task, args.seed, Path(args.work))
    print(json.dumps(res), flush=True)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(_main())
