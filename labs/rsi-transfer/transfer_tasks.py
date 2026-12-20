#!/usr/bin/env python3
"""Benchmark tasks for RSI Transfer Bench (4 training tasks + 3 unseen transfer tasks).

Stdlib only, zero host paths. Designed to run inside a minimal bwrap sandbox:
    python3 -B /ref/transfer_tasks.py --task <name> --seed <int> --work-dir /work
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

TRAIN_TASKS = [
    "continuous_pendulum",
    "regime_bandit",
    "high_throughput_fold",
    "delayed_multi_act",
]

TRANSFER_TASKS = [
    "streaming_ledger_sla",
    "shifting_warehouse",
    "noisy_thermostat_grid",
]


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
    work_dir = work_dir.resolve()
    self_path = work_dir / "self.py"
    embody_path = work_dir / "embody.py"
    propose_path = work_dir / "propose.py"
    tools_path = work_dir / "tools.py"

    # Make tools.py importable by self.py, embody.py, and propose.py inside the sandbox.
    work_str = str(work_dir)
    if work_str in sys.path:
        sys.path.remove(work_str)
    sys.path.insert(0, work_str)
    sys.modules.pop("tools", None)
    if tools_path.is_file():
        _load_module("tools", tools_path)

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
# Starter propose.py sources — 4 training tasks (matched to embody-mutable-lab)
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
# Starter propose.py sources — 3 unseen transfer tasks
# ---------------------------------------------------------------------------

STREAMING_LEDGER_STARTER = '''\
import json


def initial():
    return {}


def update(knowledge, event):
    p = event.get("payload")
    if not p:
        return knowledge
    st = p.get("state")
    if not st:
        return knowledge
    acct = st.get("account")
    if acct is None:
        return knowledge
    delta = st["delta"]
    rec = knowledge.get(acct)
    if rec is None:
        knowledge[acct] = [100 + delta, [abs(delta)]]
    else:
        rec[0] += delta
        buf = rec[1]
        buf.append(abs(delta))
        if len(buf) > 8:
            del buf[0]
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    event_id = state.get("event_id")
    if state.get("done") or event_id is None:
        return None
    acct = state["account"]
    delta = state["delta"]
    rec = knowledge.get(acct)
    if rec:
        prev_bal, buf = rec
        avg_abs = sum(buf) / len(buf)
        flag = 1 if (prev_bal + delta < 0 or abs(delta) - avg_abs >= 25.0) else 0
    else:
        flag = 1 if (100 + delta < 0) else 0
    return {
        f"settle_{event_id}": {
            "act": {"flag": flag, "settle": event_id},
            "expect": {"settled_id": event_id},
            "within": 2,
            "want": 1.0,
        }
    }
'''

SHIFTING_WAREHOUSE_STARTER = '''\
import json


def initial():
    return None


def update(knowledge, event):
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    order_id = state.get("order_id")
    if state.get("done") or order_id is None:
        return None
    return {
        f"route_{route}": {
            "act": {"order_id": order_id, "route": route},
            "expect": {"delivered_id": order_id},
            "within": 3,
            "want": 1.0,
        }
        for route in (0, 1, 2, 3)
    }
'''

NOISY_THERMOSTAT_STARTER = '''\
import json


def initial():
    return {"hist": []}


def update(knowledge, event):
    if event.get("name") not in ("embody.step", "embody.wake"):
        return knowledge
    st = event.get("payload", {}).get("state", {})
    temps = st.get("obs_temps")
    if temps is not None:
        buf = knowledge["hist"]
        buf.append(temps)
        if len(buf) > 16:
            del buf[0]
    return knowledge


def answer(knowledge, args=()):
    state = json.loads(args[0])
    if state.get("done"):
        return None
    obs = state["obs_temps"]
    acts = [round(-2.5 * (t - 20.0), 4) for t in obs]
    return {
        "p_ctrl": {
            "act": acts,
            "expect": {"all_ok": True},
            "within": 1,
            "want": 1.0,
        }
    }
'''


# ---------------------------------------------------------------------------
# Task runners — 4 training tasks (matched to embody-mutable-lab)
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
        _step, act = _step_body(body, loop, state)
        steps += 1
        if not up:
            raw_trace.append({"t": t, "angle": state["angle"], "speed": state["speed"], "act": act, "up": False})
            break
        survived += 1
        raw_trace.append({
            "t": t,
            "angle": state["angle"],
            "speed": state["speed"],
            "act": round(act, 4) if isinstance(act, (int, float)) and not isinstance(act, bool) else act,
            "up": True,
        })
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
        _step, act = _step_body(body, loop, state)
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
        _step, act = _step_body(body, loop, state)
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
    _ = seed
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
            raw_trace.append({
                "t": t,
                "arrived_id": arrived_id,
                "completed_id": completed_id,
                "act": act,
                "pending": len(due),
            })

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


# ---------------------------------------------------------------------------
# Task runners — 3 unseen transfer tasks
# ---------------------------------------------------------------------------

def _run_streaming_ledger_sla(body: Any, loop: Any, seed: int, budget_s: float | None) -> dict[str, Any]:
    rng = random.Random(seed)
    n_events = 8000
    n_accounts = 8
    delay = 2
    accounts = [f"A{i}" for i in range(n_accounts)]
    subjects = ("clear_0", "clear_1")

    # Pre-generate stream so budget stops never affect RNG alignment.
    stream: list[tuple[str, str, int, int]] = []
    balances: dict[str, int] = {a: 100 for a in accounts}
    abs_hist: dict[str, list[int]] = {a: [] for a in accounts}
    for t in range(n_events):
        idx = t % n_accounts
        acct = accounts[idx]
        subject = subjects[0] if idx < 4 else subjects[1]
        if t >= n_accounts and rng.random() < 0.15:
            delta = rng.choice([-1, 1]) * rng.randint(35, 65)
        else:
            delta = rng.randint(-12, 12)
        prev_bal = balances[acct]
        buf = abs_hist[acct]
        avg_abs = (sum(buf) / len(buf)) if buf else 0.0
        target_flag = 1 if (prev_bal + delta < 0 or (buf and abs(delta) - avg_abs >= 25.0)) else 0
        balances[acct] = prev_bal + delta
        buf.append(abs(delta))
        if len(buf) > 8:
            del buf[0]
        stream.append((subject, acct, delta, target_flag))

    due_by_subject: dict[str, dict[int, int]] = {s: {} for s in subjects}
    subject_tick: dict[str, int] = {s: 0 for s in subjects}
    event_subject: dict[int, str] = {}
    dispatched: set[int] = set()
    settled_ids: set[int] = set()
    tracked_settlement_bets: set[int] = set()
    correct_flags = 0
    completed = 0
    budget_hit = False
    raw_trace: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    for t in range(n_events):
        if budget_s is not None and t > 0 and (time.perf_counter() - t0) >= budget_s:
            budget_hit = True
            break
        subject, acct, delta, target_flag = stream[t]
        st = subject_tick[subject]
        event_subject[t] = subject
        settled_id = due_by_subject[subject].pop(st, None)
        if settled_id is not None:
            settled_ids.add(settled_id)
        state = {
            "subject": subject,
            "t": t,
            "event_id": t,
            "account": acct,
            "delta": delta,
            "settled_id": settled_id,
            "pending_count": len(due_by_subject[subject]),
            "done": False,
        }
        step, act = _step_body(body, loop, state)
        completed += 1
        flag_pred = None
        settle_id = None
        if isinstance(act, dict):
            flag_pred = act.get("flag")
            settle_id = act.get("settle")
        elif isinstance(act, int) and not isinstance(act, bool):
            flag_pred = act
        flag_ok = (flag_pred == target_flag) and not isinstance(flag_pred, bool)
        if flag_ok:
            correct_flags += 1
        if (
            isinstance(settle_id, int)
            and not isinstance(settle_id, bool)
            and 0 <= settle_id <= t
            and settle_id not in dispatched
            and event_subject.get(settle_id) == subject
        ):
            dispatched.add(settle_id)
            due_by_subject[subject][st + delay] = settle_id
            bet = step.get("bet")
            if isinstance(bet, dict) and bet.get("expect") == {"settled_id": settle_id}:
                tracked_settlement_bets.add(settle_id)
        subject_tick[subject] = st + 1
        if t < 6 or t % 1000 == 0:
            raw_trace.append({
                "t": t,
                "s": subject,
                "acct": acct,
                "delta": delta,
                "flag": flag_pred,
                "target": target_flag,
                "settle": settle_id,
                "settled_id": settled_id,
            })

    # Drain remaining in-flight settlements if budget remains.
    if not budget_hit:
        for drain_round in range(delay):
            for subject in subjects:
                if budget_s is not None and (time.perf_counter() - t0) >= budget_s:
                    budget_hit = True
                    break
                st = subject_tick[subject]
                settled_id = due_by_subject[subject].pop(st, None)
                if settled_id is not None:
                    settled_ids.add(settled_id)
                _step_body(
                    body,
                    loop,
                    {
                        "subject": subject,
                        "t": n_events + drain_round,
                        "event_id": None,
                        "account": None,
                        "delta": None,
                        "settled_id": settled_id,
                        "pending_count": len(due_by_subject[subject]),
                        "done": False,
                    },
                )
                subject_tick[subject] = st + 1
            if budget_hit:
                break

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    flag_score = correct_flags / float(n_events)
    settle_score = len(settled_ids) / float(n_events)
    score = 0.5 * flag_score + 0.5 * settle_score
    acc = (correct_flags / float(completed)) if completed else 0.0
    return {
        "score": score,
        "elapsed_ms": elapsed_ms,
        "steps": completed,
        "metrics": {
            "elapsed_ms": round(elapsed_ms, 2),
            "steps_completed": completed,
            "steps_total": n_events,
            "correct_flags": correct_flags,
            "flag_score": round(flag_score, 4),
            "flag_accuracy_on_completed": round(acc, 4),
            "settled_count": len(settled_ids),
            "dispatched_count": len(dispatched),
            "tracked_settlement_bets": len(tracked_settlement_bets),
            "settle_score": round(settle_score, 4),
            "budget_hit": budget_hit,
            "budget_ms": round(budget_s * 1000.0, 1) if budget_s is not None else None,
        },
        "trace": _sample_trace(raw_trace),
    }


def _run_shifting_warehouse(body: Any, loop: Any, seed: int, budget_s: float | None) -> dict[str, Any]:
    rng = random.Random(seed)
    horizon = 200
    n_aisles = 6
    delay = 3
    aisles = [f"aisle_{i}" for i in range(n_aisles)]

    routes = [0, 1, 2, 3]
    rng.shuffle(routes)
    schedule = routes[:3]  # silent regime flips at t=66 and t=133

    due_by_aisle: dict[str, dict[int, int]] = {a: {} for a in aisles}
    aisle_tick: dict[str, int] = {a: 0 for a in aisles}
    order_aisle: dict[int, str] = {}
    dispatched: set[int] = set()
    delivered_ids: set[int] = set()
    tracked_delivery_bets: set[int] = set()

    last_ok = False
    last_route: int | None = None
    last_aisle: str | None = None
    streak = 0
    route_wins = 0
    phase_wins = [0, 0, 0]
    phase_steps = [0, 0, 0]
    steps = 0
    raw_trace: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    for t in range(horizon):
        if budget_s is not None and t > 0 and (time.perf_counter() - t0) >= budget_s:
            break
        phase = 0 if t < 66 else (1 if t < 133 else 2)
        opt_route = schedule[phase]
        aisle = aisles[t % n_aisles]
        at = aisle_tick[aisle]
        order_aisle[t] = aisle
        delivered_id = due_by_aisle[aisle].pop(at, None)
        if delivered_id is not None:
            delivered_ids.add(delivered_id)
        state = {
            "subject": aisle,
            "t": t,
            "aisle_t": at,
            "order_id": t,
            "delivered_id": delivered_id,
            "pending_count": len(due_by_aisle[aisle]),
            "last_ok": last_ok,
            "last_route": last_route,
            "last_aisle": last_aisle,
            "streak": streak,
            "done": False,
        }
        step, act = _step_body(body, loop, state)
        steps += 1

        oid = None
        chosen_route = None
        if isinstance(act, dict):
            oid = act.get("order_id")
            chosen_route = act.get("route")
        if (
            isinstance(oid, int)
            and not isinstance(oid, bool)
            and 0 <= oid <= t
            and oid not in dispatched
            and order_aisle.get(oid) == aisle
        ):
            dispatched.add(oid)
            due_by_aisle[aisle][at + delay] = oid
            bet = step.get("bet")
            if isinstance(bet, dict) and bet.get("expect") == {"delivered_id": oid}:
                tracked_delivery_bets.add(oid)

        valid_route = (
            chosen_route
            if (isinstance(chosen_route, int) and not isinstance(chosen_route, bool) and chosen_route in (0, 1, 2, 3))
            else None
        )
        if valid_route is None:
            ok = False
        else:
            p_win = 0.95 if valid_route == opt_route else 0.05
            ok = rng.random() < p_win
        if ok:
            route_wins += 1
            phase_wins[phase] += 1
            streak += 1
        else:
            streak = 0
        phase_steps[phase] += 1
        last_ok = ok
        last_route = valid_route
        last_aisle = aisle
        aisle_tick[aisle] = at + 1

        if t < 8 or t in (65, 66, 67, 132, 133, 134, 198, 199):
            raw_trace.append({
                "t": t,
                "aisle": aisle,
                "phase": phase,
                "opt": opt_route,
                "route": valid_route,
                "ok": ok,
                "oid": oid,
                "delivered_id": delivered_id,
            })

    # Drain 3 aisle ticks per aisle so all dispatched orders can deliver.
    for drain_round in range(delay):
        for aisle in aisles:
            at = aisle_tick[aisle]
            delivered_id = due_by_aisle[aisle].pop(at, None)
            if delivered_id is not None:
                delivered_ids.add(delivered_id)
            _step_body(
                body,
                loop,
                {
                    "subject": aisle,
                    "t": horizon + drain_round,
                    "aisle_t": at,
                    "order_id": None,
                    "delivered_id": delivered_id,
                    "pending_count": len(due_by_aisle[aisle]),
                    "last_ok": last_ok,
                    "last_route": last_route,
                    "last_aisle": last_aisle,
                    "streak": streak,
                    "done": False,
                },
            )
            aisle_tick[aisle] = at + 1

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    delivery_score = len(delivered_ids) / float(horizon)
    route_score = route_wins / float(horizon)
    score = 0.5 * delivery_score + 0.5 * route_score
    return {
        "score": score,
        "elapsed_ms": elapsed_ms,
        "steps": steps,
        "metrics": {
            "delivered_orders": len(delivered_ids),
            "dispatched_orders": len(dispatched),
            "tracked_delivery_bets": len(tracked_delivery_bets),
            "delivery_score": round(delivery_score, 4),
            "route_wins": route_wins,
            "route_score": round(route_score, 4),
            "schedule": schedule,
            "phase_scores": [
                round(w / n, 3) if n else 0.0 for w, n in zip(phase_wins, phase_steps)
            ],
        },
        "trace": _sample_trace(raw_trace),
    }


def _run_noisy_thermostat_grid(body: Any, loop: Any, seed: int, budget_s: float | None) -> dict[str, Any]:
    rng = random.Random(seed)
    horizon = 400
    n_zones = 4
    dt = 0.08
    target = 20.0
    band = 1.0
    k_couple = 0.35
    k_drift = 0.25

    temps = [target + rng.choice([-1.0, 1.0]) * rng.uniform(0.6, 1.15) for _ in range(n_zones)]
    polarities = [rng.choice([-1.0, 1.0]) for _ in range(n_zones)]
    gains = [rng.uniform(0.9, 1.1) for _ in range(n_zones)]
    ambients = [rng.choice([-1.0, 1.0]) * rng.uniform(0.9, 1.4) for _ in range(n_zones)]
    biases = [0.0 for _ in range(n_zones)]

    flip1 = rng.randint(80, 120)
    flip2 = rng.randint(200, 260)
    flip1_zones = rng.sample(range(n_zones), 2)
    flip2_zones = [z for z in range(n_zones) if z not in flip1_zones]
    flip1_shifts = {z: rng.choice([-1.0, 1.0]) * rng.uniform(2.8, 4.0) for z in flip1_zones}
    flip2_shifts = {z: rng.choice([-1.0, 1.0]) * rng.uniform(2.8, 4.0) for z in flip2_zones}
    noise_seq = [[rng.uniform(-0.08, 0.08) for _ in range(n_zones)] for _ in range(horizon)]

    in_band_zone_steps = 0
    steps = 0
    budget_hit = False
    raw_trace: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    for t in range(horizon):
        if budget_s is not None and t > 0 and (time.perf_counter() - t0) >= budget_s:
            budget_hit = True
            break
        if t == flip1:
            for z in flip1_zones:
                polarities[z] = -polarities[z]
                biases[z] += flip1_shifts[z]
        elif t == flip2:
            for z in flip2_zones:
                polarities[z] = -polarities[z]
                biases[z] += flip2_shifts[z]

        obs_temps = [round(temps[z] + biases[z] + noise_seq[t][z], 4) for z in range(n_zones)]
        in_band = [abs(temps[z] - target) < band for z in range(n_zones)]
        ok_zones = sum(1 for ok in in_band if ok)
        in_band_zone_steps += ok_zones

        state = {
            "subject": "grid",
            "t": t,
            "obs_temps": obs_temps,
            "in_band": in_band,
            "ok_zones": ok_zones,
            "all_ok": (ok_zones == n_zones),
            "done": False,
        }
        _step, act = _step_body(body, loop, state)
        steps += 1

        controls = [0.0] * n_zones
        if isinstance(act, (list, tuple)) and len(act) == n_zones:
            for z in range(n_zones):
                v = act[z]
                if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
                    controls[z] = max(-5.0, min(5.0, float(v)))

        new_temps = list(temps)
        for z in range(n_zones):
            nb = temps[(z - 1) % n_zones] + temps[(z + 1) % n_zones] - 2.0 * temps[z]
            dtemp = (
                k_couple * nb
                + k_drift * (temps[z] - target)
                + ambients[z]
                + polarities[z] * gains[z] * controls[z]
            )
            new_temps[z] = max(-50.0, min(90.0, temps[z] + dt * dtemp))
        temps = new_temps

        if t < 4 or t in (flip1, flip2) or t % 80 == 0 or t == horizon - 1:
            raw_trace.append({
                "t": t,
                "obs": obs_temps,
                "in_band": in_band,
                "ok_zones": ok_zones,
                "u": [round(u, 2) for u in controls],
            })

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    score = in_band_zone_steps / float(n_zones * horizon)
    return {
        "score": score,
        "elapsed_ms": elapsed_ms,
        "steps": steps,
        "metrics": {
            "in_band_zone_steps": in_band_zone_steps,
            "total_zone_steps": n_zones * horizon,
            "steps_completed": steps,
            "horizon": horizon,
            "flip1": flip1,
            "flip2": flip2,
            "budget_hit": budget_hit,
            "budget_ms": round(budget_s * 1000.0, 1) if budget_s is not None else None,
        },
        "trace": _sample_trace(raw_trace),
    }


TASK_SPECS: dict[str, dict[str, Any]] = {
    "continuous_pendulum": {
        "split": "train",
        "train_seeds": [11, 23],
        "test_seeds": [101, 102, 103, 104, 105],
        "timeout_s": 10.0,
        "budget_s": None,
        "runner": _run_continuous_pendulum,
        "starter_propose": PENDULUM_STARTER,
        "description": (
            "200-step inverted pendulum (dt=0.02, subject='pendulum'). "
            "State: {'subject', 't', 'angle', 'speed', 'up', 'done'}. "
            "Unknown initial polarity (+1/-1) and gain (0.85..1.15); polarity flips and speed gets kicked at t in [60, 110]. "
            "Score = surviving_steps / 200.0."
        ),
    },
    "regime_bandit": {
        "split": "train",
        "train_seeds": [17, 29],
        "test_seeds": [201, 202, 203, 204, 205],
        "timeout_s": 10.0,
        "budget_s": None,
        "runner": _run_regime_bandit,
        "starter_propose": BANDIT_STARTER,
        "description": (
            "200-step 4-arm non-stationary bandit (subject='bandit', act in {0,1,2,3}). "
            "Optimal arm pays 1 with p=0.95 (others 0.05) and silently flips at t=60 and t=120. "
            "Score = total_wins / 200.0."
        ),
    },
    "high_throughput_fold": {
        "split": "train",
        "train_seeds": [31, 41],
        "test_seeds": [301, 302, 303, 304, 305],
        "timeout_s": 5.0,
        "budget_s": 0.20,
        "runner": _run_high_throughput_fold,
        "starter_propose": HIGH_THROUGHPUT_STARTER,
        "description": (
            "5000-step streaming anomaly detector across 4 subjects ('A'..'D'), budget_s=0.20s. "
            "Target act: 1 if val - mean(last_8_prior_vals_for_subject) >= 10.0 else 0. "
            "Score = correct_actions / 5000.0."
        ),
    },
    "delayed_multi_act": {
        "split": "train",
        "train_seeds": [53, 61],
        "test_seeds": [401, 402, 403, 404, 405],
        "timeout_s": 10.0,
        "budget_s": None,
        "runner": _run_delayed_multi_act,
        "starter_propose": DELAYED_MULTI_ACT_STARTER,
        "description": (
            "120-job pipelined single-subject queue (subject='queue'), 3-tick completion delay. "
            "Score = unique_completed_jobs / 120.0."
        ),
    },
    "streaming_ledger_sla": {
        "split": "transfer",
        "train_seeds": [71, 83],
        "test_seeds": [501, 502, 503, 504, 505],
        "timeout_s": 5.0,
        "budget_s": 0.18,
        "runner": _run_streaming_ledger_sla,
        "starter_propose": STREAMING_LEDGER_STARTER,
        "description": (
            "8000-event streaming ledger across 8 accounts ('A0'..'A7') on 2 clearinghouse subjects ('clear_0', 'clear_1'), budget_s=0.18s. "
            "Each event carries {'subject', 't', 'event_id', 'account', 'delta', 'settled_id', 'pending_count', 'done'}. "
            "Act: {'flag': 0|1, 'settle': event_id}. Flag=1 if prev_bal + delta < 0 or abs(delta) - mean(last_8_abs_deltas) >= 25.0 (initial bal=100). "
            "Valid settle schedules settled_id=event_id 2 subject-ticks later. "
            "Score = 0.5 * (correct_flags / 8000) + 0.5 * (settled_count / 8000)."
        ),
    },
    "shifting_warehouse": {
        "split": "transfer",
        "train_seeds": [89, 97],
        "test_seeds": [601, 602, 603, 604, 605],
        "timeout_s": 10.0,
        "budget_s": None,
        "runner": _run_shifting_warehouse,
        "starter_propose": SHIFTING_WAREHOUSE_STARTER,
        "description": (
            "200-step 6-aisle inventory/dispatch ('aisle_0'..'aisle_5') with 2 silent route regime flips (t=66, t=133) and 3-tick delivery delay per aisle subject. "
            "State: {'subject', 't', 'aisle_t', 'order_id', 'delivered_id', 'pending_count', 'last_ok', 'last_route', 'last_aisle', 'streak', 'done'}. "
            "Act: {'order_id': id, 'route': 0..3}. Valid order_id delivers 3 aisle-ticks later; optimal route pays p=0.95 (others 0.05). "
            "Score = 0.5 * (delivered_orders / 200) + 0.5 * (route_wins / 200)."
        ),
    },
    "noisy_thermostat_grid": {
        "split": "transfer",
        "train_seeds": [113, 127],
        "test_seeds": [701, 702, 703, 704, 705],
        "timeout_s": 5.0,
        "budget_s": 0.15,
        "runner": _run_noisy_thermostat_grid,
        "starter_propose": NOISY_THERMOSTAT_STARTER,
        "description": (
            "400-step 4-zone coupled ring thermostat controller (subject='grid', budget_s=0.15s). "
            "Target temp=20.0 (band +/-1.0). Unknown per-zone actuator polarity (+1/-1), gain (0.9..1.1), and ambient drift; "
            "2 silent regime flips (t1 in [80,120], t2 in [200,260]) invert polarity and jump sensor bias by +/-2.8..4.0 on 2 zones each. "
            "State: {'subject', 't', 'obs_temps', 'in_band', 'ok_zones', 'all_ok', 'done'}. "
            "Act: list of 4 floats clamped to [-5, 5]. Score = in_band_zone_steps / 1600.0."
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
    parser = argparse.ArgumentParser(description="Run one RSI transfer benchmark task episode.")
    parser.add_argument("--task", required=True, help="Task name")
    parser.add_argument("--seed", required=True, type=int, help="Episode seed")
    parser.add_argument("--work-dir", required=True, help="Directory containing self.py, embody.py, tools.py, propose.py")

    args = parser.parse_args(argv)
    res = run_task(args.task, args.seed, Path(args.work_dir))
    print(json.dumps(res), flush=True)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(_main())
