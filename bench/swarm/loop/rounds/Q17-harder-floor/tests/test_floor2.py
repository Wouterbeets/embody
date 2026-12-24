"""Checks of the second version of the floor: python -m pytest tests (about a minute on four cores)."""
import importlib.util
import json
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROUND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROUND / "tools"))
from score import lab  # noqa: E402

loop, SPEC = lab()
KIT = Path(loop.__file__).parent / "kit"
_spec = importlib.util.spec_from_file_location("floor2", KIT / "g1floor2/world.py")
floor2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(floor2)
STILL = {"kp": [0.] * 43, "kd": [0.] * 43, "tau": [0.] * 43}


def play(world, body, family, seed):
    r = subprocess.run([sys.executable, str(KIT / world / "world.py"), str(body), family, str(seed)], capture_output=True, text=True, timeout=300)
    return json.loads(r.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="session")
def played(tmp_path_factory):
    d = tmp_path_factory.mktemp("bodies")
    subprocess.run([str(ROUND / "tools/dummies.sh"), str(d)], check=True)
    champion = KIT / "g1floor/champion"
    jobs = [("g1floor", champion, "push", 7)] + [("g1floor2", champion, f, 7) for f in SPEC["families"]] + [("g1floor2", champion, "hands", 7)]
    jobs += [("g1floor2", d / b, f, 7) for b in ("limp", "statue") for f in ("plain", "spot")]
    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(lambda j: (j[0], j[1].name, j[2], play(*j)), jobs))


def test_the_old_champion_runs_everywhere(played):
    for world, body, family, got in played:
        assert "body_error" not in got, got
        if body == "champion" and family in ("plain", "push", "payload"):
            assert got["score"] > .6, (family, got)


def test_same_seed_same_result(played):
    a, b = (got for w, body, f, got in played if w == "g1floor2" and body == "champion" and f == "hands")
    assert a == b


def test_version_1_still_gives_its_old_number(played):
    assert played[0][3]["score"] == 0.86541


def test_doing_nothing_does_not_pay(played):
    for _, body, family, got in played:
        if body == "limp":
            assert got["score"] < .05
        if body == "statue":
            assert got["score"] < .4


def test_command_times_are_drawn():
    first, length = [], []
    for seed in range(60):
        w = floor2.G1Floor2(seed, "plain")
        at = [t * floor2.DT for t, _, _ in w.plan]
        first.append(at[0])
        length += [b - a for a, b in zip(at, at[1:])]
    assert 6 <= min(first) < 6.4 and 7.6 < max(first) <= 8
    assert 2 <= min(length) + .003 and min(length) < 2.2 and 3.8 < max(length) <= 4


def test_senses_are_late_and_noisy():
    w = floor2.G1Floor2(3, "plain")
    true, seen = [], []
    for _ in range(1500):
        true.append((w.d.qpos[:3].copy(), w.d.qvel[3:6].copy(), w.t))
        seen.append(w.observe())
        w.step(STILL)
    late = w.late
    assert 2 <= late <= 10
    k = 1200
    assert max(abs(a - b) for a, b in zip(seen[k]["body"]["pelvis_pos"], true[k - late][0])) < 1e-4
    err = [seen[k]["body"]["pelvis_angvel"][0] - true[k - late][1][0] for k in range(late, 1500)]
    rms = math.sqrt(sum(e * e for e in err) / len(err))
    assert .3 * .2 / 3 ** .5 * .7 < rms < .2 / 3 ** .5 * 1.3
    assert seen[k]["tick"] == true[k][2]                    # the clock and the command are fresh


def test_the_body_is_not_told_the_family():
    w = floor2.G1Floor2(3, "payload")
    assert "payload" not in json.dumps([w.spec(), w.observe()])


def test_the_rule_covers_version_1s_file():
    assert SPEC["world"] == ["g1floor/world.py"]
    assert set(SPEC["guards"]) == set(SPEC["worst"])
