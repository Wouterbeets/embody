"""Self capabilities (incremental fold views & commands) for Living Landing Page.

All durable state lives in one file: `<home>/events.jsonl`.
Unmodified `kernels/self.py` (98 lines) + `kernels/embody.py` (90 lines) drive every decision.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KERNELS = ROOT / 'kernels'
if str(KERNELS) not in sys.path:
    sys.path.insert(0, str(KERNELS))

from embody import Loop  # noqa: E402
from local import FileLog, LocalRuntime  # noqa: E402
from self import Self  # noqa: E402

DEFAULT_BASELINE = {
    'id': 'baseline',
    'badge': 'Live Autonomous Page',
    'headline': 'Ship landing pages that prove their own conversion lift.',
    'subhead': 'Every headline and CTA variant runs as a falsifiable bet. Drops roll back automatically.',
    'cta_text': 'Start free trial',
    'cta_href': '#signup',
    'proof': 'Powered by 188 lines of auditable Python. Zero black-box optimization.',
    'accent': '#2563eb',
    'is_baseline': True,
}

PROPOSE_VIEW = '''import json


def initial():
    return {
        'variants': {},       # id -> spec
        'retired': set(),
        'falsified': set(),   # challengers that missed their lift bet
        'superseded': set(),  # former incumbents replaced by a winning challenger
        'incumbent': None,
        'baseline': None,
        'stats': {},          # id -> {'views': 0, 'conv': 0, 'windows': 0}
        'pending_try': None,  # (vid, remaining_windows)
        'wakes': [],
    }


def update(mem, event):
    if not isinstance(event, dict) or event.get('via') == 'account':
        return mem
    name, p = event.get('name'), event.get('payload')
    if not isinstance(p, dict):
        return mem
    if name == 'variant.authored' and isinstance(p.get('id'), str):
        vid = p['id']
        mem['variants'][vid] = p
        mem['retired'].discard(vid)
        mem['falsified'].discard(vid)
        mem['superseded'].discard(vid)
        if p.get('is_baseline') or mem['baseline'] is None:
            mem['baseline'] = vid
        if mem['incumbent'] is None:
            mem['incumbent'] = vid
    elif name == 'variant.retired' and isinstance(p.get('id'), str):
        vid = p['id']
        mem['retired'].add(vid)
        if mem['incumbent'] == vid:
            mem['incumbent'] = mem['baseline']
    elif name in ('embody.step', 'embody.wake'):
        st = p.get('state') or {}
        vid = st.get('variant')
        if isinstance(vid, str) and st.get('views', 0) > 0:
            s = mem['stats'].setdefault(vid, {'views': 0, 'conv': 0, 'windows': 0})
            s['views'] += int(st.get('views', 0))
            s['conv'] += int(st.get('conversions', 0))
            s['windows'] += 1
        res = p.get('result')
        if isinstance(res, dict) and isinstance(res.get('id'), str):
            mem['pending_try'] = None
            rid = res['id']
            if rid.startswith('try:'):
                cand = rid.split(':', 1)[1]
                if res.get('kept') and cand in mem['variants'] and cand not in mem['retired']:
                    if mem['incumbent'] and mem['incumbent'] != cand:
                        mem['superseded'].add(mem['incumbent'])
                    mem['incumbent'] = cand
                elif not res.get('kept'):
                    mem['falsified'].add(cand)
        elif mem['pending_try'] is not None:
            cand, rem = mem['pending_try']
            mem['pending_try'] = (cand, rem - 1) if rem > 1 else None
        bet = p.get('bet')
        if isinstance(bet, dict) and isinstance(bet.get('id'), str) and bet['id'].startswith('try:'):
            mem['pending_try'] = (bet['id'].split(':', 1)[1], int(bet.get('within', 1)))
        if p.get('wake'):
            mem['wakes'].append({'window': st.get('window'), 'wake': p['wake'], 'variant': vid, 'rate': st.get('rate')})
    return mem


def answer(mem, args):
    st = json.loads(args[0]) if args else {}
    window = int(st.get('window', 0))
    incumbent = mem['incumbent'] or mem['baseline']
    if not incumbent or incumbent not in mem['variants']:
        return {}

    # Settle any pending challenger bet against this incoming observation before proposing.
    falsified = set(mem['falsified'])
    superseded = set(mem['superseded'])
    if mem['pending_try'] is not None:
        cand, rem = mem['pending_try']
        if st.get('variant') == cand and st.get('lifted'):
            if incumbent != cand:
                superseded.add(incumbent)
            incumbent = cand
        elif rem <= 1:
            falsified.add(cand)

    proposals = {
        f'hold:{incumbent}': {
            'act': {'variant': incumbent},
            'expect': {'window': window + 1, 'healthy': True},
            'within': 1,
            'want': 0.45,
        }
    }
    # Offer the first untried, non-falsified, non-retired, non-superseded challenger.
    for vid in mem['variants']:
        if vid == incumbent or vid in mem['retired'] or vid in falsified or vid in superseded:
            continue
        proposals[f'try:{vid}'] = {
            'act': {'variant': vid},
            'expect': {'variant': vid, 'lifted': True},
            'within': 2,
            'want': 0.95,
        }
        break
    return proposals
'''

SCOREBOARD_VIEW = '''import json


def initial():
    return {
        'variants': {},
        'retired': set(),
        'falsified': set(),
        'superseded': set(),
        'incumbent': None,
        'baseline': None,
        'stats': {},
        'windows': 0,
        'wakes': [],
        'active_bet': None,
    }


def update(mem, event):
    if not isinstance(event, dict) or event.get('via') == 'account':
        return mem
    name, p = event.get('name'), event.get('payload')
    if not isinstance(p, dict):
        return mem
    if name == 'variant.authored' and isinstance(p.get('id'), str):
        vid = p['id']
        mem['variants'][vid] = p
        mem['retired'].discard(vid)
        mem['falsified'].discard(vid)
        mem['superseded'].discard(vid)
        if p.get('is_baseline') or mem['baseline'] is None:
            mem['baseline'] = vid
        if mem['incumbent'] is None:
            mem['incumbent'] = vid
    elif name == 'variant.retired' and isinstance(p.get('id'), str):
        vid = p['id']
        mem['retired'].add(vid)
        if mem['incumbent'] == vid:
            mem['incumbent'] = mem['baseline']
    elif name in ('embody.step', 'embody.wake'):
        st = p.get('state') or {}
        vid = st.get('variant')
        if st.get('views', 0) > 0:
            mem['windows'] += 1
            s = mem['stats'].setdefault(vid, {'views': 0, 'conv': 0, 'windows': 0})
            s['views'] += int(st.get('views', 0))
            s['conv'] += int(st.get('conversions', 0))
            s['windows'] += 1
        res = p.get('result')
        if isinstance(res, dict) and isinstance(res.get('id'), str):
            mem['active_bet'] = None
            if res['id'].startswith('try:'):
                cand = res['id'].split(':', 1)[1]
                if res.get('kept') and cand in mem['variants'] and cand not in mem['retired']:
                    if mem['incumbent'] and mem['incumbent'] != cand:
                        mem['superseded'].add(mem['incumbent'])
                    mem['incumbent'] = cand
                elif not res.get('kept'):
                    mem['falsified'].add(cand)
        if p.get('bet'):
            mem['active_bet'] = p['bet']
        if p.get('wake'):
            mem['wakes'].append({
                'window': st.get('window'),
                'reason': p['wake'],
                'variant': vid,
                'views': st.get('views'),
                'conversions': st.get('conversions'),
                'rate': st.get('rate'),
            })
    return mem


def answer(mem, args):
    rows = []
    for vid, spec in mem['variants'].items():
        st = mem['stats'].get(vid, {'views': 0, 'conv': 0, 'windows': 0})
        rate = round(st['conv'] / st['views'], 4) if st['views'] else None
        status = (
            'retired' if vid in mem['retired']
            else 'incumbent' if vid == mem['incumbent']
            else 'superseded' if vid in mem['superseded']
            else 'falsified' if vid in mem['falsified']
            else 'queued'
        )
        rows.append({
            'id': vid,
            'status': status,
            'views': st['views'],
            'conversions': st['conv'],
            'rate': rate,
            'windows': st['windows'],
            'badge': spec.get('badge', ''),
            'headline': spec.get('headline', ''),
            'subhead': spec.get('subhead', ''),
            'cta_text': spec.get('cta_text', ''),
            'cta_href': spec.get('cta_href', '#signup'),
            'proof': spec.get('proof', ''),
            'accent': spec.get('accent', '#2563eb'),
        })
    return {
        'windows': mem['windows'],
        'incumbent': mem['incumbent'],
        'baseline': mem['baseline'],
        'active_bet': mem['active_bet'],
        'variants': rows,
        'wakes': mem['wakes'][-10:],
    }
'''

AUTHOR_VARIANT_CMD = '''import json, re


def act(history, args):
    spec = json.loads(args[0])
    vid = spec.get('id', '')
    if not isinstance(vid, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,47}', vid):
        raise ValueError(f'invalid variant id: {vid!r}')
    for field in ('headline', 'cta_text'):
        if not isinstance(spec.get(field), str) or not spec[field].strip():
            raise ValueError(f'missing nonempty {field}')
    href = spec.get('cta_href', '#signup')
    if not isinstance(href, str) or not (href.startswith(('#', '/', 'https://', 'http://'))):
        raise ValueError(f'unsafe cta_href: {href!r}')
    accent = str(spec.get('accent', '#2563eb')).strip()
    if not re.fullmatch(r'#[0-9a-fA-F]{3,8}', accent):
        raise ValueError(f'unsafe accent color: {accent!r}')
    clean = {
        'id': vid,
        'badge': str(spec.get('badge', '')),
        'headline': spec['headline'].strip(),
        'subhead': str(spec.get('subhead', '')).strip(),
        'cta_text': spec['cta_text'].strip(),
        'cta_href': href,
        'proof': str(spec.get('proof', '')).strip(),
        'accent': accent,
        'is_baseline': bool(spec.get('is_baseline', False)),
    }
    return f'authored {vid}', [{'name': 'variant.authored', 'payload': clean}]
'''

RETIRE_VARIANT_CMD = '''import json


def act(history, args):
    vid = args[0]
    return f'retired {vid}', [{'name': 'variant.retired', 'payload': {'id': vid}}]
'''


def open_body(home, baseline=None, caller='soma'):
    """Open or bootstrap a Living Landing Page self instance + embody Loop from <home>/events.jsonl."""
    home = Path(home)
    log = FileLog(home)
    rt = LocalRuntime(home)
    me = Self(log, rt, by=caller)

    if 'living-landing-page' not in me.intents:
        me.want(
            'living-landing-page',
            'Maximize real visitor conversion rate with automatic rollback on drops',
            'Every challenger variant carries a falsifiable lift bet; drops fall back to incumbent and wake the mind.',
        )
    if 'propose' not in me.views:
        me.make('view', 'propose', 'Propose challenger conversion bets or hold incumbent', PROPOSE_VIEW)
    if 'scoreboard' not in me.views:
        me.make('view', 'scoreboard', 'Variant conversion scoreboard and wake log', SCOREBOARD_VIEW, brief=True)
    if 'author_variant' not in me.commands:
        me.make('command', 'author_variant', 'Validate and author a landing-page variant', AUTHOR_VARIANT_CMD)
    if 'retire_variant' not in me.commands:
        me.make('command', 'retire_variant', 'Retire a landing-page variant without erasing history', RETIRE_VARIANT_CMD)

    board = me.view('scoreboard')
    if not board['variants']:
        me.run('author_variant', json.dumps(baseline or DEFAULT_BASELINE))

    loop = Loop()
    loop.replay(json.dumps(e) for e in me.history)
    return me, loop


def build_wake_prompt(me, reason):
    """Build the minimal source-in-prompt wake brief for a visiting mind."""
    self_src = (KERNELS / 'self.py').read_text()
    embody_src = (KERNELS / 'embody.py').read_text()
    board = me.view('scoreboard')
    return (
        f'You were woken because: {reason}\n\n'
        f'This is you (`self.py`):\n```python\n{self_src}```\n\n'
        f'This is how you encounter traffic (`embody.py`):\n```python\n{embody_src}```\n\n'
        f'Current scoreboard:\n```json\n{json.dumps(board, indent=2)}\n```\n\n'
        'To propose a new challenger variant, output a single JSON object with keys: '
        'id, badge, headline, subhead, cta_text, cta_href, proof, accent.\n'
    )
