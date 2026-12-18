"""Self capabilities (incremental fold views & commands) for Living Landing Page v2.

Zero-markup Observe -> Surgical Patch -> Same-Window Canary -> Verifiable Proof-of-Lift.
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
    'patches': [],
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


def _add_stats(mem, vid, views, conv):
    if isinstance(vid, str) and views > 0:
        s = mem['stats'].setdefault(vid, {'views': 0, 'conv': 0, 'windows': 0})
        s['views'] += int(views)
        s['conv'] += int(conv)
        s['windows'] += 1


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
        if isinstance(st.get('arms'), dict):
            for vid, arm in st['arms'].items():
                _add_stats(mem, vid, arm.get('views', 0), arm.get('conversions', 0))
        else:
            _add_stats(mem, st.get('variant'), st.get('views', 0), st.get('conversions', 0))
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
            mem['wakes'].append({'window': st.get('window'), 'wake': p['wake']})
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
        matched = (st.get('challenger_id') == cand or st.get('variant') == cand)
        if matched and st.get('lifted'):
            if incumbent != cand:
                superseded.add(incumbent)
            incumbent = cand
        elif rem <= 1:
            falsified.add(cand)

    canary_split = float(st.get('canary_split', 0.5))
    holdout_split = float(st.get('holdout_split', 0.1))
    baseline = mem['baseline'] or incumbent

    # Holding incumbent keeps a permanent baseline holdout whenever incumbent != baseline.
    hold_act = {'mode': 'hold', 'variant': incumbent, 'control': baseline, 'holdout': holdout_split if incumbent != baseline else 0.0}
    proposals = {
        f'hold:{incumbent}': {
            'act': hold_act,
            'expect': {'window': window + 1, 'healthy': True},
            'within': 1,
            'want': 0.45,
        }
    }
    # Offer the first untried, non-falsified, non-retired, non-superseded challenger in a same-window canary split.
    for vid in mem['variants']:
        if vid == incumbent or vid in mem['retired'] or vid in falsified or vid in superseded:
            continue
        proposals[f'try:{vid}'] = {
            'act': {'mode': 'canary', 'variant': vid, 'control': incumbent, 'challenger': vid, 'split': canary_split},
            'expect': {'challenger_id': vid, 'lifted': True},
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
        'snapshot': None,
        'diagnostics': {
            'views': 0,
            'conversions': 0,
            'scroll25': 0,
            'scroll50': 0,
            'scroll75': 0,
            'scroll100': 0,
            'locked_loads': 0,
            'unlocks': 0,
            'rage_clicks': 0,
            'form_abandons': 0,
            'sections': {},
            'devices': {},
        },
    }


def _add_stats(mem, vid, views, conv):
    if isinstance(vid, str) and views > 0:
        s = mem['stats'].setdefault(vid, {'views': 0, 'conv': 0, 'windows': 0})
        s['views'] += int(views)
        s['conv'] += int(conv)
        s['windows'] += 1


def update(mem, event):
    if not isinstance(event, dict) or event.get('via') == 'account':
        return mem
    name, p = event.get('name'), event.get('payload')
    if not isinstance(p, dict):
        return mem
    if name == 'page.snapshotted':
        mem['snapshot'] = p
    elif name == 'variant.authored' and isinstance(p.get('id'), str):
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
        if st.get('views', 0) > 0:
            mem['windows'] += 1
            if isinstance(st.get('arms'), dict):
                for vid, arm in st['arms'].items():
                    _add_stats(mem, vid, arm.get('views', 0), arm.get('conversions', 0))
            else:
                _add_stats(mem, st.get('variant'), st.get('views', 0), st.get('conversions', 0))
            diag = st.get('telemetry') or {}
            d = mem['diagnostics']
            for k in ('views', 'conversions', 'scroll25', 'scroll50', 'scroll75',
                      'scroll100', 'locked_loads', 'unlocks', 'rage_clicks', 'form_abandons'):
                d[k] += int(diag.get(k, st.get(k, 0) if k in ('views', 'conversions') else 0))
            for sec, cnt in (diag.get('sections') or {}).items():
                d['sections'][sec] = d['sections'].get(sec, 0) + int(cnt)
            for dev, ds in (diag.get('devices') or {}).items():
                cur = d['devices'].setdefault(dev, {'views': 0, 'conversions': 0})
                cur['views'] += int(ds.get('views', 0))
                cur['conversions'] += int(ds.get('conversions', 0))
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
                'variant': st.get('challenger_id') or st.get('variant'),
                'views': st.get('views'),
                'conversions': st.get('conversions'),
                'rate': st.get('rate'),
                'delta': st.get('delta'),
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
            'hypothesis': spec.get('hypothesis', ''),
            'badge': spec.get('badge', ''),
            'headline': spec.get('headline', ''),
            'subhead': spec.get('subhead', ''),
            'cta_text': spec.get('cta_text', ''),
            'cta_href': spec.get('cta_href', '#signup'),
            'proof': spec.get('proof', ''),
            'accent': spec.get('accent', '#2563eb'),
            'patches': spec.get('patches', []),
        })
    d = mem['diagnostics']
    tv = max(1, d['views'])
    funnel = {
        'views': d['views'],
        'conversions': d['conversions'],
        'cvr': round(d['conversions'] / tv, 4) if d['views'] else None,
        'scroll25_rate': round(d['scroll25'] / tv, 4) if d['views'] else None,
        'scroll50_rate': round(d['scroll50'] / tv, 4) if d['views'] else None,
        'scroll75_rate': round(d['scroll75'] / tv, 4) if d['views'] else None,
        'scroll100_rate': round(d['scroll100'] / tv, 4) if d['views'] else None,
        'locked_loads': d['locked_loads'],
        'unlock_rate': round(d['unlocks'] / max(1, d['locked_loads']), 4) if d['locked_loads'] else None,
        'rage_clicks': d['rage_clicks'],
        'form_abandons': d['form_abandons'],
        'sections': {k: round(v / tv, 4) for k, v in sorted(d['sections'].items(), key=lambda kv: -kv[1])[:12]},
        'devices': {
            k: {
                'views': v['views'],
                'conversions': v['conversions'],
                'cvr': round(v['conversions'] / v['views'], 4) if v['views'] else None,
            }
            for k, v in d['devices'].items()
        },
    }
    return {
        'windows': mem['windows'],
        'incumbent': mem['incumbent'],
        'baseline': mem['baseline'],
        'active_bet': mem['active_bet'],
        'variants': rows,
        'wakes': mem['wakes'][-10:],
        'snapshot': mem['snapshot'],
        'diagnostics': funnel,
    }
'''

PROOF_VIEW = '''import math


def _wilson(k, n, z=1.96):
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z / denom) * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def _lift_stats(c_conv, c_n, t_conv, t_n):
    if c_n <= 0 or t_n <= 0:
        return {
            'control_rate': None, 'treated_rate': None, 'abs_lift': None,
            'rel_lift': None, 'z_score': None, 'p_value': None,
            'confidence_pct': None, 'significant': False,
            'incremental_conversions': 0.0,
        }
    p_c = c_conv / c_n
    p_t = t_conv / t_n
    abs_lift = p_t - p_c
    rel_lift = (abs_lift / p_c) if p_c > 0 else None
    p_pool = (c_conv + t_conv) / (c_n + t_n)
    se = math.sqrt(max(1e-12, p_pool * (1.0 - p_pool) * (1.0 / c_n + 1.0 / t_n)))
    z = abs_lift / se if se > 0 else 0.0
    p_val = 0.5 * math.erfc(z / math.sqrt(2.0))
    return {
        'control_rate': round(p_c, 4),
        'control_ci95': _wilson(c_conv, c_n),
        'treated_rate': round(p_t, 4),
        'treated_ci95': _wilson(t_conv, t_n),
        'abs_lift': round(abs_lift, 4),
        'rel_lift': round(rel_lift, 4) if rel_lift is not None else None,
        'z_score': round(z, 3),
        'p_value': round(p_val, 5),
        'confidence_pct': round((1.0 - p_val) * 100.0, 1),
        'significant': bool(c_n >= 30 and t_n >= 30 and p_val < 0.05 and abs_lift > 0),
        'incremental_conversions': round(max(0.0, abs_lift * t_n), 2),
    }


def initial():
    return {
        'baseline': 'baseline',
        'incumbent': 'baseline',
        'paired': {},       # (control_id, treated_id) -> {'c_v', 'c_c', 't_v', 't_c', 'windows'}
        'holdout': {'c_v': 0, 'c_c': 0, 't_v': 0, 't_c': 0, 'windows': 0},
        'events_counted': 0,
    }


def update(mem, event):
    if not isinstance(event, dict) or event.get('via') == 'account':
        return mem
    mem['events_counted'] += 1
    name, p = event.get('name'), event.get('payload')
    if not isinstance(p, dict):
        return mem
    if name == 'variant.authored' and p.get('is_baseline') and isinstance(p.get('id'), str):
        mem['baseline'] = p['id']
    elif name in ('embody.step', 'embody.wake'):
        st = p.get('state') or {}
        arms = st.get('arms')
        if isinstance(arms, dict) and len(arms) >= 2:
            ctrl_id = st.get('control_id') or mem['baseline']
            ctrl = arms.get(ctrl_id)
            if isinstance(ctrl, dict) and ctrl.get('views', 0) > 0:
                for vid, arm in arms.items():
                    if vid == ctrl_id or arm.get('views', 0) <= 0:
                        continue
                    key = (ctrl_id, vid)
                    rec = mem['paired'].setdefault(key, {'c_v': 0, 'c_c': 0, 't_v': 0, 't_c': 0, 'windows': 0})
                    rec['c_v'] += int(ctrl['views'])
                    rec['c_c'] += int(ctrl['conversions'])
                    rec['t_v'] += int(arm['views'])
                    rec['t_c'] += int(arm['conversions'])
                    rec['windows'] += 1
                    if ctrl_id == mem['baseline']:
                        h = mem['holdout']
                        h['c_v'] += int(ctrl['views'])
                        h['c_c'] += int(ctrl['conversions'])
                        h['t_v'] += int(arm['views'])
                        h['t_c'] += int(arm['conversions'])
                        h['windows'] += 1
        res = p.get('result')
        if isinstance(res, dict) and isinstance(res.get('id'), str):
            if res['id'].startswith('try:') and res.get('kept'):
                mem['incumbent'] = res['id'].split(':', 1)[1]
    return mem


def answer(mem, args):
    comparisons = []
    for (ctrl_id, treated_id), r in sorted(mem['paired'].items()):
        entry = {
            'control': ctrl_id,
            'treated': treated_id,
            'paired_windows': r['windows'],
            'control_views': r['c_v'],
            'control_conversions': r['c_c'],
            'treated_views': r['t_v'],
            'treated_conversions': r['t_c'],
        }
        entry.update(_lift_stats(r['c_c'], r['c_v'], r['t_c'], r['t_v']))
        comparisons.append(entry)
    h = mem['holdout']
    summary = {
        'baseline': mem['baseline'],
        'incumbent': mem['incumbent'],
        'events_audited': mem['events_counted'],
        'paired_windows_vs_baseline': h['windows'],
        'baseline_views': h['c_v'],
        'baseline_conversions': h['c_c'],
        'treated_views': h['t_v'],
        'treated_conversions': h['t_c'],
    }
    summary.update(_lift_stats(h['c_c'], h['c_v'], h['t_c'], h['t_v']))
    return {'summary': summary, 'comparisons': comparisons}
'''

AUTHOR_VARIANT_CMD = '''import json, re

SAFE_STYLE_KEYS = {
    'color', 'background', 'backgroundColor', 'border', 'borderColor',
    'fontWeight', 'fontSize', 'letterSpacing', 'padding', 'margin',
    'opacity', 'display', 'order', 'boxShadow', 'borderRadius',
}
SAFE_ATTR_KEYS = {'href', 'aria-label', 'placeholder', 'title'}


def _validate_patches(raw_patches):
    if raw_patches is None:
        return []
    if not isinstance(raw_patches, list) or len(raw_patches) > 25:
        raise ValueError('patches must be a list of at most 25 DOM patches')
    clean_patches = []
    for item in raw_patches:
        if not isinstance(item, dict):
            raise ValueError('each patch must be an object')
        sel = item.get('selector', '')
        if not isinstance(sel, str) or not sel.strip() or len(sel) > 160:
            raise ValueError(f'invalid patch selector: {sel!r}')
        if any(bad in sel for bad in ('<', '>', '{', '}', ';')):
            raise ValueError(f'unsafe selector characters: {sel!r}')
        patch = {'selector': sel.strip()}
        if 'text' in item and item['text'] is not None:
            if not isinstance(item['text'], str) or len(item['text']) > 500:
                raise ValueError('patch text must be a string <= 500 chars')
            patch['text'] = item['text']
        if 'attr' in item and item['attr'] is not None:
            if not isinstance(item['attr'], dict):
                raise ValueError('patch attr must be an object')
            clean_attr = {}
            for k, v in item['attr'].items():
                if k not in SAFE_ATTR_KEYS or not isinstance(v, str):
                    raise ValueError(f'unsafe patch attr: {k!r}')
                if k == 'href' and not v.startswith(('#', '/', 'https://', 'http://')):
                    raise ValueError(f'unsafe patch href: {v!r}')
                clean_attr[k] = v
            patch['attr'] = clean_attr
        if 'style' in item and item['style'] is not None:
            if not isinstance(item['style'], dict):
                raise ValueError('patch style must be an object')
            clean_style = {}
            for k, v in item['style'].items():
                if k not in SAFE_STYLE_KEYS or not isinstance(v, str) or len(v) > 120:
                    raise ValueError(f'unsafe style property: {k!r}')
                low = v.lower()
                if any(bad in low for bad in ('url(', 'expression(', 'javascript:', ';', '<', '>')):
                    raise ValueError(f'unsafe style value for {k}: {v!r}')
                clean_style[k] = v
            patch['style'] = clean_style
        for cls_key in ('add_class', 'remove_class'):
            if cls_key in item and item[cls_key] is not None:
                c = item[cls_key]
                if not isinstance(c, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', c):
                    raise ValueError(f'unsafe {cls_key}: {c!r}')
                patch[cls_key] = c
        if len(patch) == 1:
            raise ValueError(f'patch for {sel!r} has no operation (text/attr/style/add_class/remove_class)')
        clean_patches.append(patch)
    return clean_patches


def act(history, args):
    spec = json.loads(args[0])
    vid = spec.get('id', '')
    if not isinstance(vid, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,47}', vid):
        raise ValueError(f'invalid variant id: {vid!r}')
    patches = _validate_patches(spec.get('patches'))
    if not patches:
        for field in ('headline', 'cta_text'):
            if not isinstance(spec.get(field), str) or not spec[field].strip():
                raise ValueError(f'missing nonempty {field} (or supply patches[])')
    href = spec.get('cta_href', '#signup')
    if not isinstance(href, str) or not href.startswith(('#', '/', 'https://', 'http://')):
        raise ValueError(f'unsafe cta_href: {href!r}')
    accent = str(spec.get('accent', '#2563eb')).strip()
    if not re.fullmatch(r'#[0-9a-fA-F]{3,8}', accent):
        raise ValueError(f'unsafe accent color: {accent!r}')
    clean = {
        'id': vid,
        'hypothesis': str(spec.get('hypothesis', '')).strip()[:500],
        'badge': str(spec.get('badge', '')),
        'headline': str(spec.get('headline', '')).strip(),
        'subhead': str(spec.get('subhead', '')).strip(),
        'cta_text': str(spec.get('cta_text', '')).strip(),
        'cta_href': href,
        'proof': str(spec.get('proof', '')).strip(),
        'accent': accent,
        'patches': patches,
        'is_baseline': bool(spec.get('is_baseline', False)),
    }
    return f'authored {vid}', [{'name': 'variant.authored', 'payload': clean}]
'''

RETIRE_VARIANT_CMD = '''def act(history, args):
    vid = args[0]
    return f'retired {vid}', [{'name': 'variant.retired', 'payload': {'id': vid}}]
'''

RECORD_SNAPSHOT_CMD = '''import json


def act(history, args):
    snap = json.loads(args[0])
    if not isinstance(snap, dict) or not isinstance(snap.get('url'), str):
        raise ValueError('snapshot must be an object with url')
    clean = {
        'url': snap['url'][:500],
        'title': str(snap.get('title', ''))[:300],
        'html_classes': [str(c)[:64] for c in (snap.get('html_classes') or [])[:20]],
        'overlays': (snap.get('overlays') or [])[:10],
        'headings': (snap.get('headings') or [])[:30],
        'ctas': (snap.get('ctas') or [])[:30],
        'sections': (snap.get('sections') or [])[:30],
        'forms': (snap.get('forms') or [])[:10],
    }
    return f"snapshotted {clean['url']}", [{'name': 'page.snapshotted', 'payload': clean}]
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
            'Maximize real visitor conversion rate with verifiable same-window proof of lift',
            'Snapshot the live page, observe drop-off, test surgical DOM patches as canary bets, auto-rollback misses, and maintain holdout proof.',
        )
    if 'propose' not in me.views:
        me.make('view', 'propose', 'Propose same-window canary bets or hold incumbent with holdout', PROPOSE_VIEW)
    if 'scoreboard' not in me.views:
        me.make('view', 'scoreboard', 'Variant scoreboard, page snapshot, drop-off funnel, and wake log', SCOREBOARD_VIEW, brief=True)
    if 'proof' not in me.views:
        me.make('view', 'proof', 'Auditable same-window Proof-of-Lift statistics and incremental conversions', PROOF_VIEW)
    if 'author_variant' not in me.commands:
        me.make('command', 'author_variant', 'Validate and author a copy or CSS-selector patch variant', AUTHOR_VARIANT_CMD)
    if 'retire_variant' not in me.commands:
        me.make('command', 'retire_variant', 'Retire a variant without erasing history', RETIRE_VARIANT_CMD)
    if 'record_snapshot' not in me.commands:
        me.make('command', 'record_snapshot', 'Capture zero-markup DOM snapshot of the live landing page', RECORD_SNAPSHOT_CMD)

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
    proof = me.view('proof')
    return (
        f'You were woken because: {reason}\n\n'
        f'This is you (`self.py`):\n```python\n{self_src}```\n\n'
        f'This is how you encounter traffic (`embody.py`):\n```python\n{embody_src}```\n\n'
        f'Current scoreboard, page snapshot & drop-off telemetry:\n```json\n{json.dumps(board, indent=2)}\n```\n\n'
        f'Current Proof-of-Lift ledger:\n```json\n{json.dumps(proof, indent=2)}\n```\n\n'
        'Propose a single new challenger variant as a JSON object with a fresh `id`, `hypothesis`, and either:\n'
        '- `patches`: list of `{selector, text?, attr?, style?, add_class?, remove_class?}` targeting selectors seen in `snapshot`, OR\n'
        '- standalone copy keys (`badge`, `headline`, `subhead`, `cta_text`, `cta_href`, `proof`, `accent`).\n'
    )
