"""The frame around the skills, without a robot: contracts, and what is tried after a miss."""
from contract import Watch
from works import SKILL

NO = {"x": False, "y": False, "z": False}


def test_expect_must_hold():
    w = Watch({"a": {"expect": {"x": True}, "within": 9, "hold": 2}})
    assert [bool(w.tick("a", {**NO, "x": i != 1})) for i in range(4)] == [False, False, False, True]


def test_until_and_time_and_leaving_early():
    w = Watch({"a": {"expect": {"x": True}, "until": {"z": True}, "within": 3}, "b": {"expect": {"y": True}}})
    w.tick("a", NO)
    assert w.tick("a", {**NO, "z": True})["why"] == "until came first"
    w = Watch({"a": {"expect": {"x": True}, "within": 3}})
    assert [r and r["why"] for r in (w.tick("a", NO) for _ in range(3))] == [None, None, "time"]
    w = Watch({"a": {"expect": {"x": True}}})
    w.tick("a", NO)
    assert w.tick("b", NO)["why"] == "left early"


def test_void_counts_for_nothing():
    w = Watch({"a": {"expect": {"x": True}, "void": {"down": True}, "within": 9}})
    assert w.tick("a", {**NO, "down": True}) is None and w.tick("b", NO) is None


def test_retries_differ():
    k = SKILL["OpenDrawer"]
    past = []
    for why in ("out of reach", "pulled, not open", "pulled, not open", "tipping"):
        now = k.choose(past)
        assert not past or now != {key: past[-1][key] for key in ("how", "side", "back")}
        past.append({"why": why, **now})
    assert past[1]["side"] != past[0]["side"]
