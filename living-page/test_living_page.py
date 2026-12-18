#!/usr/bin/env python3
"""End-to-end tests for Living Landing Page v2:
- Same-window canary A/B split, promotion, rollback & wake
- Permanent baseline holdout & statistical Proof-of-Lift receipt
- Zero-markup DOM snapshot + scroll/unlock/section/rage-click telemetry
- Surgical CSS-selector patches + strict XSS/CSS security guards
- Cold restart mid-canary from events.jsonl alone
- Reverse-proxy injection + mind wake hook
"""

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


def drive_arm_rates(base_url, count, rate_by_variant, prefix='u', default_rate=0.10):
    """Send `count` visitors through GET /, converting deterministically per assigned arm."""
    seen = {}
    for i in range(count):
        vid = f'{prefix}_{i}'
        code, hdrs, _ = http_req(f'{base_url}/', headers={'Cookie': f'llp_vid={vid}'})
        assert code == 200
        arm = hdrs.get('X-LLP-Variant') or hdrs.get('x-llp-variant') or 'baseline'
        idx = seen.get(arm, 0)
        seen[arm] = idx + 1
        target = rate_by_variant.get(arm, default_rate)
        # Convert when floor((idx+1)*target) > floor(idx*target) -> exact target rate!
        if int((idx + 1) * target + 1e-9) > int(idx * target + 1e-9):
            ccode, _, _ = http_req(f'{base_url}/_llp/convert', method='POST',
                                   body={'vid': vid, 'variant': arm})
            assert ccode == 200
    return seen


