#!/usr/bin/env python3
"""End-to-end live HTTP, rollback, promotion, drift, cold-restart, and proxy tests."""

import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from server import LivingPageEngine, create_server


def http_req(url, method='GET', body=None, headers=None):
    data = json.dumps(body).encode('utf-8') if body is not None else None
    hdrs = dict(headers or {})
    if data is not None:
        hdrs.setdefault('Content-Type', 'application/json')
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, dict(resp.headers), resp.read().decode('utf-8')
    except urllib.error.HTTPError as err:
        with err:
            return err.code, dict(err.headers), err.read().decode('utf-8')


def simulate_window(base_url, count, conversions, prefix='u', variant=None):
    """Drive `count` unique visitors through GET / and `conversions` through POST /_llp/convert."""
    for i in range(count):
        vid = f'{prefix}_{i}'
        code, _, html_body = http_req(f'{base_url}/', headers={'Cookie': f'llp_vid={vid}'})
        assert code == 200, f'GET / failed: {code}'
        if i < conversions:
            payload = {'vid': vid}
            if variant:
                payload['variant'] = variant
            ccode, _, _ = http_req(f'{base_url}/_llp/convert', method='POST', body=payload)
            assert ccode == 200, f'POST /_llp/convert failed: {ccode}'
    return html_body


