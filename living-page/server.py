#!/usr/bin/env python3
"""Living Landing Page v2 — Zero-Markup Observe -> Patch -> Canary -> Proof-of-Lift.

Zero external dependencies (Python 3 stdlib only).
All cognitive state and conversion decisions flow through unmodified:
  - kernels/self.py   (98 lines)
  - kernels/embody.py (90 lines)
All durable state lives in a single file: <home>/events.jsonl.
"""

import argparse
import gzip
import hashlib
import hmac
import html
import http.cookies
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from body import build_wake_prompt, open_body

HOP_BY_HOP = frozenset({
    'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
    'te', 'trailers', 'transfer-encoding', 'upgrade', 'content-length', 'content-encoding',
})


def _hash_bucket(key):
    digest = hashlib.sha256(key.encode('utf-8')).digest()
    return int.from_bytes(digest[:8], 'big') / float(1 << 64)


class LivingPageEngine:
    """Thread-safe Soma runtime bridging live site traffic & telemetry to self.py + embody.py."""

    def __init__(self, home, window_size=20, min_lift=0.03, floor_rate=0.02,
                 canary_split=0.5, holdout_split=0.1, mind_cmd=None,
                 baseline=None, window_seconds=0):
        self.home = Path(home)
        self.window_size = max(1, int(window_size))
        self.min_lift = float(min_lift)
        self.floor_rate = float(floor_rate)
        self.canary_split = max(0.05, min(1.0, float(canary_split)))
        self.holdout_split = max(0.0, min(0.5, float(holdout_split)))
        self.mind_cmd = mind_cmd
        self.window_seconds = max(0, int(window_seconds))
        self._lock = threading.Lock()

        self.me, self.loop = open_body(self.home, baseline=baseline)
        self._reset_window_buffers()
        self.last_step = None
        self._sync_from_log()

    def _reset_window_buffers(self):
        self.visitor_arm = {}        # visitor_id -> assigned variant id in current window
        self.arm_views = {}          # variant_id -> set(visitor_id)
        self.arm_conversions = {}    # variant_id -> set(visitor_id)
        self.visitor_device = {}     # visitor_id -> 'mobile' | 'desktop'
        self.scroll_sets = {25: set(), 50: set(), 75: set(), 100: set()}
        self.locked_loads = set()
        self.unlocks = set()
        self.rage_clicks = 0
        self.form_abandons = 0
        self.section_sets = {}       # section_id -> set(visitor_id)
        self.window_started = time.monotonic()

    def _sync_from_log(self):
        self.board = self.me.view('scoreboard')
        self.variants_by_id = {row['id']: row for row in self.board['variants']}
        incumbent = self.board['incumbent'] or self.board['baseline']
        baseline = self.board['baseline'] or incumbent

        pending = self.loop.pending.get('/')
        if pending and isinstance(pending.get('act'), dict):
            act = pending['act']
            if act.get('mode') == 'canary':
                cand = act.get('challenger') or act.get('variant')
                ctrl = act.get('control') or incumbent
                if (cand in self.variants_by_id and self.variants_by_id[cand]['status'] != 'retired'
                        and ctrl in self.variants_by_id):
                    self.allocation = {
                        'mode': 'canary',
                        'control': ctrl,
                        'challenger': cand,
                        'split': float(act.get('split', self.canary_split)),
                    }
                    self.active_variant = cand
                    return
            elif act.get('mode') == 'hold':
                var = act.get('variant') or incumbent
                if var in self.variants_by_id and self.variants_by_id[var]['status'] != 'retired':
                    self.allocation = {
                        'mode': 'hold',
                        'variant': var,
                        'control': baseline,
                        'holdout': float(act.get('holdout', self.holdout_split if var != baseline else 0.0)),
                    }
                    self.active_variant = var
                    return
        self.allocation = {
            'mode': 'hold',
            'variant': incumbent,
            'control': baseline,
            'holdout': self.holdout_split if incumbent != baseline else 0.0,
        }
        self.active_variant = incumbent

    def _assign_arm_locked(self, visitor_id):
        if visitor_id in self.visitor_arm:
            vid = self.visitor_arm[visitor_id]
            if vid in self.variants_by_id and self.variants_by_id[vid]['status'] != 'retired':
                return vid
        alloc = self.allocation
        if alloc['mode'] == 'canary':
            split = alloc['split']
            if split >= 1.0 or _hash_bucket(f"{visitor_id}:canary:{alloc['challenger']}") < split:
                return alloc['challenger']
            return alloc['control']
        holdout = alloc.get('holdout', 0.0)
        if holdout > 0.0 and alloc['variant'] != alloc['control']:
            if _hash_bucket(f"{visitor_id}:holdout:{alloc['control']}") < holdout:
                return alloc['control']
        return alloc['variant']

    def assign_spec(self, visitor_id):
        with self._lock:
            vid = self._assign_arm_locked(visitor_id)
            return dict(self.variants_by_id[vid])

    def _should_rollover_before_new_visitor(self, visitor_id):
        if visitor_id in self.visitor_arm:
            return False
        if len(self.visitor_arm) >= self.window_size:
            return True
        if (self.window_seconds > 0 and self.visitor_arm
                and (time.monotonic() - self.window_started) >= self.window_seconds):
            return True
        return False

    def _close_window_locked(self):
        total_views = len(self.visitor_arm)
        if total_views == 0:
            return None
        arms = {}
        total_conv = 0
        for vid, vset in self.arm_views.items():
            cset = self.arm_conversions.get(vid, set())
            vc, cc = len(vset), len(cset)
            total_conv += cc
            arms[vid] = {'views': vc, 'conversions': cc, 'rate': round(cc / vc, 4) if vc else 0.0}

        alloc = self.allocation
        mode = alloc['mode']
        inc_id = self.board['incumbent'] or self.board['baseline']
        inc_row = self.variants_by_id.get(inc_id) or {}
        hist_inc_rate = float(inc_row['rate']) if inc_row.get('rate') is not None else 0.0

        control_id = alloc.get('control') or inc_id
        challenger_id = alloc.get('challenger') if mode == 'canary' else None
        delta = None
        lifted = False

        if mode == 'canary' and challenger_id:
            chal = arms.get(challenger_id, {'views': 0, 'conversions': 0, 'rate': 0.0})
            ctrl = arms.get(control_id, {'views': 0, 'conversions': 0, 'rate': 0.0})
            ref_rate = ctrl['rate'] if ctrl['views'] > 0 else hist_inc_rate
            delta = round(chal['rate'] - ref_rate, 4)
            lifted = bool(chal['views'] > 0 and chal['rate'] >= round(ref_rate + self.min_lift, 6))
            primary_rate = chal['rate'] if chal['views'] > 0 else (total_conv / total_views)
            healthy = bool(primary_rate >= self.floor_rate)
        else:
            primary = arms.get(alloc['variant'], {'views': 0, 'conversions': 0, 'rate': 0.0})
            primary_rate = primary['rate'] if primary['views'] > 0 else (total_conv / total_views)
            healthy = bool(primary_rate >= self.floor_rate)
            if control_id in arms and alloc['variant'] in arms and control_id != alloc['variant']:
                delta = round(arms[alloc['variant']]['rate'] - arms[control_id]['rate'], 4)

        dev_summary = {}
        converted_all = set().union(*self.arm_conversions.values()) if self.arm_conversions else set()
        for v_id, dev in self.visitor_device.items():
            d = dev_summary.setdefault(dev, {'views': 0, 'conversions': 0})
            d['views'] += 1
            if v_id in converted_all:
                d['conversions'] += 1

        telemetry = {
            'views': total_views,
            'conversions': total_conv,
            'scroll25': len(self.scroll_sets[25]),
            'scroll50': len(self.scroll_sets[50]),
            'scroll75': len(self.scroll_sets[75]),
            'scroll100': len(self.scroll_sets[100]),
            'locked_loads': len(self.locked_loads),
            'unlocks': len(self.unlocks),
            'rage_clicks': self.rage_clicks,
            'form_abandons': self.form_abandons,
            'sections': {k: len(v) for k, v in self.section_sets.items()},
            'devices': dev_summary,
        }

        obs = {
            'subject': '/',
            'window': self.board['windows'] + 1,
            'mode': mode,
            'variant': challenger_id or alloc['variant'],
            'control_id': control_id,
            'challenger_id': challenger_id,
            'arms': arms,
            'views': total_views,
            'conversions': total_conv,
            'rate': round(total_conv / total_views, 4),
            'baseline_rate': hist_inc_rate,
            'delta': delta,
            'lifted': lifted,
            'healthy': healthy,
            'canary_split': self.canary_split,
            'holdout_split': self.holdout_split,
            'telemetry': telemetry,
        }
        step = self.loop.tick(obs, lambda s: self.me.view('propose', json.dumps(s)))
        event_name = 'embody.wake' if step['wake'] else 'embody.step'
        self.me.hear({'name': event_name, 'payload': step})
        self.last_step = step

        self._reset_window_buffers()
        self._sync_from_log()

        if step['wake']:
            prompt = build_wake_prompt(self.me, step['wake'])
            (self.home / 'last_wake_prompt.md').write_text(prompt)
            if self.mind_cmd:
                threading.Thread(target=self._run_mind_hook, args=(prompt,), daemon=True).start()
        return step

    def _run_mind_hook(self, prompt):
        try:
            proc = subprocess.run(
                self.mind_cmd, shell=True, input=prompt, text=True,
                capture_output=True, timeout=120,
            )
            out = (proc.stdout or '').strip()
            if proc.returncode == 0 and out:
                match = re.search(r'\{.*\}', out, re.DOTALL)
                if match:
                    self.author_variant(json.loads(match.group(0)))
        except Exception as exc:
            sys.stderr.write(f'[living-page] mind hook error: {exc}\n')

    def record_view(self, visitor_id, device=None, locked=False):
        with self._lock:
            if self._should_rollover_before_new_visitor(visitor_id):
                self._close_window_locked()
            vid = self._assign_arm_locked(visitor_id)
            self.visitor_arm[visitor_id] = vid
            self.arm_views.setdefault(vid, set()).add(visitor_id)
            if device in ('mobile', 'desktop'):
                self.visitor_device[visitor_id] = device
            if locked:
                self.locked_loads.add(visitor_id)
            return dict(self.variants_by_id[vid])

    def record_meta(self, visitor_id, device=None, locked=False):
        with self._lock:
            if device in ('mobile', 'desktop'):
                self.visitor_device[visitor_id] = device
            if locked:
                self.locked_loads.add(visitor_id)

    def record_conversion(self, visitor_id, variant_id=None):
        with self._lock:
            assigned = self.visitor_arm.get(visitor_id)
            if assigned is None:
                if variant_id and variant_id not in self.variants_by_id:
                    return False
                if self._should_rollover_before_new_visitor(visitor_id):
                    self._close_window_locked()
                assigned = self._assign_arm_locked(visitor_id)
                if variant_id and variant_id != assigned:
                    return False
                self.visitor_arm[visitor_id] = assigned
                self.arm_views.setdefault(assigned, set()).add(visitor_id)
            elif variant_id and variant_id != assigned:
                return False
            cset = self.arm_conversions.setdefault(assigned, set())
            already = visitor_id in cset
            cset.add(visitor_id)
            return not already

    def record_telemetry(self, visitor_id, kind, key=None, value=None):
        with self._lock:
            if kind == 'scroll':
                pct = int(value or 0)
                for m in (25, 50, 75, 100):
                    if pct >= m:
                        self.scroll_sets[m].add(visitor_id)
            elif kind == 'section' and isinstance(key, str) and key:
                self.section_sets.setdefault(key[:64], set()).add(visitor_id)
            elif kind == 'unlock':
                self.locked_loads.add(visitor_id)
                self.unlocks.add(visitor_id)
            elif kind == 'locked_load':
                self.locked_loads.add(visitor_id)
            elif kind == 'rage_click':
                self.rage_clicks += 1
            elif kind == 'form_abandon':
                self.form_abandons += 1

    def record_snapshot(self, snap):
        with self._lock:
            msg = self.me.run('record_snapshot', json.dumps(snap))
            self._sync_from_log()
            return msg

    def needs_snapshot(self):
        with self._lock:
            return self.board.get('snapshot') is None

    def flush_window(self):
        with self._lock:
            return self._close_window_locked()

    def author_variant(self, spec):
        with self._lock:
            msg = self.me.run('author_variant', json.dumps(spec))
            self._sync_from_log()
            return msg

    def retire_variant(self, vid):
        with self._lock:
            msg = self.me.run('retire_variant', vid)
            self._sync_from_log()
            return msg

    def proof(self):
        with self._lock:
            report = self.me.view('proof')
            log_path = self.home / 'events.jsonl'
            sha = hashlib.sha256(log_path.read_bytes()).hexdigest() if log_path.exists() else None
            report['ledger_sha256'] = sha
            return report

    def status(self):
        with self._lock:
            pending = self.loop.pending.get('/')
            scores = {
                k: {'kept': v[0], 'missed': v[1], 'trust': round(v[0] / (v[0] + v[1]), 4)}
                for k, v in sorted(self.loop.score.items())
                if v != [1, 1]
            }
            live_arms = {
                vid: {'views': len(vs), 'conversions': len(self.arm_conversions.get(vid, set()))}
                for vid, vs in self.arm_views.items()
            }
            return {
                'active_variant': self.active_variant,
                'allocation': dict(self.allocation),
                'window_size': self.window_size,
                'window_views': len(self.visitor_arm),
                'window_conversions': sum(len(s) for s in self.arm_conversions.values()),
                'live_arms': live_arms,
                'min_lift': self.min_lift,
                'floor_rate': self.floor_rate,
                'pending_bet': dict(pending) if pending else None,
                'trust_scores': scores,
                'scoreboard': self.board,
            }