class LiveServerV2Case(unittest.TestCase):
    def start_app(self, home, **kwargs):
        admin_token = kwargs.pop('admin_token', 'test-secret')
        upstream = kwargs.pop('upstream', None)
        engine = LivingPageEngine(home, **kwargs)
        srv = create_server(engine, '127.0.0.1', 0, upstream=upstream,
                            admin_token=admin_token, quiet=True)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return engine, srv, f'http://127.0.0.1:{port}'

    def stop_app(self, srv):
        srv.shutdown()
        srv.server_close()

    def test_canary_bad_challenger_auto_rollback_and_wake(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv, base = self.start_app(home, window_size=20, min_lift=0.05, floor_rate=0.05, canary_split=0.5)
            try:
                # Window 1: baseline establishes 20% CVR
                drive_arm_rates(base, 20, {'baseline': 0.20}, prefix='w1')
                http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})

                # Author bad surgical-patch challenger
                code, _, _ = http_req(
                    f'{base}/_llp/admin/variant', method='POST',
                    headers={'X-LLP-Token': 'test-secret'},
                    body={
                        'id': 'v_bad',
                        'hypothesis': 'Weak CTA rewrite',
                        'patches': [{'selector': 'h1', 'text': 'Boring Title'}],
                    },
                )
                self.assertEqual(code, 201)

                # Window 2 closes -> embody launches same-window canary try:v_bad (50/50 vs baseline)
                drive_arm_rates(base, 20, {'baseline': 0.20}, prefix='w2')
                http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})

                st = json.loads(http_req(f'{base}/_llp/status')[2])
                self.assertEqual(st['allocation']['mode'], 'canary')
                self.assertEqual(st['allocation']['challenger'], 'v_bad')
                self.assertEqual(st['allocation']['control'], 'baseline')
                self.assertEqual(st['pending_bet']['id'], 'try:v_bad')

                # Canary window 1: baseline 20%, v_bad 0% -> trial continues (within 2 -> 1)
                seen1 = drive_arm_rates(base, 20, {'baseline': 0.20, 'v_bad': 0.0}, prefix='w3')
                self.assertGreater(seen1.get('baseline', 0), 0)
                self.assertGreater(seen1.get('v_bad', 0), 0)
                http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})
                st = json.loads(http_req(f'{base}/_llp/status')[2])
                self.assertEqual(st['pending_bet']['within'], 1)

                # Canary window 2: baseline 20%, v_bad 10% -> misses -> auto-rollback + wake!
                drive_arm_rates(base, 20, {'baseline': 0.20, 'v_bad': 0.10}, prefix='w4')
                http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})

                st = json.loads(http_req(f'{base}/_llp/status')[2])
                self.assertEqual(st['allocation']['mode'], 'hold')
                self.assertEqual(st['active_variant'], 'baseline')
                self.assertEqual(st['trust_scores']['try:v_bad']['missed'], 2)
                by_id = {r['id']: r for r in st['scoreboard']['variants']}
                self.assertEqual(by_id['v_bad']['status'], 'falsified')
                self.assertEqual(len(st['scoreboard']['wakes']), 1)
                self.assertTrue((home / 'last_wake_prompt.md').exists())
            finally:
                self.stop_app(srv)

    def test_canary_winner_promoted_holdout_and_verifiable_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv, base = self.start_app(
                home, window_size=40, min_lift=0.05, floor_rate=0.05,
                canary_split=0.5, holdout_split=0.2,
            )
            try:
                # Baseline window + author strong challenger
                drive_arm_rates(base, 40, {'baseline': 0.10}, prefix='b1')
                http_req(f'{base}/_llp/admin/variant', method='POST',
                         headers={'X-LLP-Token': 'test-secret'},
                         body={
                             'id': 'v_win',
                             'hypothesis': 'Remove lock friction and sharpen CTA',
                             'patches': [{'selector': '#btn-skip', 'text': 'Launch live agent ->'}],
                         })
                http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})

                # Same-window canary: baseline 10% vs v_win 50% (massive real lift!)
                seen = drive_arm_rates(base, 40, {'baseline': 0.10, 'v_win': 0.50}, prefix='c1')
                self.assertGreater(seen['baseline'], 10)
                self.assertGreater(seen['v_win'], 10)
                http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})

                st = json.loads(http_req(f'{base}/_llp/status')[2])
                self.assertEqual(st['scoreboard']['incumbent'], 'v_win')
                self.assertEqual(st['allocation']['mode'], 'hold')
                self.assertEqual(st['allocation']['holdout'], 0.2)
                by_id = {r['id']: r for r in st['scoreboard']['variants']}
                self.assertEqual(by_id['baseline']['status'], 'superseded')
                self.assertEqual(st['pending_bet']['id'], 'hold:v_win')

                # Run 2 post-promotion holdout windows (80% v_win / 20% baseline) to accumulate proof n>=30/arm
                for w in ('h1', 'h2', 'h3'):
                    drive_arm_rates(base, 50, {'baseline': 0.10, 'v_win': 0.50}, prefix=w)
                    http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})

                # Verify Proof-of-Lift receipt!
                code, _, raw = http_req(f'{base}/_llp/proof.json')
                self.assertEqual(code, 200)
                proof = json.loads(raw)
                s = proof['summary']
                self.assertTrue(s['significant'], f'expected significant lift, got: {s}')
                self.assertGreater(s['abs_lift'], 0.25)
                self.assertLess(s['p_value'], 0.01)
                self.assertGreater(s['incremental_conversions'], 10.0)
                self.assertTrue(proof['ledger_sha256'])

                pcode, _, phtml = http_req(f'{base}/_llp/proof')
                self.assertEqual(pcode, 200)
                self.assertIn('VERIFIED', phtml)
            finally:
                self.stop_app(srv)

    def test_snapshot_and_dropoff_telemetry_fold(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv, base = self.start_app(home, window_size=10)
            try:
                # First visitor checks variant -> server requests snapshot
                _, _, vraw = http_req(f'{base}/_llp/variant?vid=u1&count=1&device=mobile&locked=1')
                vdata = json.loads(vraw)
                self.assertTrue(vdata['needs_snapshot'])

                # Browser posts zero-markup DOM snapshot
                scode, _, _ = http_req(f'{base}/_llp/snapshot', method='POST', body={
                    'url': 'https://embody.beets.cloud/',
                    'title': 'embody + self',
                    'html_classes': ['locked'],
                    'overlays': [{'selector': '#theater', 'id': 'theater', 'text': 'Play film'}],
                    'headings': [{'selector': '#try-cta h2', 'tag': 'h2', 'text': 'Install the skill.'}],
                    'ctas': [{'selector': '#btn-skip', 'tag': 'button', 'text': 'Skip to live page'}],
                    'sections': [{'selector': '#try-cta', 'id': 'try-cta', 'heading': 'Install the skill.'}],
                    'forms': [],
                })
                self.assertEqual(scode, 201)

                # Subsequent visitor sees needs_snapshot=False
                v2 = json.loads(http_req(f'{base}/_llp/variant?vid=u2&count=1&device=desktop&locked=1')[2])
                self.assertFalse(v2['needs_snapshot'])

                # Telemetry: u1 unlocks, scrolls to 75%, views try-cta, rage-clicks, converts
                for ev in (
                    {'vid': 'u1', 'kind': 'unlock'},
                    {'vid': 'u1', 'kind': 'scroll', 'value': 75},
                    {'vid': 'u1', 'kind': 'section', 'key': 'try-cta'},
                    {'vid': 'u1', 'kind': 'rage_click', 'key': '#bigplay'},
                    {'vid': 'u2', 'kind': 'form_abandon'},
                ):
                    http_req(f'{base}/_llp/event', method='POST', body=ev)
                http_req(f'{base}/_llp/convert', method='POST', body={'vid': 'u1', 'variant': 'baseline'})
                http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})

                st = json.loads(http_req(f'{base}/_llp/status')[2])
                diag = st['scoreboard']['diagnostics']
                self.assertEqual(st['scoreboard']['snapshot']['html_classes'], ['locked'])
                self.assertEqual(diag['unlock_rate'], 0.5)
                self.assertEqual(diag['scroll50_rate'], 0.5)
                self.assertEqual(diag['rage_clicks'], 1)
                self.assertEqual(diag['form_abandons'], 1)
                self.assertEqual(diag['sections']['try-cta'], 0.5)
                self.assertEqual(diag['devices']['mobile']['conversions'], 1)
                self.assertEqual(diag['devices']['desktop']['conversions'], 0)
            finally:
                self.stop_app(srv)

    def test_cold_restart_mid_canary_preserves_exact_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv1, base1 = self.start_app(home, window_size=20, min_lift=0.05, floor_rate=0.05)
            try:
                drive_arm_rates(base1, 20, {'baseline': 0.20}, prefix='r0')
                http_req(f'{base1}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})
                drive_arm_rates(base1, 20, {'baseline': 0.20}, prefix='r1')
                http_req(f'{base1}/_llp/admin/variant', method='POST',
                         headers={'X-LLP-Token': 'test-secret'},
                         body={'id': 'v_mid', 'patches': [{'selector': 'h1', 'text': 'Mid-bet'}]})
                http_req(f'{base1}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})

                # 1st losing canary window (within 2 -> 1)
                drive_arm_rates(base1, 20, {'baseline': 0.20, 'v_mid': 0.0}, prefix='r2')
                http_req(f'{base1}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})
                before = json.loads(http_req(f'{base1}/_llp/status')[2])
                self.assertEqual(before['allocation']['mode'], 'canary')
                self.assertEqual(before['pending_bet']['within'], 1)
                self.assertEqual(before['trust_scores']['hold:baseline']['kept'], 2)
            finally:
                self.stop_app(srv1)

            _, srv2, base2 = self.start_app(home, window_size=20, min_lift=0.05, floor_rate=0.05)
            try:
                after = json.loads(http_req(f'{base2}/_llp/status')[2])
                self.assertEqual(after['allocation'], before['allocation'])
                self.assertEqual(after['pending_bet'], before['pending_bet'])
                self.assertEqual(after['trust_scores'], before['trust_scores'])
                self.assertEqual(after['scoreboard'], before['scoreboard'])

                # 2nd losing window immediately rolls back to hold:baseline
                drive_arm_rates(base2, 20, {'baseline': 0.20, 'v_mid': 0.0}, prefix='r3')
                http_req(f'{base2}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})
                settled = json.loads(http_req(f'{base2}/_llp/status')[2])
                self.assertEqual(settled['allocation']['mode'], 'hold')
                self.assertEqual(settled['active_variant'], 'baseline')
            finally:
                self.stop_app(srv2)

    def test_security_guards_and_proxy(self):
        class UpstreamHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = b'<html><body><h1>Complex Origin</h1><button id="go">Go</button></body></html>'
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        up_srv = ThreadingHTTPServer(('127.0.0.1', 0), UpstreamHandler)
        up_url = f'http://127.0.0.1:{up_srv.server_address[1]}'
        threading.Thread(target=up_srv.serve_forever, daemon=True).start()

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            _, srv, base = self.start_app(home, upstream=up_url, admin_token='top-secret')
            try:
                # Reject unsafe patch selector / CSS url() / javascript: href / bad token
                self.assertEqual(http_req(f'{base}/_llp/admin/variant', method='POST',
                                          body={'id': 'x', 'patches': [{'selector': 'h1', 'text': 'a'}]})[0], 403)
                for bad_patch in (
                    {'selector': 'h1;alert(1)', 'text': 'x'},
                    {'selector': 'h1', 'style': {'background': 'url(javascript:alert(1))'}},
                    {'selector': 'a', 'attr': {'href': 'javascript:alert(1)'}},
                    {'selector': 'html', 'remove_class': 'bad class!'},
                ):
                    code, _, _ = http_req(
                        f'{base}/_llp/admin/variant', method='POST',
                        headers={'X-LLP-Token': 'top-secret'},
                        body={'id': 'v_bad', 'patches': [bad_patch]},
                    )
                    self.assertEqual(code, 400, f'expected 400 for {bad_patch}')

                # Valid reverse proxy injects snippet.js
                code, hdrs, body = http_req(f'{base}/')
                self.assertEqual(code, 200)
                self.assertIn('/_llp/snippet.js', body)
                self.assertEqual(hdrs.get('X-LLP-Variant'), 'baseline')
                self.assertEqual(http_req(f'{base}/_llp/dashboard')[0], 200)
            finally:
                self.stop_app(srv)
                up_srv.shutdown()
                up_srv.server_close()

    def test_mind_wake_hook_receives_snapshot_and_authors_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'llp'
            mind_script = Path(tmp) / 'mock_mind.py'
            mind_script.write_text(
                'import json, sys\n'
                'prompt = sys.stdin.read()\n'
                'assert "class Self:" in prompt and "class Loop:" in prompt and "Proof-of-Lift" in prompt\n'
                'print(json.dumps({"id": "v_recovery", "hypothesis": "Sharpen CTA", '
                '"patches": [{"selector": "#btn-skip", "text": "Enter live body ->"}]}))\n'
            )
            _, srv, base = self.start_app(
                home, window_size=10, floor_rate=0.20,
                mind_cmd=f'{sys.executable} {mind_script}',
            )
            try:
                drive_arm_rates(base, 10, {'baseline': 0.40}, prefix='m1')
                http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})
                drive_arm_rates(base, 10, {'baseline': 0.0}, prefix='m2')
                http_req(f'{base}/_llp/admin/flush', method='POST', headers={'X-LLP-Token': 'test-secret'})

                deadline = time.time() + 5.0
                found = False
                while time.time() < deadline:
                    st = json.loads(http_req(f'{base}/_llp/status')[2])
                    if any(r['id'] == 'v_recovery' for r in st['scoreboard']['variants']):
                        found = True
                        break
                    time.sleep(0.05)
                self.assertTrue(found)
            finally:
                self.stop_app(srv)


if __name__ == '__main__':
    unittest.main()