class LiveServerCase(unittest.TestCase):
    def start_app(self, home, **kwargs):
        admin_token = kwargs.pop('admin_token', 'test-secret')
        upstream = kwargs.pop('upstream', None)
        engine = LivingPageEngine(home, **kwargs)
        srv = create_server(engine, '127.0.0.1', 0, upstream=upstream,
                            admin_token=admin_token, quiet=True)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return engine, srv, f'http://127.0.0.1:{port}'

    def stop_app(self, srv):
        srv.shutdown()
        srv.server_close()

    def test_bad_challenger_auto_rollback_and_wake(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv, base = self.start_app(home, window_size=10, min_lift=0.05, floor_rate=0.05)
            try:
                # Window 1: baseline establishes 20% CVR (2/10)
                simulate_window(base, 10, 2, prefix='w1')
                http_req(f'{base}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})

                # Author bad challenger
                code, _, _ = http_req(
                    f'{base}/_llp/admin/variant',
                    method='POST',
                    headers={'X-LLP-Token': 'test-secret'},
                    body={
                        'id': 'v_bad',
                        'headline': 'Weak Generic Headline',
                        'subhead': 'Nothing compelling here.',
                        'cta_text': 'Click maybe',
                        'cta_href': '#signup',
                    },
                )
                self.assertEqual(code, 201)

                # Window 2 (baseline, 20%) closes -> embody picks try:v_bad (within=2)
                simulate_window(base, 10, 2, prefix='w2')
                http_req(f'{base}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})

                _, _, st_raw = http_req(f'{base}/_llp/status')
                st = json.loads(st_raw)
                self.assertEqual(st['active_variant'], 'v_bad')
                self.assertEqual(st['pending_bet']['id'], 'try:v_bad')
                self.assertEqual(st['pending_bet']['within'], 2)

                # Live GET / actually renders v_bad
                _, _, page = http_req(f'{base}/', headers={'Cookie': 'llp_vid=w3_0'})
                self.assertIn('Weak Generic Headline', page)

                # Window 3 (v_bad, 0/10): trial continues (within 2 -> 1)
                simulate_window(base, 10, 0, prefix='w3')
                http_req(f'{base}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})
                st = json.loads(http_req(f'{base}/_llp/status')[2])
                self.assertEqual(st['active_variant'], 'v_bad')
                self.assertEqual(st['pending_bet']['within'], 1)

                # Window 4 (v_bad, 1/10 = 10% < 25%): bet misses -> auto-rollback + wake!
                simulate_window(base, 10, 1, prefix='w4')
                http_req(f'{base}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})
                st = json.loads(http_req(f'{base}/_llp/status')[2])
                self.assertEqual(st['active_variant'], 'baseline')
                self.assertEqual(st['scoreboard']['incumbent'], 'baseline')
                self.assertEqual(st['trust_scores']['try:v_bad']['missed'], 2)

                v_bad_row = {r['id']: r for r in st['scoreboard']['variants']}['v_bad']
                self.assertEqual(v_bad_row['status'], 'falsified')
                self.assertEqual(len(st['scoreboard']['wakes']), 1)
                self.assertEqual(st['scoreboard']['wakes'][0]['reason'], 'miss')

                # Live page immediately back to baseline
                _, _, page = http_req(f'{base}/', headers={'Cookie': 'llp_vid=after_rollback'})
                self.assertIn('Ship landing pages that prove their own conversion lift.', page)

                # Wake prompt written with verbatim kernels
                wake_md = (home / 'last_wake_prompt.md').read_text()
                self.assertIn('class Self:', wake_md)
                self.assertIn('class Loop:', wake_md)
            finally:
                self.stop_app(srv)

    def test_winning_challenger_promoted_and_drift_wakes(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv, base = self.start_app(home, window_size=10, min_lift=0.05, floor_rate=0.05)
            try:
                # Baseline: 10% CVR (1/10)
                simulate_window(base, 10, 1, prefix='b1')
                http_req(f'{base}/_llp/admin/variant', method='POST',
                         headers={'X-LLP-Token': 'test-secret'},
                         body={
                             'id': 'v_win',
                             'headline': 'Cut cloud bills 40% in 5 minutes',
                             'subhead': 'Proven on 400+ production clusters.',
                             'cta_text': 'Scan my cluster free',
                             'cta_href': '#signup',
                             'accent': '#16a34a',
                         })
                # Roll over via visitor 11 arriving naturally (no manual flush!)
                code, _, page = http_req(f'{base}/', headers={'Cookie': 'llp_vid=w2_0'})
                self.assertEqual(code, 200)
                self.assertIn('Cut cloud bills 40% in 5 minutes', page)

                # v_win gets 40% CVR (4/10) -> beats 10% + 5% immediately!
                simulate_window(base, 10, 4, prefix='w2')
                http_req(f'{base}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})

                st = json.loads(http_req(f'{base}/_llp/status')[2])
                self.assertEqual(st['active_variant'], 'v_win')
                self.assertEqual(st['scoreboard']['incumbent'], 'v_win')
                by_id = {r['id']: r for r in st['scoreboard']['variants']}
                self.assertEqual(by_id['v_win']['status'], 'incumbent')
                self.assertEqual(by_id['baseline']['status'], 'superseded')
                # Superseded baseline must NOT be re-proposed as a challenger
                self.assertEqual(st['pending_bet']['id'], 'hold:v_win')

                # World drift: conversion on v_win crashes to 0% (< floor_rate 5%)
                simulate_window(base, 10, 0, prefix='drift')
                http_req(f'{base}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})
                st = json.loads(http_req(f'{base}/_llp/status')[2])
                self.assertEqual(st['active_variant'], 'v_win')  # stays live, never dark
                self.assertEqual(len(st['scoreboard']['wakes']), 1)
                self.assertEqual(st['scoreboard']['wakes'][0]['reason'], 'miss')
                self.assertEqual(st['scoreboard']['wakes'][0]['variant'], 'v_win')
            finally:
                self.stop_app(srv)

    def test_cold_restart_mid_bet_preserves_exact_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv1, base1 = self.start_app(home, window_size=10, min_lift=0.05, floor_rate=0.05)
            try:
                # Window 1 + 2 on baseline so hold:baseline actually scores kept=2
                simulate_window(base1, 10, 2, prefix='c0')
                http_req(f'{base1}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})
                simulate_window(base1, 10, 2, prefix='c1')
                http_req(f'{base1}/_llp/admin/variant', method='POST',
                         headers={'X-LLP-Token': 'test-secret'},
                         body={'id': 'v_mid', 'headline': 'Mid-bet headline', 'cta_text': 'Try'})
                http_req(f'{base1}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})

                # 1st losing window of v_mid (within 2 -> 1)
                simulate_window(base1, 10, 0, prefix='c2')
                http_req(f'{base1}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})
                before = json.loads(http_req(f'{base1}/_llp/status')[2])
                self.assertEqual(before['active_variant'], 'v_mid')
                self.assertEqual(before['pending_bet']['within'], 1)
                self.assertEqual(before['trust_scores']['hold:baseline']['kept'], 2)
            finally:
                self.stop_app(srv1)

            # Brand-new process / engine reading ONLY events.jsonl
            _, srv2, base2 = self.start_app(home, window_size=10, min_lift=0.05, floor_rate=0.05)
            try:
                after = json.loads(http_req(f'{base2}/_llp/status')[2])
                self.assertEqual(after['active_variant'], 'v_mid')
                self.assertEqual(after['pending_bet'], before['pending_bet'])
                self.assertEqual(after['trust_scores'], before['trust_scores'])
                self.assertEqual(after['scoreboard'], before['scoreboard'])

                # One more losing window immediately settles remaining within=1 and rolls back
                simulate_window(base2, 10, 0, prefix='c3')
                http_req(f'{base2}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})
                settled = json.loads(http_req(f'{base2}/_llp/status')[2])
                self.assertEqual(settled['active_variant'], 'baseline')
                self.assertEqual(settled['trust_scores']['try:v_mid']['missed'], 2)
            finally:
                self.stop_app(srv2)

    def test_reverse_proxy_and_snippet_injection(self):
        class UpstreamHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = b'<html><body><h1 data-llp="headline">Origin Title</h1><a data-llp="cta_text">Go</a></body></html>'
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        upstream_srv = ThreadingHTTPServer(('127.0.0.1', 0), UpstreamHandler)
        upstream_url = f'http://127.0.0.1:{upstream_srv.server_address[1]}'
        threading.Thread(target=upstream_srv.serve_forever, daemon=True).start()

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv, base = self.start_app(home, upstream=upstream_url, window_size=10)
            try:
                code, hdrs, body = http_req(f'{base}/')
                self.assertEqual(code, 200)
                self.assertIn('Origin Title', body)
                self.assertIn('/_llp/snippet.js', body)
                self.assertIn('window.__LLP_COUNTED__=1', body)
                self.assertIn('llp_vid=', hdrs.get('Set-Cookie', ''))

                # Snippet JS served with CORS
                scode, shdrs, sbody = http_req(f'{base}/_llp/snippet.js')
                self.assertEqual(scode, 200)
                self.assertEqual(shdrs.get('Access-Control-Allow-Origin'), '*')
                self.assertIn('/_llp/variant', sbody)

                # Stale variant conversion rejected, active variant conversion counted once
                _, _, r1 = http_req(f'{base}/_llp/convert', method='POST',
                                    body={'vid': 'x1', 'variant': 'old_variant'})
                self.assertFalse(json.loads(r1)['counted'])
                _, _, r2 = http_req(f'{base}/_llp/convert', method='POST',
                                    body={'vid': 'x1', 'variant': 'baseline'})
                self.assertTrue(json.loads(r2)['counted'])
                _, _, r3 = http_req(f'{base}/_llp/convert', method='POST',
                                    body={'vid': 'x1', 'variant': 'baseline'})
                self.assertFalse(json.loads(r3)['counted'])
            finally:
                self.stop_app(srv)
                upstream_srv.shutdown()
                upstream_srv.server_close()

    def test_security_gates_and_dashboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv, base = self.start_app(home, admin_token='top-secret')
            try:
                # Missing/wrong token rejected
                code, _, _ = http_req(f'{base}/_llp/admin/variant', method='POST',
                                      body={'id': 'v1', 'headline': 'Hi', 'cta_text': 'Go'})
                self.assertEqual(code, 403)
                code, _, _ = http_req(f'{base}/_llp/admin/variant', method='POST',
                                      headers={'X-LLP-Token': 'wrong'},
                                      body={'id': 'v1', 'headline': 'Hi', 'cta_text': 'Go'})
                self.assertEqual(code, 403)

                # Unsafe javascript: href rejected
                code, _, _ = http_req(f'{base}/_llp/admin/variant', method='POST',
                                      headers={'X-LLP-Token': 'top-secret'},
                                      body={'id': 'v_xss', 'headline': 'Hi', 'cta_text': 'Go',
                                            'cta_href': 'javascript:alert(1)'})
                self.assertEqual(code, 400)

                # Unsafe accent rejected
                code, _, _ = http_req(f'{base}/_llp/admin/variant', method='POST',
                                      headers={'X-LLP-Token': 'top-secret'},
                                      body={'id': 'v_css', 'headline': 'Hi', 'cta_text': 'Go',
                                            'accent': '#fff;background:red'})
                self.assertEqual(code, 400)

                # HTML in headline is escaped on dashboard
                code, _, _ = http_req(f'{base}/_llp/admin/variant', method='POST',
                                      headers={'X-LLP-Token': 'top-secret'},
                                      body={'id': 'v_esc', 'headline': '<script>alert(1)</script>',
                                            'cta_text': 'Go'})
                self.assertEqual(code, 201)
                dcode, _, dash = http_req(f'{base}/_llp/dashboard')
                self.assertEqual(dcode, 200)
                self.assertNotIn('<script>alert(1)</script>', dash)
                self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', dash)

                hcode, _, health = http_req(f'{base}/_llp/health')
                self.assertEqual(hcode, 200)
                self.assertTrue(json.loads(health)['ok'])
            finally:
                self.stop_app(srv)

    def test_mind_wake_hook_authors_recovery_challenger(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            mind_script = Path(tmp) / 'mock_mind.py'
            mind_script.write_text(
                'import json, sys\n'
                'prompt = sys.stdin.read()\n'
                'assert "class Self:" in prompt and "class Loop:" in prompt\n'
                'print(json.dumps({"id": "v_recovery", "headline": "Recovered by visiting mind", '
                '"cta_text": "Claim demo", "cta_href": "#signup"}))\n'
            )
            _, srv, base = self.start_app(
                home,
                window_size=5,
                floor_rate=0.20,
                mind_cmd=f'{sys.executable} {mind_script}',
            )
            try:
                # Window 1: baseline healthy (2/5 = 40%) -> hold:baseline active
                simulate_window(base, 5, 2, prefix='m1')
                http_req(f'{base}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})

                # Window 2: traffic drops to 0% -> hold:baseline misses -> wake triggers mock_mind!
                simulate_window(base, 5, 0, prefix='m2')
                http_req(f'{base}/_llp/admin/flush', method='POST',
                         headers={'X-LLP-Token': 'test-secret'})

                # Wait briefly for async mind hook thread to author v_recovery
                deadline = time.time() + 5.0
                found = False
                while time.time() < deadline:
                    st = json.loads(http_req(f'{base}/_llp/status')[2])
                    ids = {r['id'] for r in st['scoreboard']['variants']}
                    if 'v_recovery' in ids:
                        found = True
                        break
                    time.sleep(0.05)
                self.assertTrue(found, 'mind wake hook did not author v_recovery')
            finally:
                self.stop_app(srv)


if __name__ == '__main__':
    unittest.main()
