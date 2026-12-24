"""python -m unittest discover -s tests    (after setup.sh, with ~/fb/bin/python)"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import install
from pin import PIN, REPO
from picker import cards, misfit, shortlist

CARDS = cards()
GOOD = [n for n, c in CARDS.items() if not misfit(c)]


class Registry(unittest.TestCase):
    def setUp(self):
        self.body = install.new_body(tempfile.mkdtemp())

    def test_cards_match_the_files(self):
        for c in CARDS.values():
            for f in c["files"]:
                data = ((REPO if f["commit"] == "science" else PIN) / f["path"]).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), f["sha256"], f["path"])

    def test_only_installable_skills_fit(self):
        self.assertEqual(sorted(GOOD), ["get-up", "penalty-kick", "sprint"])
        self.assertTrue(all(CARDS[n]["files"] for n in GOOD))

    def test_shortlist(self):
        index = {"a": {"needs": {"robot": "h1"}}, "b": {"needs": {"robot": "g1"}}, "c": {"needs": {"robot": "g1"}}}
        self.assertEqual(shortlist([("a", .50), ("b", .48), ("c", .30)], index, (.3, .05))[0], ["b"])
        self.assertEqual(shortlist([("a", .50), ("b", .40), ("c", .30)], index, (.3, .05))[0], [])
        self.assertEqual(shortlist([("b", .20)], index, (.3, .05))[0], [])

    def test_add_and_remove(self):
        self.assertTrue(install.add(self.body, "sprint", CARDS["sprint"])["ok"])
        self.assertTrue((self.body / "skills/sprint/sprint.npz").exists())
        install.remove(self.body, "sprint")
        self.assertEqual(list((self.body / "skills").iterdir()), [])

    def test_a_refused_skill_leaves_the_body_alone(self):
        before = sorted(p.name for p in self.body.rglob("*"))
        bad = Path(tempfile.mkdtemp()) / "sprint.npz"
        bad.write_bytes(b"no")
        out = install.add(self.body, "sprint", CARDS["sprint"], swap={"sprint.npz": bad})
        self.assertEqual((out["ok"], out["stage"]), (False, "checksum"))
        self.assertEqual(sorted(p.name for p in self.body.rglob("*")), before)

    def test_a_skill_brings_its_own_code(self):
        """Nothing a skill needs may leak in from the event folders, and two skills must not see each other's files."""
        import lean  # noqa: F401
        for name in ("flight", "kick", "getup", "body"):
            self.assertNotIn(name, sys.modules)
        with self.assertRaises(ImportError):
            __import__("kick")

    def test_requests_split(self):
        rows = json.loads((HERE / "requests.json").read_text())
        self.assertEqual({s: sum(r["split"] == s for r in rows) for s in ("dev", "test")}, {"dev": 64, "test": 64})
        self.assertTrue(all(r["right"] in GOOD + ["none"] for r in rows))
        self.assertTrue(all(r["near"] in CARDS for r in rows if r["near"]))

    def test_an_answer_of_the_mind_must_be_usable(self):
        """The gate runs this on every answer: an unusable skill, or a check that says nothing, sends it back to the mind."""
        import importlib.util
        home = Path(tempfile.mkdtemp())
        (home / "propose.py").write_text((HERE / "desk/propose.py").read_text())
        (home / "cards.json").write_text(json.dumps({n: {"usable": not misfit(c), "why_not": misfit(c)} for n, c in CARDS.items()}))
        spec = importlib.util.spec_from_file_location("desk_propose", home / "propose.py")
        desk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(desk)
        state = {"senses": {"up": True, "goal": False, "line": False, "ball_moved": 0.0, "moved": 0.0}}
        kick = {"do": "fetch", "skill": "penalty-kick", "check": {"goal": True}}
        self.assertEqual(desk.bet(kick, state)["expect"], {"goal": True})
        for bad in (dict(kick, skill="basketball"), dict(kick, skill="fly"), dict(kick, check={}), dict(kick, check={"up": True}), dict(kick, check={"happy": True}),
                    dict(kick, check={"ball_moved": {"about": 3}}), {"do": "ask"}, {"do": "dance"}):
            with self.assertRaises(ValueError):
                desk.bet(bad, state)

    def test_every_new_request_goes_to_two_minds(self):
        from collections import Counter
        from desk import share
        rows = json.loads((HERE / "requests3.json").read_text())
        n = Counter(r["id"] for m in range(1, 13) for r in share(rows, m))
        self.assertEqual((len(n), set(n.values())), (60, {2}))


if __name__ == "__main__":
    unittest.main()
