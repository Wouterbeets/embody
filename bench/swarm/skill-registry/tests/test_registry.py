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


if __name__ == "__main__":
    unittest.main()
