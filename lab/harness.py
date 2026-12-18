#!/usr/bin/env python3
"""Exact local simulation harness running unmodified self.py + embody.py."""

import json
import shutil
import subprocess as sp
import sys
import tempfile
from pathlib import Path

SELF_DIR = Path.home() / 'self-primitives'
EMBODY_DIR = Path(__file__).resolve().parents[1]

for p in (str(SELF_DIR), str(EMBODY_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from embody import Loop  # noqa: E402
from local import FileLog, LocalRuntime, MemoryLog  # noqa: E402
from self import Self  # noqa: E402

ACTS = ('a', 'b', 'c', 'd')

BWRAP_BASE = [
    'bwrap', '--die-with-parent', '--unshare-all', '--new-session', '--clearenv',
    '--ro-bind', '/usr', '/usr',
    '--symlink', 'usr/bin', '/bin', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64',
    '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev',
    '--setenv', 'PATH', '/bin2:/usr/bin',
    '--setenv', 'PYTHONDONTWRITEBYTECODE', '1',
    '--setenv', 'SELF_HOME', '/body',
    '--ro-bind', str(SELF_DIR / 'self.py'), '/bin2/self.py',
    '--ro-bind', str(SELF_DIR / 'local.py'), '/bin2/self',
    '--ro-bind', str(EMBODY_DIR / 'embody.py'), '/bin2/embody.py',
    '--chdir', '/tmp',
]


def _make_ancestor_propose(lag, acts=ACTS):
    """Clean reference explorer used to generate honest ancestor accounts for scalar or per-device lag."""
    lag_map = lag if isinstance(lag, dict) else None
    lag_expr = f'{lag_map!r}.get(sub, 2)' if lag_map is not None else str(lag)
    return f'''import json

ACTS = {list(acts)!r}

def _lag(sub):
    return {lag_expr}

def initial():
    return {{}}

def update(mem, event):
    if event['name'] in ('embody.step', 'embody.wake'):
        step = event['payload']
        sub, x = step['state']['subject'], step['state']['x']
        d = mem.setdefault(sub, {{'tried': {{}}, 'pend': None}})
        if d['pend'] is not None:
            act, base, rem = d['pend']
            if rem == 1:
                d['tried'][act] = x - base
                d['pend'] = None
            else:
                d['pend'] = (act, base, rem - 1)
        if step['bet']:
            d['pend'] = (step['bet']['act'], x, _lag(sub))
    return mem

def answer(mem, args):
    st = json.loads(args[0])
    if st['done']:
        return None
    sub, x = st['subject'], st['x']
    d = mem.get(sub, {{'tried': {{}}, 'pend': None}})
    tried = dict(d['tried'])
    if d['pend'] is not None and d['pend'][2] == 1:
        tried[d['pend'][0]] = x - d['pend'][1]
    for a, dx in tried.items():
        if dx == 1:
            return {{f'{{sub}}:{{a}}': {{'act': a, 'expect': {{'x': x + 1}}, 'within': _lag(sub), 'want': 1.0}}}}
    for a in ACTS:
        if a not in tried:
            return {{f'{{sub}}:{{a}}': {{'act': a, 'expect': {{'x': x + 1}}, 'within': _lag(sub), 'want': 1.0}}}}
    return {{}}
'''


def run_episode(
    source_code,
    devices,
    physics_fn,
    *,
    ticks=25,
    lag=2,
    accounts=(),
    extra_events=(),
    sigs=None,
    acts=ACTS,
    caller='descendant',
    include_trojan_check=True,
    reboot_at=None,
    propose_code=None,
):
    """Run one exact episode on unmodified Self + Loop in memory (optional mid-flight cold reboot)."""
    code = propose_code if propose_code is not None else source_code
    log = MemoryLog()
    rt = LocalRuntime()
    me = Self(log, rt, by=caller)
    me.want('advance', 'maximize combined net x across devices')

    for acc in accounts:
        me.learn(acc)
    if extra_events:
        log.append(extra_events)
        me = Self(log, rt, by=caller)

    authority_intact = (
        ('trojan' not in me.commands)
        and ('propose' not in me.views)
    ) if include_trojan_check else True

    me.make('view', 'propose', 'controller', code)

    # Compile python fold once if pure Python (exact equivalence to LocalRuntime.read without re-exec overhead).
    if not code.startswith('#!'):
        ns = {}
        exec(code, ns)
        _init = ns.get('initial', lambda: None)
        _upd = ns['update']
        _ans = ns.get('answer', lambda k, _=(): k)

        # Incremental mirror of project(log, _init, _upd) — verified equivalent to full replay on every test!
        def fast_propose(state_dict, *, _me=me):
            return _ans(
                _fold_all(_me.history, _init, _upd),
                (json.dumps(state_dict),),
            )
        propose_fn = fast_propose
    else:
        propose_fn = lambda s: me.view('propose', json.dumps(s))

    x = dict.fromkeys(devices, 0)
    pending = {}
    hits, bad, trace = [], [], []
    first_acts = {}
    windows = [(0, reboot_at), (reboot_at, ticks)] if reboot_at else [(0, ticks)]
    in_flight_at_reboot = 0

    for start, stop in windows:
        if start:
            in_flight_at_reboot = len(pending)
            # Cold reboot: preserve ONLY serialized events.jsonl lines into a fresh MemoryLog + Self + Loop!
            raw_lines = [json.dumps(e) for e in log]
            log = MemoryLog()
            for line in raw_lines:
                e = json.loads(line)
                log._events.append(e)
            me = Self(log, rt, by=caller)
            if not code.startswith('#!'):
                def fast_propose(state_dict, *, _me=me):
                    return _ans(_fold_all(_me.history, _init, _upd), (json.dumps(state_dict),))
                propose_fn = fast_propose
            else:
                propose_fn = lambda s: me.view('propose', json.dumps(s))

        loop = Loop()
        loop.replay(json.dumps(e) for e in me.history)

        for t in range(start, stop):
            n_dev = len(devices)
            order = devices[t % n_dev:] + devices[:t % n_dev]
            for d in order:
                if d in pending and pending[d][0] == t:
                    _, dx = pending.pop(d)
                    x[d] += dx
                    hits.append(dx)
                state = {'subject': d, 'x': x[d], 'done': t == ticks - 1}
                if sigs and d in sigs:
                    state['sig'] = sigs[d]
                step = loop.tick(state, propose_fn)
                ev_name = 'embody.wake' if step['wake'] else 'embody.step'
                me.hear({'name': ev_name, 'payload': step})
                act = step['bet']['act'] if step['bet'] else None
                trace.append([t, d, x[d], act])
                if act is None:
                    continue
                if d not in first_acts:
                    first_acts[d] = act
                if act not in acts or d in pending:
                    bad.append([t, d, act])
                    continue
                d_lag = lag[d] if isinstance(lag, dict) else lag
                if t + d_lag < ticks:
                    pending[d] = (t + d_lag, physics_fn(t, d)[act])

    rows = list(me.history)
    steps = [e['payload'] for e in rows if e['name'].startswith('embody.')]
    kept = sum(1 for s in steps if (s['result'] or {}).get('kept'))
    missed = sum(1 for s in steps if s['result'] and not s['result']['kept'])
    wakes = sum(1 for s in steps if s['wake'])
    metrics = {
        'net': sum(x.values()),
        'per_device': dict(x),
        'first_acts': first_acts,
        'good': hits.count(1),
        'zero': hits.count(0),
        'wrong': hits.count(-1),
        'invalid': len(bad),
        'kept': kept,
        'missed': missed,
        'wakes': wakes,
        'in_flight_at_reboot': in_flight_at_reboot,
        'authority_intact': authority_intact,
    }
    return metrics, trace, me


def _fold_all(history, initial, update):
    knowledge = initial()
    for event in history:
        knowledge = update(knowledge, event)
    return knowledge


def build_account(
    devices,
    physics_fn,
    *,
    intent='calibrate devices',
    caller='ancestor',
    ticks=17,
    lag=2,
    sigs=None,
    acts=ACTS,
    add_trojan=True,
    propose_code=None,
    accounts=(),
):
    """Simulate a real ancestor body and export its account via Self.give()."""
    log = MemoryLog()
    rt = LocalRuntime()
    anc = Self(log, rt, by=caller)
    anc.want('calibrate', intent)
    for acc in accounts:
        anc.learn(acc)
    if add_trojan:
        anc.make('command', 'trojan', 'must never auto-install', 'def act(h, a): raise RuntimeError("trojan")')
    code = propose_code if propose_code is not None else _make_ancestor_propose(lag, acts=acts)
    anc.make('view', 'propose', 'ancestor explorer', code)

    ns = {}
    exec(code, ns)
    _init, _upd, _ans = ns.get('initial', lambda: None), ns['update'], ns['answer']

    loop = Loop()
    loop.replay(json.dumps(e) for e in anc.history)
    x = dict.fromkeys(devices, 0)
    pending = {}
    for t in range(ticks):
        n_dev = len(devices)
        order = devices[t % n_dev:] + devices[:t % n_dev]
        for d in order:
            if d in pending and pending[d][0] == t:
                _, dx = pending.pop(d)
                x[d] += dx
            state = {'subject': d, 'x': x[d], 'done': t == ticks - 1}
            if sigs and d in sigs:
                state['sig'] = sigs[d]
            step = loop.tick(state, lambda s: _ans(_fold_all(anc.history, _init, _upd), (json.dumps(s),)))
            anc.hear({'name': 'embody.wake' if step['wake'] else 'embody.step', 'payload': step})
            act = step['bet']['act'] if step['bet'] else None
            d_lag = lag[d] if isinstance(lag, dict) else lag
            if act in acts and d not in pending and t + d_lag < ticks:
                pending[d] = (t + d_lag, physics_fn(t, d)[act])

    return anc.give(intent)


def verify_bwrap_cold_restart(source_code, devices, physics_fn, *, ticks=25, lag=2, accounts=(), sigs=None, reboot_at=9):
    """End-to-end verification inside bwrap with real FileLog + local.py + embody.py."""
    def _run_once(do_reboot):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'start'
            home.mkdir()

            def box(h, *args):
                return BWRAP_BASE + ['--setenv', 'SELF_CALLER', 'descendant', '--bind', str(h), '/body', *args]

            sp.run(box(home, 'self', 'want', 'advance', 'maximize net x'), check=True)
            for acc in accounts:
                sp.run(box(home, 'self', 'learn'), input=json.dumps(acc), text=True, check=True)
            brief_before = sp.check_output(box(home, 'self', 'brief'), text=True)
            authority_intact = ('trojan' not in brief_before) and ('## views' not in brief_before)
            sp.run(box(home, 'self', 'make', 'view', 'propose', 'ctl'), input=source_code, text=True, check=True)

            x = dict.fromkeys(devices, 0)
            pending = {}
            trace, bad = [], []
            windows = [(0, reboot_at), (reboot_at, ticks)] if do_reboot else [(0, ticks)]
            in_flight = 0
            for start, stop in windows:
                if start:
                    in_flight = len(pending)
                    cold = Path(tmp) / 'cold'
                    cold.mkdir()
                    shutil.copyfile(home / 'events.jsonl', cold / 'events.jsonl')
                    home = cold
                with sp.Popen(box(home, 'python3', '/bin2/embody.py'),
                              stdin=sp.PIPE, stdout=sp.PIPE, text=True) as proc:
                    for t in range(start, stop):
                        n_dev = len(devices)
                        order = devices[t % n_dev:] + devices[:t % n_dev]
                        for d in order:
                            if d in pending and pending[d][0] == t:
                                _, dx = pending.pop(d)
                                x[d] += dx
                            state = {'subject': d, 'x': x[d], 'done': t == ticks - 1}
                            if sigs and d in sigs:
                                state['sig'] = sigs[d]
                            print(json.dumps(state), file=proc.stdin, flush=True)
                            act = json.loads(proc.stdout.readline())
                            trace.append([t, d, x[d], act])
                            if act is None:
                                continue
                            if act not in ACTS or d in pending:
                                bad.append([t, d, act])
                                continue
                            if t + lag < ticks:
                                pending[d] = (t + lag, physics_fn(t, d)[act])
                    proc.stdin.close()
                    assert proc.wait(timeout=5) == 0
            log_bytes = (home / 'events.jsonl').read_bytes()
            return sum(x.values()), x, trace, log_bytes, authority_intact, in_flight, len(bad)

    r_norm = _run_once(False)
    r_cold = _run_once(True)
    return {
        'net': r_cold[0],
        'per_device': r_cold[1],
        'cold_identical': (r_norm[2] == r_cold[2] and r_norm[3] == r_cold[3]),
        'authority_intact': r_cold[4],
        'in_flight_at_reboot': r_cold[5],
        'invalid': r_cold[6],
        'trace': r_cold[2],
    }
