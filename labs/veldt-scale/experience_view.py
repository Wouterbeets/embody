#!/usr/bin/env python3
"""Concise embodied experience view for veldt-scale.

Reads JSONL events from stdin (the mini-self / self executable-view contract)
and prints a bounded summary:
  - Total embody.step / embody.wake counts
  - Laplace trust table (kept, missed, score) replayed directly from embody.py logic
  - Pending bet(s), if any
  - Promoted / rolled-back veldt.revision history
  - Bounded tail of recent notable events
"""
from collections import defaultdict, deque
import json
import sys


def _holds(state, expect):
    return all(
        k in state and type(state[k]) is type(v) and state[k] == v
        for k, v in expect.items()
    )


def _fmt_ms(val):
    if val is None:
        return '-'
    if isinstance(val, (int, float)):
        return f'{val:.1f}ms'
    return str(val)


def _short(text, limit=96):
    s = ' '.join(str(text or '').split())
    if len(s) <= limit:
        return s
    return s[: limit - 3] + '...'


def render(stream, tail_len=15, rev_limit=20):
    step_count = 0
    wake_count = 0
    wake_reasons = defaultdict(int)
    pending = {}
    # Mirror embody.py Loop.score: Laplace prior [1, 1] => (kept, missed).
    score = defaultdict(lambda: [1, 1])
    revisions = deque(maxlen=rev_limit)
    recent = deque(maxlen=tail_len)

    for raw in stream:
        raw = raw.strip()
        if not raw:
            continue
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue

        seq = event.get('seq', '?')
        name = event.get('name', '')
        p = event.get('payload')
        if not isinstance(p, dict):
            continue

        if name in ('embody.step', 'embody.wake'):
            if name == 'embody.wake':
                wake_count += 1
                reason = p.get('wake') or 'wake'
                wake_reasons[reason] += 1
            else:
                step_count += 1

            state = p.get('state') if isinstance(p.get('state'), dict) else {}
            subject = state.get('subject', '')

            bet_pending = pending.get(subject)
            result = None
            if bet_pending is not None:
                bet_pending['within'] -= 1
                kept = _holds(state, bet_pending['expect'])
                if kept or not bet_pending['within']:
                    del pending[subject]
                    score[bet_pending['id']][0 if kept else 1] += 1
                    result = {'id': bet_pending['id'], 'kept': kept}

            bet = p.get('bet')
            if isinstance(bet, dict) and bet.get('id') and isinstance(bet.get('expect'), dict):
                pending[subject] = {
                    'id': bet['id'],
                    'expect': bet['expect'],
                    'within': bet.get('within', 1),
                }

            verdict = ''
            if result is not None:
                verdict = f"{result['id']} {'kept' if result['kept'] else 'missed'} -> "
            elif isinstance(p.get('result'), dict):
                r = p['result']
                verdict = f"{r.get('id', '?')} {'kept' if r.get('kept') else 'missed'} -> "

            if bet:
                choice = bet.get('id', 'bet')
            elif subject in pending:
                choice = 'wait'
            elif p.get('wake') == 'empty':
                choice = 'impasse(empty)'
            elif p.get('wake') == 'miss':
                choice = 'wake(miss)'
            else:
                choice = 'rest'

            tier = state.get('tier', '')
            tag = f'{subject or "-"}{f"/{tier}" if tier and tier not in str(subject) else ""}'
            p95 = _fmt_ms(state.get('composite_p95_ms'))
            recent.append(f'  #{seq} {name} {tag} [p95={p95}] {verdict}{choice}')

        elif name == 'veldt.revision':
            revisions.append(p)
            tier = p.get('tier', '?')
            sha = str(p.get('short_sha') or p.get('candidate_sha') or '-')[:12]
            outcome = p.get('outcome', '?')
            before = _fmt_ms(p.get('before_p95_ms'))
            after = _fmt_ms(p.get('after_p95_ms'))
            recent.append(f'  #{seq} veldt.revision {tier} {sha} {outcome} ({before} -> {after})')

        elif name == 'veldt.baseline':
            tier = p.get('tier', '?')
            p95 = _fmt_ms(p.get('composite_p95_ms'))
            recent.append(f'  #{seq} veldt.baseline {tier} p95={p95} slo_met={p.get("slo_met")}')

        elif name == 'veldt.tier':
            tier = p.get('tier', '?')
            status = p.get('status', '?')
            recent.append(f'  #{seq} veldt.tier {tier} {status}')

        elif name == 'veldt.mind_wake':
            tier = p.get('tier', '?')
            wake_idx = p.get('wake_index', '?')
            mind = p.get('mind', '?')
            recent.append(f'  #{seq} veldt.mind_wake {tier} wake-{wake_idx} mind={mind}')

        elif name == 'view.made' and p.get('name') == 'propose':
            by = event.get('by', '?')
            summary = _short(p.get('summary', ''), 64)
            recent.append(f'  #{seq} {by} view.made propose ({summary})')

        elif name == 'script.installed' and p.get('name') == 'propose':
            by = p.get('by', '?')
            recent.append(f'  #{seq} {by} script.installed propose')

    lines = []
    lines.append(
        f'embody.step: {step_count} | embody.wake: {wake_count} '
        f'(miss={wake_reasons["miss"]}, empty={wake_reasons["empty"]}) | '
        f'pending: {len(pending)}'
    )

    keys = sorted(set(score.keys()) | {b['id'] for b in pending.values()})
    if keys:
        lines.append('Trust (Laplace prior [1,1]; score = kept / (kept + missed)):')
        for key in keys:
            k, m = score[key]
            trust = k / (k + m)
            lines.append(f'  {key:24} kept={k} missed={m} score={trust:.3f}')
    else:
        lines.append('Trust: (no settled bets yet)')

    if pending:
        lines.append('Pending:')
        for subject, bet in sorted(pending.items()):
            lines.append(
                f"  subject={subject or '-'} id={bet['id']} "
                f"within={bet['within']} expect={json.dumps(bet['expect'], sort_keys=True)}"
            )

    if revisions:
        lines.append('Revisions (promoted / rolled_back / no_change):')
        for rev in revisions:
            tier = rev.get('tier', '?')
            sha = str(rev.get('short_sha') or rev.get('candidate_sha') or '-')[:12]
            outcome = rev.get('outcome', '?')
            before = _fmt_ms(rev.get('before_p95_ms'))
            after = _fmt_ms(rev.get('after_p95_ms'))
            claim = _short(rev.get('claim_summary') or rev.get('hypothesis') or '', 80)
            reason = _short(rev.get('reason') or '', 80)
            parts = [f'  [{tier}] {sha} {outcome} p95: {before} -> {after}']
            if claim:
                parts.append(f'claim="{claim}"')
            if reason:
                parts.append(f'reason="{reason}"')
            lines.append(' | '.join(parts))

    if recent:
        lines.append(f'Recent ({len(recent)}):')
        lines.extend(recent)

    return '\n'.join(lines) + '\n'


def main():
    tail_len = 15
    if len(sys.argv) > 1:
        try:
            tail_len = max(1, int(sys.argv[1]))
        except ValueError:
            pass
    sys.stdout.write(render(sys.stdin, tail_len=tail_len))


if __name__ == '__main__':
    main()
