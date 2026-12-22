"""Tests for the recovery adapter with the unmodified reference kernels on PYTHONPATH."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import recovery
from campaign import starts, verify
from workshop import Workshop, load

from embody import Loop


class Campaign(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ready = [('a', 'evolve', 'left'), ('b', 'evolve', 'trap')]

    def test_visitor_focus_changes_work_and_survives_a_cold_wake(self):
        (self.root / 'inbox').mkdir()
        (self.root / 'inbox/visit.json').write_text(json.dumps({'text': 'find the jam', 'focus': 'trap'}))
        a = Workshop(self.root, {}, {'record': []})
        choice = a.choose(self.ready)
        self.assertEqual(choice['job'], 'b')
        a.verify()
        b = Workshop(self.root, {}, {})
        self.assertEqual(b.choose(self.ready), choice)
        b.settle(choice, False, {'score': 0})
        c = Workshop(self.root, {}, {})
        self.assertEqual(c.loop.score['evolve/trap'], [1, 2])
        self.assertEqual(c.loop.score['evolve/left'], [1, 1])
        self.assertIn('visitor/visit', c.me.intents)
        self.assertIn('inspect/trap', c.me.intents)
        self.assertEqual(len(c.me.view('practice')['wakes']), 1)
        self.assertEqual(c.me.view('practice')['completed'], 1)
        self.assertEqual(c.choose(self.ready[:1])['job'], 'a')
        with self.assertRaisesRegex(RuntimeError, 'stale'):
            a.me.want('stale', 'not allowed')

    def test_truncated_or_missing_history_is_not_a_success(self):
        Workshop(self.root, {}, {})
        path = self.root / 'home/events.jsonl'
        path.write_text(''.join(path.read_text().splitlines(keepends=True)[1:]))
        with self.assertRaisesRegex(ValueError, 'non-contiguous'):
            load(self.root)

    def test_rise_can_miss_and_retry_while_mission_is_pending(self):
        loop = Loop()
        body = SimpleNamespace(events=[{'event': 'start', 'tick': 0}], tick=0)
        recovery.record(body, loop, 'mission', {'home': False},
                        {'circuit': {'act': 'return', 'expect': {'home': True}}})
        opts = recovery.proposals(None, [], set(), 2)
        pick = recovery.record(body, loop, 'rise', {'supported': False}, opts)
        self.assertEqual(pick['act'], 0)
        body.tick = 40
        recovery.record(body, loop, 'rise', {'supported': False})
        self.assertIn('mission', loop.pending)
        pick = recovery.record(body, loop, 'rise', {'supported': False}, opts)
        self.assertEqual(pick['act'], 1)
        recovery.record(body, loop, 'rise', {'supported': True})
        recovery.record(body, loop, 'mission', {'home': False})
        body.events.append({'event': 'end', 'tick': 40})
        row = {'events': body.events, 'trace': 'digest', 'success': False, 'arrivals': 2, 'invalid': False}
        verify(row)
        with self.assertRaisesRegex(ValueError, 'missing body'):
            verify({**row, 'events': body.events[:-1] + [{'event': 'end', 'tick': 150}]})
        with self.assertRaisesRegex(ValueError, 'contradictory'):
            verify({**row, 'success': True, 'arrivals': 3})

    def test_no_live_reset(self):
        b = object.__new__(recovery.Body)
        b.running = True
        with self.assertRaises(recovery.Broken):
            b.reset()
        with self.assertRaises(recovery.Broken):
            recovery.branch(b, {})

    def test_unseen_incidents_stay_separate(self):
        cases = {i: {'split': split, 'fall': i//2} for i, split in
                 enumerate(['train', 'train', 'gate', 'gate', 'audit', 'audit'])}
        with patch.object(recovery, 'cases', cases, create=True):
            groups = [starts('trap', s, 30, 100) for s in ('train', 'gate', 'audit')]
            self.assertEqual([{cases[k]['fall'] for _, k in g} for g in groups], [{0}, {1}, {2}])

    @unittest.skipUnless(os.getenv('RECOVERY_ROOT'), 'set RECOVERY_ROOT to run the MuJoCo continuity test')
    def test_branch_state_round_trip(self):
        root = Path(os.environ['RECOVERY_ROOT'])
        recovery.setup(root)
        body = recovery.body
        body.reset()
        body.begin([0.] * 43, True)
        body.limit, body.force = 100, 0
        for _ in range(5):
            body.step(np.zeros(43), np.zeros(43), np.zeros(43))
        snap = json.loads(json.dumps(recovery.capture(body)))
        other = recovery.Body(root / 'rig')
        recovery.branch(other, snap)
        self.assertEqual(recovery.identity(other.data), recovery.identity(body.data))
        self.assertEqual(body.tick, 5)
        self.assertTrue(body.running)


if __name__ == '__main__':
    unittest.main()
