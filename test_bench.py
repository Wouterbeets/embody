import json
import socket
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bench.__main__ import run
from embody import Loop


class Worlds(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_worlds_against_real_bodies(self):
        for name, expected in {
            'marker': 'link -> write; file exists: True',
            'balance': 'hold: 24/100 ticks upright; streak: 100/100 ticks upright',
            'checkout': 'shared: 1/3 paid; separate: 3/3 paid',
            'broken': 'loop exited before dispatch; stopped after external repair: True',
            'flip': '10 wins before reversal; 16 wrong moves before recovery',
            'adapt': '10 wins before reversal; 2 wrong moves before recovery',
            'handoff': '2/2 delivered in 3 sends across a cold restart; cancelled parcel skipped: True',
        }.items():
            with self.subTest(name=name):
                body, summary = run(self.root, name, wins=10)
                self.assertEqual(summary, expected)
                experience = body.command('view', 'experience')
                self.assertIn(summary, experience)
                loop = Loop()
                with (body.home / 'events.jsonl').open() as events:
                    loop.replay(events)
                self.assertFalse(loop.pending)
                for key, (good, bad) in loop.score.items():
                    self.assertIn(f'{key:16} {good-1:5} kept  {bad-1:5} missed', experience)

    def test_socket_visitor_sees_the_open_bet_and_can_leave_policy_alone(self):
        path = str(self.root / 'visit.sock')
        with socket.socket(socket.AF_UNIX) as listener, ThreadPoolExecutor(1) as pool:
            listener.bind(path)
            listener.listen(1)
            listener.settimeout(5)
            job = pool.submit(run, self.root, 'handoff', door=path)
            client, _ = listener.accept()
            with client, client.makefile('rb') as stream:
                note = json.loads(stream.readline())
                self.assertEqual(note['home'], str(self.root / 'handoff'))
                self.assertEqual(note['wake']['name'], 'embody.wake')
                self.assertEqual(note['wake']['payload']['bet']['id'], 'queue')
                client.sendall(b'resume\n')
            body, summary = job.result(timeout=5)
        self.assertIn('2/2 delivered in 3 sends', summary)
        self.assertIn('cancelled parcel skipped: False', summary)
        self.assertNotIn('second-visitor', body.command('view', 'experience'))