def render_landing_page(spec, visitor_id):
    e = html.escape
    accent = spec.get('accent', '#2563eb')
    badge = e(spec.get('badge', ''))
    headline = e(spec.get('headline', ''))
    subhead = e(spec.get('subhead', ''))
    cta_text = e(spec.get('cta_text', 'Get started'))
    cta_href = e(spec.get('cta_href', '#signup'))
    proof = e(spec.get('proof', ''))
    vid = e(spec.get('id', 'baseline'))
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{headline}</title>
<style>
  :root {{ --accent: {accent}; --bg: #0b1020; --fg: #f3f6ff; --muted: #9aa7c7; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: radial-gradient(circle at top, #172344, var(--bg) 60%); color: var(--fg); min-height: 100vh; display: grid; place-items: center; padding: 24px; }}
  main {{ max-width: 720px; width: 100%; background: rgba(18,26,48,.88); border: 1px solid rgba(255,255,255,.1); border-radius: 20px; padding: 48px 40px; box-shadow: 0 24px 64px rgba(0,0,0,.45); }}
  .badge {{ display: inline-block; padding: 6px 12px; border-radius: 999px; background: rgba(255,255,255,.08); color: #dbe7ff; font-size: 13px; margin-bottom: 20px; }}
  h1 {{ font-size: clamp(2rem, 4.5vw, 3.1rem); line-height: 1.08; margin: 0 0 18px; letter-spacing: -.02em; }}
  .sub {{ font-size: 1.15rem; line-height: 1.55; color: var(--muted); margin: 0 0 32px; }}
  .cta {{ display: inline-block; padding: 15px 28px; border-radius: 12px; background: var(--accent); color: #fff; font-weight: 650; text-decoration: none; font-size: 1.05rem; cursor: pointer; border: 0; }}
  .proof {{ margin-top: 26px; font-size: .92rem; color: var(--muted); border-top: 1px solid rgba(255,255,255,.08); padding-top: 18px; }}
  .meta {{ margin-top: 14px; font-size: .78rem; color: #6e7ea3; display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }}
  .meta a {{ color: #8da6dc; text-decoration: none; }}
  #llp-thanks {{ display: none; margin-top: 18px; padding: 12px 16px; border-radius: 10px; background: rgba(34,197,94,.14); border: 1px solid rgba(34,197,94,.35); color: #bbf7d0; font-size: .95rem; }}
</style>
</head>
<body>
<main data-llp-variant="{vid}">
  <div class="badge" data-llp="badge">{badge}</div>
  <h1 data-llp="headline">{headline}</h1>
  <p class="sub" data-llp="subhead">{subhead}</p>
  <a id="llp-cta" class="cta" href="{cta_href}" data-llp="cta_text" data-llp-href="cta" data-llp-convert="1">{cta_text}</a>
  <div id="llp-thanks">Conversion recorded for variant <code>{vid}</code>.</div>
  <p class="proof" data-llp="proof">{proof}</p>
  <div class="meta">
    <span>Variant: <code>{vid}</code></span>
    <span><a href="/_llp/dashboard">Dashboard</a> &middot; <a href="/_llp/proof">Proof of Lift</a></span>
  </div>
</main>
<script>
(function(){{
  var sent = false;
  var cta = document.getElementById('llp-cta');
  cta.addEventListener('click', function(ev){{
    if (!sent) {{
      sent = true;
      var payload = JSON.stringify({{vid: {json.dumps(visitor_id)}, variant: {json.dumps(spec.get('id', 'baseline'))}}});
      if (navigator.sendBeacon) {{
        navigator.sendBeacon('/_llp/convert', new Blob([payload], {{type: 'application/json'}}));
      }} else {{
        fetch('/_llp/convert', {{method: 'POST', headers: {{'Content-Type': 'application/json'}}, body: payload, keepalive: true}});
      }}
    }}
    if (cta.getAttribute('href') === '#signup') {{
      ev.preventDefault();
      document.getElementById('llp-thanks').style.display = 'block';
    }}
  }});
}})();
</script>
</body>
</html>
'''


def render_snippet_js():
    return r'''(function(){
  if (window.__LLP_ACTIVE__) return;
  window.__LLP_ACTIVE__ = true;
  var s = document.currentScript;
  var origin = s ? new URL(s.src, window.location.href).origin : window.location.origin;

  var vid = window.__LLP_VID__ || null;
  var m = document.cookie.match(/(?:^|;\s*)llp_vid=([^;]+)/);
  if (!vid && m) vid = decodeURIComponent(m[1]);
  if (!vid) { try { vid = localStorage.getItem('llp_vid'); } catch (e) {} }
  if (!vid) {
    vid = 'v_' + Math.random().toString(36).slice(2) + Date.now().toString(36);
    try { localStorage.setItem('llp_vid', vid); } catch (e) {}
  }

  var device = window.innerWidth < 768 ? 'mobile' : 'desktop';
  var isLocked = function(){
    if (document.documentElement.classList.contains('locked')) return true;
    if (document.body && document.body.classList.contains('locked')) return true;
    return false;
  };
  var post = function(path, obj){
    var body = JSON.stringify(obj);
    try {
      if (navigator.sendBeacon) {
        navigator.sendBeacon(origin + path, new Blob([body], {type: 'application/json'}));
        return;
      }
    } catch (e) {}
    fetch(origin + path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: body, keepalive: true, credentials: 'include'}).catch(function(){});
  };

  var cssSelector = function(el){
    if (!el || el.nodeType !== 1) return '';
    if (el.id) return '#' + el.id;
    if (el.getAttribute('data-copy')) return el.tagName.toLowerCase() + '[data-copy="' + el.getAttribute('data-copy') + '"]';
    if (el.getAttribute('data-llp')) return '[data-llp="' + el.getAttribute('data-llp') + '"]';
    var sec = el.closest('section[id], aside[id], header[id], footer[id], div[id]');
    var tag = el.tagName.toLowerCase();
    return sec ? ('#' + sec.id + ' ' + tag) : tag;
  };

  var captureSnapshot = function(){
    var textOf = function(el){ return (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 140); };
    var overlays = [];
    document.querySelectorAll('div, section').forEach(function(el){
      if (overlays.length >= 6) return;
      var st = getComputedStyle(el);
      if ((st.position === 'fixed' || st.position === 'sticky') && st.display !== 'none' && st.visibility !== 'hidden'
          && st.pointerEvents !== 'none' && el.getAttribute('aria-hidden') !== 'true') {
        var r = el.getBoundingClientRect();
        if (r.width * r.height >= window.innerWidth * window.innerHeight * 0.45) {
          overlays.push({selector: cssSelector(el), id: el.id || '', text: textOf(el).slice(0, 80)});
        }
      }
    });
    var headings = [];
    document.querySelectorAll('h1, h2, h3').forEach(function(el){
      var t = textOf(el);
      if (t && headings.length < 25) headings.push({selector: cssSelector(el), tag: el.tagName.toLowerCase(), text: t});
    });
    var ctas = [];
    document.querySelectorAll('a, button, [role="button"], input[type="submit"]').forEach(function(el){
      var t = textOf(el) || el.value || el.getAttribute('aria-label') || '';
      if (t && ctas.length < 25) {
        ctas.push({
          selector: cssSelector(el),
          tag: el.tagName.toLowerCase(),
          text: t.slice(0, 80),
          href: el.getAttribute('href') || '',
          copy_target: el.getAttribute('data-copy') || ''
        });
      }
    });
    var sections = [];
    document.querySelectorAll('section[id], aside[id], main > [id], footer').forEach(function(el){
      if (sections.length >= 25) return;
      var h = el.querySelector('h1, h2, h3');
      sections.push({selector: cssSelector(el), id: el.id || el.tagName.toLowerCase(), heading: h ? textOf(h) : ''});
    });
    var forms = [];
    document.querySelectorAll('form').forEach(function(f){
      if (forms.length >= 10) return;
      var inputs = Array.from(f.querySelectorAll('input, textarea, select')).map(function(i){ return i.name || i.type || 'input'; });
      forms.push({selector: cssSelector(f), inputs: inputs.slice(0, 12)});
    });
    return {
      url: location.href,
      title: document.title || '',
      html_classes: Array.from(document.documentElement.classList),
      overlays: overlays,
      headings: headings,
      ctas: ctas,
      sections: sections,
      forms: forms
    };
  };

  var safeHref = function(u){ return typeof u === 'string' && /^(#|\/|https?:\/\/)/.test(u); };
  var safeHex = function(c){ return typeof c === 'string' && /^#[0-9a-fA-F]{3,8}$/.test(c); };
  var activeVariantId = 'baseline';
  var converted = false;

  var fireConvert = function(){
    if (converted) return;
    converted = true;
    post('/_llp/convert', {vid: vid, variant: activeVariantId});
  };
  window.llp = {
    vid: vid,
    convert: fireConvert,
    variant: function(){ return activeVariantId; },
    snapshot: captureSnapshot
  };

  var applyPatches = function(patches){
    if (!Array.isArray(patches) || !patches.length) return;
    patches.forEach(function(p){
      if (!p || !p.selector) return;
      var nodes;
      try { nodes = document.querySelectorAll(p.selector); } catch (e) { return; }
      nodes.forEach(function(el){
        if (typeof p.text === 'string' && el.textContent !== p.text) {
          el.textContent = p.text;
        }
        if (p.attr && typeof p.attr === 'object') {
          Object.keys(p.attr).forEach(function(k){
            var v = p.attr[k];
            if (k === 'href' && !safeHref(v)) return;
            if (el.getAttribute(k) !== v) el.setAttribute(k, v);
          });
        }
        if (p.style && typeof p.style === 'object') {
          Object.keys(p.style).forEach(function(k){
            if (el.style[k] !== p.style[k]) el.style[k] = p.style[k];
          });
        }
        if (p.add_class && !el.classList.contains(p.add_class)) el.classList.add(p.add_class);
        if (p.remove_class && el.classList.contains(p.remove_class)) el.classList.remove(p.remove_class);
      });
    });
  };

  var startTelemetry = function(){
    var lockedAtStart = isLocked();
    if (lockedAtStart) {
      post('/_llp/event', {vid: vid, kind: 'locked_load'});
      var unlockSent = false;
      var lockObs = new MutationObserver(function(){
        if (!unlockSent && !isLocked()) {
          unlockSent = true;
          post('/_llp/event', {vid: vid, kind: 'unlock'});
          lockObs.disconnect();
        }
      });
      lockObs.observe(document.documentElement, {attributes: true, attributeFilter: ['class']});
    }

    var maxScroll = 0;
    var checkScroll = function(ev){
      var t = ev && ev.target && ev.target.nodeType === 1 ? ev.target : (document.scrollingElement || document.documentElement);
      var top = t === document.documentElement || t === document.body ? (window.scrollY || t.scrollTop || 0) : (t.scrollTop || 0);
      var viewH = t === document.documentElement || t === document.body ? window.innerHeight : (t.clientHeight || window.innerHeight);
      var denom = Math.max(1, (t.scrollHeight || 0) - viewH);
      if ((t.scrollHeight || 0) <= viewH + 20) return;
      var pct = Math.min(100, Math.round((top / denom) * 100));
      [25, 50, 75, 100].forEach(function(m){
        if (pct >= m && maxScroll < m) {
          maxScroll = m;
          post('/_llp/event', {vid: vid, kind: 'scroll', value: m});
        }
      });
    };
    window.addEventListener('scroll', checkScroll, {passive: true});
    document.addEventListener('scroll', checkScroll, {passive: true, capture: true});
    window.addEventListener('pagehide', function(){ checkScroll(); });

    if ('IntersectionObserver' in window) {
      var seenSec = {};
      var io = new IntersectionObserver(function(entries){
        entries.forEach(function(en){
          if (en.isIntersecting) {
            var id = en.target.id || en.target.tagName.toLowerCase();
            if (!seenSec[id]) {
              seenSec[id] = true;
              post('/_llp/event', {vid: vid, kind: 'section', key: id});
            }
          }
        });
      }, {threshold: 0.25});
      document.querySelectorAll('section[id], aside[id], footer').forEach(function(el){ io.observe(el); });
    }

    var clickHist = {};
    var formTouched = false;
    var formSubmitted = false;
    document.addEventListener('focusin', function(ev){
      if (ev.target && ev.target.closest && ev.target.closest('form')) formTouched = true;
    }, true);
    document.addEventListener('submit', function(){
      formSubmitted = true;
      fireConvert();
    }, true);
    window.addEventListener('pagehide', function(){
      if (formTouched && !formSubmitted) post('/_llp/event', {vid: vid, kind: 'form_abandon'});
    });

    document.addEventListener('click', function(ev){
      var t = ev.target && ev.target.closest ? ev.target.closest('a, button, [role="button"], [data-llp-convert], [data-copy]') : null;
      if (!t) return;
      var sel = cssSelector(t);
      var now = Date.now();
      var arr = (clickHist[sel] || []).filter(function(ts){ return now - ts < 1000; });
      arr.push(now);
      clickHist[sel] = arr;
      if (arr.length === 3) post('/_llp/event', {vid: vid, kind: 'rage_click', key: sel});

      var href = t.getAttribute('href') || '';
      if (t.hasAttribute('data-llp-convert') || t.getAttribute('data-llp') === 'cta_text'
          || t.hasAttribute('data-copy')
          || /\/(SKILL\.md|signup|checkout|register)/i.test(href)) {
        fireConvert();
      }
    }, true);
  };

  var countParam = window.__LLP_COUNTED__ ? '0' : '1';
  var qs = 'vid=' + encodeURIComponent(vid) + '&count=' + countParam + '&device=' + device + '&locked=' + (isLocked() ? '1' : '0');
  fetch(origin + '/_llp/variant?' + qs, {credentials: 'include'})
    .then(function(r){ return r.json(); })
    .then(function(data){
      var v = data.variant || {};
      activeVariantId = v.id || 'baseline';
      if (data.visitor_id) vid = data.visitor_id;
      window.llp.vid = vid;
      document.documentElement.setAttribute('data-llp-active', activeVariantId);

      if (data.needs_snapshot) {
        setTimeout(function(){ post('/_llp/snapshot', captureSnapshot()); }, 150);
      }

      ['badge', 'headline', 'subhead', 'cta_text', 'proof'].forEach(function(k){
        if (typeof v[k] === 'string' && v[k]) {
          document.querySelectorAll('[data-llp="' + k + '"]').forEach(function(el){ el.textContent = v[k]; });
        }
      });
      if (safeHref(v.cta_href)) {
        document.querySelectorAll('[data-llp-href="cta"]').forEach(function(el){ el.setAttribute('href', v.cta_href); });
      }
      if (safeHex(v.accent)) {
        document.documentElement.style.setProperty('--llp-accent', v.accent);
      }
      if (Array.isArray(v.patches) && v.patches.length) {
        applyPatches(v.patches);
        var scheduled = false;
        var mo = new MutationObserver(function(){
          if (scheduled) return;
          scheduled = true;
          requestAnimationFrame(function(){
            scheduled = false;
            applyPatches(v.patches);
          });
        });
        if (document.body) mo.observe(document.body, {childList: true, subtree: true});
      }
      startTelemetry();
    })
    .catch(function(){});
})();
'''


def render_dashboard(status, proof, host):
    e = html.escape
    board = status['scoreboard']
    active = status['active_variant']
    alloc = status['allocation']
    pending = status['pending_bet']
    diag = board.get('diagnostics') or {}
    snap = board.get('snapshot')
    rows_html = []
    for r in board['variants']:
        badge = r['status']
        if r['id'] == active and badge == 'queued':
            badge = 'testing'
        rate_s = f"{r['rate']*100:.1f}%" if r['rate'] is not None else '—'
        summary = r.get('hypothesis') or r.get('headline') or f"{len(r.get('patches', []))} DOM patch(es)"
        rows_html.append(
            f"<tr><td><code>{e(r['id'])}</code></td>"
            f"<td><span class='st st-{e(badge)}'>{e(badge)}</span></td>"
            f"<td>{r['views']}</td><td>{r['conversions']}</td><td><strong>{rate_s}</strong></td>"
            f"<td>{len(r.get('patches', []))}</td><td>{e(summary[:90])}</td></tr>"
        )
    wakes_html = ''.join(
        f"<li>Window {w.get('window')}: <strong>{e(str(w.get('reason')))}</strong> on "
        f"<code>{e(str(w.get('variant')))}</code> (CVR {(w.get('rate') or 0)*100:.1f}%"
        + (f", Δ {w['delta']*100:+.1f}pp" if w.get('delta') is not None else '') + ")</li>"
        for w in reversed(board['wakes'])
    ) or '<li class="muted">No wake events yet.</li>'
    scores_html = ''.join(
        f"<li><code>{e(k)}</code>: kept={v['kept']}, missed={v['missed']} (trust {v['trust']:.2f})</li>"
        for k, v in status['trust_scores'].items()
    ) or '<li class="muted">No bets scored yet.</li>'
    bet_summary = (
        f"<code>{e(pending['id'])}</code> ({e(alloc['mode'])}) &rarr; expect <code>{e(json.dumps(pending['expect']))}</code> "
        f"(remaining windows: {pending['within']})"
        if pending else f"Mode: <code>{e(alloc['mode'])}</code> (waiting for first window)"
    )
    ps = proof['summary']
    lift_txt = f"{ps['abs_lift']*100:+.1f}pp (p={ps['p_value']})" if ps.get('abs_lift') is not None else 'Gathering paired holdout data'
    snap_txt = (
        f"<code>{e(snap['url'])}</code> — {len(snap.get('headings', []))} headings, "
        f"{len(snap.get('ctas', []))} CTAs, {len(snap.get('sections', []))} sections, "
        f"overlays={len(snap.get('overlays', []))}, html_classes={e(str(snap.get('html_classes', [])))}"
        if snap else 'Waiting for first browser visit to auto-snapshot DOM'
    )
    pct = lambda x: f"{x*100:.0f}%" if x is not None else '—'
    snippet_tag = f'<script src="https://{e(host)}/_llp/snippet.js" async></script>'
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Living Landing Page v2 — Dashboard</title>
<style>
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0b1020; color: #eef2ff; padding: 28px; }}
  .wrap {{ max-width: 1080px; margin: 0 auto; }}
  h1 {{ margin: 0 0 6px; font-size: 1.7rem; }}
  .muted {{ color: #8c9bc0; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin: 18px 0; }}
  .card {{ background: #131c34; border: 1px solid rgba(255,255,255,.08); border-radius: 14px; padding: 16px 18px; margin-bottom: 14px; }}
  .k {{ font-size: .76rem; text-transform: uppercase; letter-spacing: .05em; color: #8c9bc0; }}
  .v {{ font-size: 1.3rem; font-weight: 650; margin-top: 6px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: .9rem; }}
  th, td {{ text-align: left; padding: 9px 10px; border-bottom: 1px solid rgba(255,255,255,.08); }}
  th {{ color: #8c9bc0; font-weight: 600; }}
  .st {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: .76rem; font-weight: 600; }}
  .st-incumbent {{ background: rgba(34,197,94,.18); color: #86efac; }}
  .st-testing {{ background: rgba(59,130,246,.22); color: #93c5fd; }}
  .st-queued {{ background: rgba(234,179,8,.18); color: #fde047; }}
  .st-superseded {{ background: rgba(148,163,184,.18); color: #cbd5e1; }}
  .st-falsified {{ background: rgba(239,68,68,.2); color: #fca5a5; }}
  .st-retired {{ background: rgba(100,116,139,.2); color: #94a3b8; }}
  pre {{ background: #090e1c; padding: 12px 14px; border-radius: 10px; overflow-x: auto; border: 1px solid rgba(255,255,255,.08); }}
  a {{ color: #93c5fd; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Living Landing Page v2</h1>
  <p class="muted">188-line substrate (<code>self.py</code> + <code>embody.py</code>). <a href="/">Live page</a> &middot; <a href="/_llp/proof">Proof-of-Lift Receipt</a> &middot; <a href="/_llp/status">JSON</a></p>
  <div class="grid">
    <div class="card"><div class="k">Allocation</div><div class="v"><code>{e(alloc['mode'])}</code> ({e(active)})</div></div>
    <div class="card"><div class="k">Incumbent</div><div class="v"><code>{e(str(board['incumbent']))}</code></div></div>
    <div class="card"><div class="k">Current Window</div><div class="v">{status['window_views']} / {status['window_size']} views ({status['window_conversions']} conv)</div></div>
    <div class="card"><div class="k">Verified Lift vs Baseline</div><div class="v" style="font-size:1.05rem">{e(lift_txt)}</div></div>
  </div>
  <div class="card"><div class="k">Active Embody Bet</div><p style="margin:8px 0 0">{bet_summary}</p></div>
  <div class="card"><div class="k">Auto-Captured Page Snapshot</div><p style="margin:8px 0 0">{snap_txt}</p></div>
  <div class="card">
    <div class="k">Drop-Off &amp; Friction Telemetry</div>
    <p style="margin:8px 0 0">Scroll: 25%={pct(diag.get('scroll25_rate'))} &middot; 50%={pct(diag.get('scroll50_rate'))} &middot; 75%={pct(diag.get('scroll75_rate'))} &middot; 100%={pct(diag.get('scroll100_rate'))} &nbsp;|&nbsp; Overlay unlocks: {pct(diag.get('unlock_rate'))} &nbsp;|&nbsp; Rage clicks: {diag.get('rage_clicks', 0)} &nbsp;|&nbsp; Form abandons: {diag.get('form_abandons', 0)}</p>
  </div>
  <div class="card">
    <div class="k">Variants</div>
    <table>
      <thead><tr><th>ID</th><th>Status</th><th>Views</th><th>Conv</th><th>CVR</th><th>Patches</th><th>Hypothesis / Summary</th></tr></thead>
      <tbody>{''.join(rows_html)}</tbody>
    </table>
  </div>
  <div class="grid">
    <div class="card"><div class="k">Laplace Trust Scores</div><ul>{scores_html}</ul></div>
    <div class="card"><div class="k">Recent Wake Events</div><ul>{wakes_html}</ul></div>
  </div>
  <div class="card">
    <div class="k">1-Line Zero-Markup Embed Snippet</div>
    <pre><code>{e(snippet_tag)}</code></pre>
  </div>
</div>
</body>
</html>
'''


def render_proof_html(proof):
    e = html.escape
    s = proof['summary']
    pct = lambda x: f"{x*100:.2f}%" if x is not None else '—'
    rows = ''.join(
        f"<tr><td><code>{e(c['control'])}</code> vs <code>{e(c['treated'])}</code></td>"
        f"<td>{c['paired_windows']}</td>"
        f"<td>{c['control_conversions']}/{c['control_views']} ({pct(c['control_rate'])})</td>"
        f"<td>{c['treated_conversions']}/{c['treated_views']} ({pct(c['treated_rate'])})</td>"
        f"<td><strong>{c['abs_lift']*100:+.2f}pp</strong></td>"
        f"<td>{c['p_value']} ({c['confidence_pct']}%)</td>"
        f"<td>+{c['incremental_conversions']}</td>"
        f"<td>{'YES' if c['significant'] else 'pending n/p'}</td></tr>"
        for c in proof['comparisons']
    ) or '<tr><td colspan="8" style="color:#8c9bc0">No paired same-window comparisons recorded yet.</td></tr>'
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Verifiable Proof-of-Lift Receipt</title>
<style>
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0b1020; color: #eef2ff; padding: 32px; }}
  .wrap {{ max-width: 980px; margin: 0 auto; }}
  .card {{ background: #131c34; border: 1px solid rgba(255,255,255,.1); border-radius: 14px; padding: 20px; margin-top: 16px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 12px; font-size: .9rem; }}
  th, td {{ text-align: left; padding: 10px; border-bottom: 1px solid rgba(255,255,255,.08); }}
  th {{ color: #8c9bc0; }}
  code {{ color: #93c5fd; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Verifiable Proof-of-Lift Receipt</h1>
  <p style="color:#8c9bc0">Derived purely by folding <code>events.jsonl</code> ({s['events_audited']} events, SHA-256 <code>{e(str(proof.get('ledger_sha256') or '')[:16])}…</code>). <a href="/_llp/dashboard" style="color:#93c5fd">&larr; Dashboard</a> &middot; <a href="/_llp/proof.json" style="color:#93c5fd">JSON</a></p>
  <div class="card">
    <strong>Overall vs Baseline Holdout (<code>{e(s['baseline'])}</code> &rarr; <code>{e(s['incumbent'])}</code>):</strong><br><br>
    Baseline: {s['baseline_conversions']}/{s['baseline_views']} ({pct(s.get('control_rate'))}) &nbsp;|&nbsp;
    Treated: {s['treated_conversions']}/{s['treated_views']} ({pct(s.get('treated_rate'))}) &nbsp;|&nbsp;
    Incremental conversions: <strong>+{s.get('incremental_conversions', 0)}</strong> &nbsp;|&nbsp;
    Confidence: <strong>{s.get('confidence_pct') if s.get('confidence_pct') is not None else '—'}%</strong> &nbsp;|&nbsp;
    Billable significance (n&ge;30/arm, p&lt;0.05): <strong>{'VERIFIED' if s.get('significant') else 'NOT YET'}</strong>
  </div>
  <div class="card">
    <strong>Paired Same-Window Comparisons</strong>
    <table>
      <thead><tr><th>Pair</th><th>Windows</th><th>Control</th><th>Treated</th><th>Abs Lift</th><th>p-value (Conf)</th><th>Extra Conv</th><th>Verified</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>
</div>
</body>
</html>
'''


def make_handler(engine, upstream=None, admin_token=None, quiet=False):
    upstream_base = upstream.rstrip('/') if upstream else None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            if not quiet:
                super().log_message(fmt, *args)

        def _cors_headers(self):
            origin = self.headers.get('Origin')
            if origin:
                self.send_header('Access-Control-Allow-Origin', origin)
                self.send_header('Access-Control-Allow-Credentials', 'true')
                self.send_header('Vary', 'Origin')
            else:
                self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-LLP-Token')

        def _send(self, code, body, content_type, cors=False, extra_headers=None):
            data = body.encode('utf-8') if isinstance(body, str) else body
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            if cors:
                self._cors_headers()
            for k, v in (extra_headers or []):
                self.send_header(k, v)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)

        def _send_json(self, code, obj, cors=True, extra_headers=None):
            self._send(code, json.dumps(obj), 'application/json; charset=utf-8',
                       cors=cors, extra_headers=extra_headers)

        def _visitor_id(self, explicit=None):
            if explicit and isinstance(explicit, str) and len(explicit) <= 128:
                return explicit, False
            raw = self.headers.get('Cookie', '')
            if raw:
                c = http.cookies.SimpleCookie()
                try:
                    c.load(raw)
                    if 'llp_vid' in c and c['llp_vid'].value:
                        return c['llp_vid'].value[:128], False
                except Exception:
                    pass
            return 'v_' + secrets.token_hex(8), True

        def _read_json(self):
            length = int(self.headers.get('Content-Length', '0') or '0')
            if length <= 0:
                return {}
            if length > 262144:
                raise ValueError('body too large')
            raw = self.rfile.read(length)
            return json.loads(raw.decode('utf-8')) if raw else {}

        def _check_admin(self):
            if not admin_token:
                self._send_json(403, {'error': 'admin api disabled (no --admin-token configured)'})
                return False
            supplied = self.headers.get('X-LLP-Token', '')
            if not hmac.compare_digest(supplied, admin_token):
                self._send_json(403, {'error': 'invalid X-LLP-Token'})
                return False
            return True

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors_headers()
            self.end_headers()

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == '/_llp/health':
                st = engine.status()
                return self._send_json(200, {
                    'ok': True,
                    'active_variant': st['active_variant'],
                    'mode': st['allocation']['mode'],
                    'incumbent': st['scoreboard']['incumbent'],
                    'windows': st['scoreboard']['windows'],
                    'window_views': st['window_views'],
                })
            if path == '/_llp/status':
                return self._send_json(200, engine.status())
            if path == '/_llp/proof.json':
                return self._send_json(200, engine.proof())
            if path == '/_llp/proof':
                return self._send(200, render_proof_html(engine.proof()), 'text/html; charset=utf-8')
            if path == '/_llp/dashboard':
                host = self.headers.get('Host', 'localhost')
                return self._send(200, render_dashboard(engine.status(), engine.proof(), host),
                                  'text/html; charset=utf-8')
            if path == '/_llp/snippet.js':
                return self._send(200, render_snippet_js(),
                                  'application/javascript; charset=utf-8', cors=True)
            if path == '/_llp/variant':
                vid, is_new = self._visitor_id(qs.get('vid', [None])[0])
                count = qs.get('count', ['0'])[0] == '1'
                device = qs.get('device', [None])[0]
                locked = qs.get('locked', ['0'])[0] == '1'
                if count:
                    spec = engine.record_view(vid, device=device, locked=locked)
                else:
                    engine.record_meta(vid, device=device, locked=locked)
                    spec = engine.assign_spec(vid)
                headers = [('X-LLP-Variant', spec['id'])]
                if is_new:
                    headers.append(('Set-Cookie', f'llp_vid={vid}; Path=/; SameSite=Lax'))
                return self._send_json(200, {
                    'visitor_id': vid,
                    'variant': spec,
                    'needs_snapshot': engine.needs_snapshot(),
                }, cors=True, extra_headers=headers)

            if upstream_base:
                return self._proxy_get(path, parsed.query)

            if path == '/':
                vid, is_new = self._visitor_id()
                spec = engine.record_view(vid)
                headers = [('X-LLP-Variant', spec['id'])]
                if is_new:
                    headers.append(('Set-Cookie', f'llp_vid={vid}; Path=/; SameSite=Lax'))
                return self._send(200, render_landing_page(spec, vid),
                                  'text/html; charset=utf-8', extra_headers=headers)
            return self._send_json(404, {'error': 'not found'})

        def _proxy_get(self, path, query):
            url = upstream_base + path + (f'?{query}' if query else '')
            req = urllib.request.Request(url, headers={
                'User-Agent': self.headers.get('User-Agent', 'living-page-proxy/2'),
                'Accept': self.headers.get('Accept', '*/*'),
                'Accept-Encoding': 'identity',
            })
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    status = resp.status
                    ctype = resp.headers.get('Content-Type', 'application/octet-stream')
                    raw = resp.read()
                    if resp.headers.get('Content-Encoding', '').lower() == 'gzip':
                        raw = gzip.decompress(raw)
                    passthrough = [
                        (k, v) for k, v in resp.headers.items()
                        if k.lower() not in HOP_BY_HOP and k.lower() != 'content-type'
                    ]
            except urllib.error.HTTPError as err:
                with err:
                    return self._send(err.code, err.read(), err.headers.get('Content-Type', 'text/plain'))
            except Exception as err:
                return self._send_json(502, {'error': f'upstream error: {err}'})

            if 'text/html' in ctype.lower() and path == '/':
                vid, is_new = self._visitor_id()
                spec = engine.record_view(vid)
                passthrough.append(('X-LLP-Variant', spec['id']))
                if is_new:
                    passthrough.append(('Set-Cookie', f'llp_vid={vid}; Path=/; SameSite=Lax'))
                inject = (
                    f'<script>window.__LLP_VID__={json.dumps(vid)};window.__LLP_COUNTED__=1;</script>'
                    '<script src="/_llp/snippet.js" async></script>'
                )
                text = raw.decode('utf-8', errors='replace')
                if re.search(r'</body>', text, re.IGNORECASE):
                    text = re.sub(r'</body>', inject + '</body>', text, count=1, flags=re.IGNORECASE)
                else:
                    text += inject
                return self._send(status, text, ctype, extra_headers=passthrough)
            return self._send(status, raw, ctype, extra_headers=passthrough)

        def do_POST(self):
            path = urllib.parse.urlsplit(self.path).path
            try:
                body = self._read_json()
            except ValueError as err:
                return self._send_json(400, {'error': str(err)})

            if path == '/_llp/view':
                vid, is_new = self._visitor_id(body.get('vid'))
                spec = engine.record_view(vid, device=body.get('device'), locked=bool(body.get('locked')))
                headers = [('X-LLP-Variant', spec['id'])]
                if is_new:
                    headers.append(('Set-Cookie', f'llp_vid={vid}; Path=/; SameSite=Lax'))
                return self._send_json(200, {'ok': True, 'vid': vid, 'variant': spec['id']},
                                       cors=True, extra_headers=headers)

            if path == '/_llp/convert':
                vid, _ = self._visitor_id(body.get('vid'))
                counted = engine.record_conversion(vid, variant_id=body.get('variant'))
                return self._send_json(200, {'ok': True, 'counted': counted, 'vid': vid}, cors=True)

            if path == '/_llp/event':
                vid, _ = self._visitor_id(body.get('vid'))
                engine.record_telemetry(vid, body.get('kind'), key=body.get('key'), value=body.get('value'))
                return self._send_json(200, {'ok': True}, cors=True)

            if path == '/_llp/snapshot':
                if not engine.needs_snapshot():
                    return self._send_json(200, {'ok': True, 'cached': True}, cors=True)
                try:
                    msg = engine.record_snapshot(body)
                except Exception as err:
                    return self._send_json(400, {'error': str(err)}, cors=True)
                return self._send_json(201, {'ok': True, 'message': msg}, cors=True)

            if path == '/_llp/admin/variant':
                if not self._check_admin():
                    return
                try:
                    msg = engine.author_variant(body)
                except Exception as err:
                    return self._send_json(400, {'error': str(err)})
                return self._send_json(201, {'ok': True, 'message': msg})

            if path == '/_llp/admin/retire':
                if not self._check_admin():
                    return
                vid = body.get('id', '')
                if not isinstance(vid, str) or not vid:
                    return self._send_json(400, {'error': 'missing id'})
                return self._send_json(200, {'ok': True, 'message': engine.retire_variant(vid)})

            if path == '/_llp/admin/flush':
                if not self._check_admin():
                    return
                return self._send_json(200, {'ok': True, 'step': engine.flush_window()})

            return self._send_json(404, {'error': 'not found'})

    return Handler


def create_server(engine, host='127.0.0.1', port=8080, upstream=None, admin_token=None, quiet=False):
    return ThreadingHTTPServer((host, port), make_handler(engine, upstream, admin_token, quiet))


def main(argv=None):
    ap = argparse.ArgumentParser(prog='living-page', description='Living Landing Page v2 on self.py + embody.py')
    ap.add_argument('--home', default=os.environ.get('LLP_HOME', './data'),
                    help='Directory containing events.jsonl (default: ./data or $LLP_HOME)')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p_serve = sub.add_parser('serve', help='Run the Living Landing Page HTTP server')
    p_serve.add_argument('--host', default='127.0.0.1')
    p_serve.add_argument('--port', type=int, default=8080)
    p_serve.add_argument('--upstream', default=os.environ.get('LLP_UPSTREAM'),
                         help='Optional upstream URL to reverse-proxy and inject snippet.js')
    p_serve.add_argument('--window-size', type=int, default=int(os.environ.get('LLP_WINDOW_SIZE', '20')))
    p_serve.add_argument('--window-seconds', type=int, default=int(os.environ.get('LLP_WINDOW_SECONDS', '0')))
    p_serve.add_argument('--min-lift', type=float, default=float(os.environ.get('LLP_MIN_LIFT', '0.03')))
    p_serve.add_argument('--floor-rate', type=float, default=float(os.environ.get('LLP_FLOOR_RATE', '0.02')))
    p_serve.add_argument('--canary-split', type=float, default=float(os.environ.get('LLP_CANARY_SPLIT', '0.5')))
    p_serve.add_argument('--holdout-split', type=float, default=float(os.environ.get('LLP_HOLDOUT_SPLIT', '0.1')))
    p_serve.add_argument('--admin-token', default=os.environ.get('LLP_ADMIN_TOKEN'))
    p_serve.add_argument('--mind-cmd', default=os.environ.get('LLP_MIND_CMD'))

    p_auth = sub.add_parser('author', help='Author a copy or DOM-patch challenger from JSON string or @file.json')
    p_auth.add_argument('spec')

    p_ret = sub.add_parser('retire', help='Retire a variant by id')
    p_ret.add_argument('id')

    sub.add_parser('status', help='Print current scoreboard JSON')
    sub.add_parser('proof', help='Print verifiable Proof-of-Lift JSON')
    p_wake = sub.add_parser('wake-prompt', help='Print source-in-prompt wake brief')
    p_wake.add_argument('--reason', default='manual')

    args = ap.parse_args(argv)
    if args.cmd == 'serve':
        engine = LivingPageEngine(
            args.home,
            window_size=args.window_size,
            min_lift=args.min_lift,
            floor_rate=args.floor_rate,
            canary_split=args.canary_split,
            holdout_split=args.holdout_split,
            mind_cmd=args.mind_cmd,
            window_seconds=args.window_seconds,
        )
        srv = create_server(engine, args.host, args.port, args.upstream, args.admin_token)
        mode = f'proxy -> {args.upstream}' if args.upstream else 'standalone'
        print(f'Living Landing Page v2 ({mode}) on http://{args.host}:{args.port} | home={Path(args.home).resolve()}',
              flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
    elif args.cmd == 'author':
        raw = Path(args.spec[1:]).read_text() if args.spec.startswith('@') else args.spec
        me, _ = open_body(args.home)
        print(me.run('author_variant', raw))
    elif args.cmd == 'retire':
        me, _ = open_body(args.home)
        print(me.run('retire_variant', args.id))
    elif args.cmd == 'status':
        me, _ = open_body(args.home)
        print(json.dumps(me.view('scoreboard'), indent=2))
    elif args.cmd == 'proof':
        me, _ = open_body(args.home)
        print(json.dumps(me.view('proof'), indent=2))
    elif args.cmd == 'wake-prompt':
        me, _ = open_body(args.home)
        print(build_wake_prompt(me, args.reason))


if __name__ == '__main__':
    main()
