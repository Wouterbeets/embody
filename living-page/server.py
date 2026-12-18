#!/usr/bin/env python3
"""Living Landing Page — Soma HTTP server, reverse proxy, 1-line snippet, and dashboard.

Zero external dependencies (Python 3 stdlib only).
All cognitive state and conversion decisions flow through unmodified:
  - kernels/self.py   (98 lines)
  - kernels/embody.py (90 lines)
All durable state lives in a single file: <home>/events.jsonl.
"""

import argparse
import gzip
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


class LivingPageEngine:
    """Thread-safe Soma runtime bridging HTTP traffic windows to self.py + embody.py."""

    def __init__(self, home, window_size=20, min_lift=0.03, floor_rate=0.02,
                 mind_cmd=None, baseline=None, window_seconds=0):
        self.home = Path(home)
        self.window_size = max(1, int(window_size))
        self.min_lift = float(min_lift)
        self.floor_rate = float(floor_rate)
        self.mind_cmd = mind_cmd
        self.window_seconds = max(0, int(window_seconds))
        self._lock = threading.Lock()

        self.me, self.loop = open_body(self.home, baseline=baseline)
        self.window_views = set()
        self.window_conversions = set()
        self.window_started = time.monotonic()
        self.last_step = None
        self._sync_from_log()

    def _sync_from_log(self):
        self.board = self.me.view('scoreboard')
        self.variants_by_id = {row['id']: row for row in self.board['variants']}
        pending = self.loop.pending.get('/')
        if pending and pending.get('act', {}).get('variant') in self.variants_by_id:
            cand = pending['act']['variant']
            if self.variants_by_id[cand]['status'] != 'retired':
                self.active_variant = cand
                return
        self.active_variant = self.board['incumbent'] or self.board['baseline']

    def active_spec(self):
        with self._lock:
            return dict(self.variants_by_id[self.active_variant])

    def _should_rollover_before_new_visitor(self, visitor_id):
        if visitor_id in self.window_views:
            return False
        if len(self.window_views) >= self.window_size:
            return True
        if (self.window_seconds > 0 and self.window_views
                and (time.monotonic() - self.window_started) >= self.window_seconds):
            return True
        return False

    def _close_window_locked(self):
        views = len(self.window_views)
        if views == 0:
            return None
        conversions = len(self.window_conversions)
        rate = round(conversions / views, 4)
        inc_id = self.board['incumbent'] or self.board['baseline']
        inc_row = self.variants_by_id.get(inc_id) or {}
        inc_rate = float(inc_row['rate']) if inc_row.get('rate') is not None else 0.0
        lifted = bool(rate >= round(inc_rate + self.min_lift, 6))
        healthy = bool(rate >= self.floor_rate)
        obs = {
            'subject': '/',
            'window': self.board['windows'] + 1,
            'variant': self.active_variant,
            'views': views,
            'conversions': conversions,
            'rate': rate,
            'baseline_rate': inc_rate,
            'lifted': lifted,
            'healthy': healthy,
        }
        step = self.loop.tick(obs, lambda s: self.me.view('propose', json.dumps(s)))
        event_name = 'embody.wake' if step['wake'] else 'embody.step'
        self.me.hear({'name': event_name, 'payload': step})
        self.last_step = step

        self.window_views.clear()
        self.window_conversions.clear()
        self.window_started = time.monotonic()
        self._sync_from_log()

        if step['wake']:
            prompt = build_wake_prompt(self.me, step['wake'])
            (self.home / 'last_wake_prompt.md').write_text(prompt)
            if self.mind_cmd:
                threading.Thread(
                    target=self._run_mind_hook, args=(prompt,), daemon=True
                ).start()
        return step

    def _run_mind_hook(self, prompt):
        try:
            proc = subprocess.run(
                self.mind_cmd,
                shell=True,
                input=prompt,
                text=True,
                capture_output=True,
                timeout=120,
            )
            out = (proc.stdout or '').strip()
            if proc.returncode == 0 and out:
                match = re.search(r'\{.*\}', out, re.DOTALL)
                if match:
                    spec = json.loads(match.group(0))
                    self.author_variant(spec)
        except Exception as exc:
            sys.stderr.write(f'[living-page] mind hook error: {exc}\n')

    def record_view(self, visitor_id):
        with self._lock:
            if self._should_rollover_before_new_visitor(visitor_id):
                self._close_window_locked()
            self.window_views.add(visitor_id)
            return dict(self.variants_by_id[self.active_variant])

    def record_conversion(self, visitor_id, variant_id=None):
        with self._lock:
            if variant_id and variant_id != self.active_variant:
                return False
            if visitor_id not in self.window_views:
                if self._should_rollover_before_new_visitor(visitor_id):
                    self._close_window_locked()
                self.window_views.add(visitor_id)
            already = visitor_id in self.window_conversions
            self.window_conversions.add(visitor_id)
            return not already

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

    def status(self):
        with self._lock:
            pending = self.loop.pending.get('/')
            scores = {
                k: {'kept': v[0], 'missed': v[1], 'trust': round(v[0] / (v[0] + v[1]), 4)}
                for k, v in sorted(self.loop.score.items())
                if v != [1, 1]
            }
            return {
                'active_variant': self.active_variant,
                'window_size': self.window_size,
                'window_views': len(self.window_views),
                'window_conversions': len(self.window_conversions),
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
  :root {{ --accent: {accent}; --bg: #0b1020; --card: #121a30; --fg: #f3f6ff; --muted: #9aa7c7; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: radial-gradient(circle at top, #172344, var(--bg) 60%); color: var(--fg); min-height: 100vh; display: grid; place-items: center; padding: 24px; }}
  main {{ max-width: 720px; width: 100%; background: rgba(18,26,48,.88); border: 1px solid rgba(255,255,255,.1); border-radius: 20px; padding: 48px 40px; box-shadow: 0 24px 64px rgba(0,0,0,.45); }}
  .badge {{ display: inline-block; padding: 6px 12px; border-radius: 999px; background: rgba(255,255,255,.08); color: #dbe7ff; font-size: 13px; letter-spacing: .03em; margin-bottom: 20px; }}
  h1 {{ font-size: clamp(2rem, 4.5vw, 3.1rem); line-height: 1.08; margin: 0 0 18px; letter-spacing: -.02em; }}
  .sub {{ font-size: 1.15rem; line-height: 1.55; color: var(--muted); margin: 0 0 32px; }}
  .cta {{ display: inline-block; padding: 15px 28px; border-radius: 12px; background: var(--accent); color: #fff; font-weight: 650; text-decoration: none; font-size: 1.05rem; transition: transform .12s ease, opacity .12s ease; cursor: pointer; border: 0; }}
  .cta:hover {{ transform: translateY(-1px); opacity: .94; }}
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
    <a href="/_llp/dashboard">Live Bet Dashboard &rarr;</a>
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
  var s = document.currentScript;
  var origin = s ? new URL(s.src, window.location.href).origin : window.location.origin;
  var vid = window.__LLP_VID__ || null;
  var m = document.cookie.match(/(?:^|;\s*)llp_vid=([^;]+)/);
  if (!vid && m) vid = decodeURIComponent(m[1]);
  if (!vid) {
    try { vid = localStorage.getItem('llp_vid'); } catch (e) {}
  }
  if (!vid) {
    vid = 'v_' + Math.random().toString(36).slice(2) + Date.now().toString(36);
    try { localStorage.setItem('llp_vid', vid); } catch (e) {}
  }
  var safeHref = function(u){ return typeof u === 'string' && /^(#|\/|https?:\/\/)/.test(u); };
  var safeHex = function(c){ return typeof c === 'string' && /^#[0-9a-fA-F]{3,8}$/.test(c); };
  var countParam = window.__LLP_COUNTED__ ? '0' : '1';
  fetch(origin + '/_llp/variant?vid=' + encodeURIComponent(vid) + '&count=' + countParam, {credentials: 'include'})
    .then(function(r){ return r.json(); })
    .then(function(data){
      var v = data.variant || {};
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
      var sent = false;
      var fire = function(){
        if (sent) return;
        sent = true;
        var body = JSON.stringify({vid: data.visitor_id || vid, variant: v.id});
        if (navigator.sendBeacon) {
          navigator.sendBeacon(origin + '/_llp/convert', new Blob([body], {type: 'application/json'}));
        } else {
          fetch(origin + '/_llp/convert', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: body, keepalive: true, credentials: 'include'});
        }
      };
      document.querySelectorAll('[data-llp-convert], [data-llp="cta_text"]').forEach(function(el){
        el.addEventListener('click', fire);
      });
    })
    .catch(function(){});
})();
'''


def render_dashboard(status, host):
    e = html.escape
    board = status['scoreboard']
    active = status['active_variant']
    pending = status['pending_bet']
    rows_html = []
    for r in board['variants']:
        badge = r['status']
        if r['id'] == active and badge == 'queued':
            badge = 'testing'
        rate_s = f"{r['rate']*100:.1f}%" if r['rate'] is not None else '—'
        rows_html.append(
            f"<tr><td><code>{e(r['id'])}</code></td>"
            f"<td><span class='st st-{e(badge)}'>{e(badge)}</span></td>"
            f"<td>{r['views']}</td><td>{r['conversions']}</td><td><strong>{rate_s}</strong></td>"
            f"<td>{e(r['headline'])}</td><td>{e(r['cta_text'])}</td></tr>"
        )
    wakes_html = ''.join(
        f"<li>Window {w.get('window')}: <strong>{e(str(w.get('reason')))}</strong> on "
        f"<code>{e(str(w.get('variant')))}</code> ({w.get('conversions')}/{w.get('views')} = "
        f"{(w.get('rate') or 0)*100:.1f}%)</li>"
        for w in reversed(board['wakes'])
    ) or '<li class="muted">No wake events yet.</li>'
    scores_html = ''.join(
        f"<li><code>{e(k)}</code>: kept={v['kept']}, missed={v['missed']} (trust {v['trust']:.2f})</li>"
        for k, v in status['trust_scores'].items()
    ) or '<li class="muted">No bets scored yet.</li>'
    bet_summary = (
        f"<code>{e(pending['id'])}</code> &rarr; expect <code>{e(json.dumps(pending['expect']))}</code> "
        f"(remaining windows: {pending['within']})"
        if pending else 'None (waiting for first window)'
    )
    snippet_tag = f'<script src="https://{e(host)}/_llp/snippet.js" async></script>'
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Living Landing Page — Dashboard</title>
<style>
  body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0b1020; color: #eef2ff; padding: 28px; }}
  .wrap {{ max-width: 1020px; margin: 0 auto; }}
  h1 {{ margin: 0 0 6px; font-size: 1.7rem; }}
  .muted {{ color: #8c9bc0; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin: 20px 0; }}
  .card {{ background: #131c34; border: 1px solid rgba(255,255,255,.08); border-radius: 14px; padding: 16px 18px; }}
  .k {{ font-size: .78rem; text-transform: uppercase; letter-spacing: .05em; color: #8c9bc0; }}
  .v {{ font-size: 1.35rem; font-weight: 650; margin-top: 6px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 12px; font-size: .92rem; }}
  th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid rgba(255,255,255,.08); }}
  th {{ color: #8c9bc0; font-weight: 600; }}
  .st {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: .78rem; font-weight: 600; }}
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
  <h1>Living Landing Page</h1>
  <p class="muted">188-line cognitive substrate (<code>self.py</code> + <code>embody.py</code>). <a href="/">View live page &rarr;</a> &middot; <a href="/_llp/status">JSON status</a></p>
  <div class="grid">
    <div class="card"><div class="k">Active Variant</div><div class="v"><code>{e(active)}</code></div></div>
    <div class="card"><div class="k">Incumbent</div><div class="v"><code>{e(str(board['incumbent']))}</code></div></div>
    <div class="card"><div class="k">Current Window</div><div class="v">{status['window_views']} / {status['window_size']} views ({status['window_conversions']} conv)</div></div>
    <div class="card"><div class="k">Completed Windows</div><div class="v">{board['windows']}</div></div>
  </div>
  <div class="card" style="margin-bottom:16px">
    <div class="k">Active Embody Bet</div>
    <p style="margin:8px 0 0">{bet_summary}</p>
  </div>
  <div class="card" style="margin-bottom:16px">
    <div class="k">Variants</div>
    <table>
      <thead><tr><th>ID</th><th>Status</th><th>Views</th><th>Conv</th><th>CVR</th><th>Headline</th><th>CTA</th></tr></thead>
      <tbody>{''.join(rows_html)}</tbody>
    </table>
  </div>
  <div class="grid">
    <div class="card"><div class="k">Laplace Trust Scores</div><ul>{scores_html}</ul></div>
    <div class="card"><div class="k">Recent Wake Events</div><ul>{wakes_html}</ul></div>
  </div>
  <div class="card" style="margin-top:16px">
    <div class="k">1-Line Embed Snippet (for any existing site)</div>
    <pre><code>{e(snippet_tag)}</code></pre>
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
            if length > 65536:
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

        def do_GET(self):
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path == '/_llp/health':
                st = engine.status()
                return self._send_json(200, {
                    'ok': True,
                    'active_variant': st['active_variant'],
                    'incumbent': st['scoreboard']['incumbent'],
                    'windows': st['scoreboard']['windows'],
                    'window_views': st['window_views'],
                })
            if path == '/_llp/status':
                return self._send_json(200, engine.status())
            if path == '/_llp/dashboard':
                host = self.headers.get('Host', 'localhost')
                return self._send(200, render_dashboard(engine.status(), host),
                                  'text/html; charset=utf-8')
            if path == '/_llp/snippet.js':
                return self._send(200, render_snippet_js(),
                                  'application/javascript; charset=utf-8', cors=True)
            if path == '/_llp/variant':
                vid, is_new = self._visitor_id(qs.get('vid', [None])[0])
                count = qs.get('count', ['0'])[0] == '1'
                spec = engine.record_view(vid) if count else engine.active_spec()
                headers = [('Set-Cookie', f'llp_vid={vid}; Path=/; SameSite=Lax')] if is_new else []
                return self._send_json(200, {'visitor_id': vid, 'variant': spec},
                                       cors=True, extra_headers=headers)

            if upstream_base:
                return self._proxy_get(path, parsed.query)

            if path == '/':
                vid, is_new = self._visitor_id()
                spec = engine.record_view(vid)
                headers = [('Set-Cookie', f'llp_vid={vid}; Path=/; SameSite=Lax')] if is_new else []
                return self._send(200, render_landing_page(spec, vid),
                                  'text/html; charset=utf-8', extra_headers=headers)
            return self._send_json(404, {'error': 'not found'})

        def _proxy_get(self, path, query):
            url = upstream_base + path + (f'?{query}' if query else '')
            req = urllib.request.Request(url, headers={
                'User-Agent': self.headers.get('User-Agent', 'living-page-proxy/1'),
                'Accept': self.headers.get('Accept', '*/*'),
                'Accept-Encoding': 'identity',
            })
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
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
                return self._send(err.code, err.read(), err.headers.get('Content-Type', 'text/plain'))
            except Exception as err:
                return self._send_json(502, {'error': f'upstream error: {err}'})

            if 'text/html' in ctype.lower():
                vid, is_new = self._visitor_id()
                engine.record_view(vid)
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
                spec = engine.record_view(vid)
                headers = [('Set-Cookie', f'llp_vid={vid}; Path=/; SameSite=Lax')] if is_new else []
                return self._send_json(200, {'ok': True, 'vid': vid, 'variant': spec['id']},
                                       cors=True, extra_headers=headers)

            if path == '/_llp/convert':
                vid, _ = self._visitor_id(body.get('vid'))
                counted = engine.record_conversion(vid, variant_id=body.get('variant'))
                return self._send_json(200, {
                    'ok': True,
                    'counted': counted,
                    'vid': vid,
                    'variant': engine.active_variant,
                }, cors=True)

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
                msg = engine.retire_variant(vid)
                return self._send_json(200, {'ok': True, 'message': msg})

            if path == '/_llp/admin/flush':
                if not self._check_admin():
                    return
                step = engine.flush_window()
                return self._send_json(200, {'ok': True, 'step': step})

            return self._send_json(404, {'error': 'not found'})

    return Handler


def create_server(engine, host='127.0.0.1', port=8080, upstream=None, admin_token=None, quiet=False):
    return ThreadingHTTPServer((host, port), make_handler(engine, upstream, admin_token, quiet))


def main(argv=None):
    ap = argparse.ArgumentParser(prog='living-page', description='Living Landing Page on self.py + embody.py')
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
    p_serve.add_argument('--admin-token', default=os.environ.get('LLP_ADMIN_TOKEN'))
    p_serve.add_argument('--mind-cmd', default=os.environ.get('LLP_MIND_CMD'),
                         help='Optional shell command invoked on embody.wake (reads prompt on stdin, emits variant JSON on stdout)')

    p_auth = sub.add_parser('author', help='Author a challenger variant from JSON string or @file.json')
    p_auth.add_argument('spec', help='JSON object or @path/to/variant.json')

    p_ret = sub.add_parser('retire', help='Retire a variant by id')
    p_ret.add_argument('id')

    sub.add_parser('status', help='Print current scoreboard JSON')
    p_wake = sub.add_parser('wake-prompt', help='Print the source-in-prompt wake brief for a visiting mind')
    p_wake.add_argument('--reason', default='manual')

    args = ap.parse_args(argv)
    if args.cmd == 'serve':
        engine = LivingPageEngine(
            args.home,
            window_size=args.window_size,
            min_lift=args.min_lift,
            floor_rate=args.floor_rate,
            mind_cmd=args.mind_cmd,
            window_seconds=args.window_seconds,
        )
        srv = create_server(engine, args.host, args.port, args.upstream, args.admin_token)
        mode = f'proxy -> {args.upstream}' if args.upstream else 'standalone'
        print(f'Living Landing Page ({mode}) on http://{args.host}:{args.port} | home={Path(args.home).resolve()}',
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
    elif args.cmd == 'wake-prompt':
        me, _ = open_body(args.home)
        print(build_wake_prompt(me, args.reason))


if __name__ == '__main__':
    main()
