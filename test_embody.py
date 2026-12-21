import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from embody import Loop


class Bets(unittest.TestCase):
    def test_only_the_winner_learns_and_only_from_later_evidence(self):
        loop = Loop()
        proposals = {
            'trivial': dict(act='idle', expect={'x': 0}),
            'fast': dict(act='run', expect={'x': 2}, within=2),
            'safe': dict(act='walk', expect={'x': 1}, want=.8),
        }
        step = lambda x: loop.tick({'x': x}, lambda _: proposals)
        self.assertEqual(step(0)['bet']['id'], 'fast')
        self.assertIsNone(step(0)['bet'])
        miss = step(0)
        self.assertEqual(miss['wake'], 'miss')
        self.assertEqual(miss['bet']['id'], 'safe')
        self.assertEqual(loop.score['safe'], [1, 1])
        self.assertTrue(step(1)['result']['kept'])
        self.assertEqual(loop.score['safe'], [2, 1])

    def test_no_applicable_bet_is_not_an_action(self):
        loop = Loop()
        self.assertEqual(loop.tick({}, lambda _: {})['wake'], 'empty')
        self.assertIsNone(loop.tick({}, lambda _: None)['wake'])
        with self.assertRaises(ValueError):
            loop.tick({}, lambda _: {'bad': dict(act='go', expect={})})

    def test_a_bet_can_end_early_or_be_withdrawn_unscored(self):
        loop = Loop()
        proposals = {'walk': dict(act='walk', expect={'there': True}, within=100,
                                  until={'fell': True}, void={'called_off': True})}
        step = lambda **state: loop.tick(state, lambda _: proposals)
        self.assertEqual(step()['bet']['id'], 'walk')
        early = step(fell=True)
        self.assertFalse(early['result']['kept'])
        self.assertEqual(early['wake'], 'miss')
        self.assertEqual(loop.score['walk'], [1, 2])
        dropped = step(called_off=True)
        self.assertIsNone(dropped['result'])
        self.assertEqual(dropped['bet']['id'], 'walk')
        self.assertEqual(loop.score['walk'], [1, 2])
        self.assertTrue(step(fell=True, there=True)['result']['kept'])

    def test_real_self_restarts_mid_bet_without_reacting_or_forgetting(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, SELF_HOME=home)
            subprocess.run(['self', 'make', 'view', 'propose', 'routes'],
                           env=env, check=True, text=True, input='''#!/bin/sh
 echo '{"fast":{"act":"run","expect":{"done":true},"within":2},
        "safe":{"act":"walk","expect":{"done":true},"want":0.8}}'
''')

            def run(*states):
                data = ''.join(json.dumps(s) + '\n' for s in states)
                out = subprocess.check_output([Path(__file__).with_name('embody.py')],
                                              env=env, input=data, text=True)
                return [json.loads(line) for line in out.splitlines()]

            a, b = {'subject': 'a'}, {'subject': 'b'}
            self.assertEqual(run(a, b, a), ['run', 'run', None])
            self.assertEqual(run(a), ['walk'])
            self.assertEqual(run({'subject': 'c'}, dict(b, done=True)), ['walk', None])
            self.assertEqual(run({'subject': 'd'}), ['run'])
            with (Path(home) / 'events.jsonl').open() as log:
                steps = [e['payload'] for e in map(json.loads, log)
                         if e['name'].startswith('embody.')]
            self.assertEqual(steps[3]['wake'], 'miss')
            self.assertTrue(steps[5]['result']['kept'])
