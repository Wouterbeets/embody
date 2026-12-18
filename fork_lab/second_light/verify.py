"""Verify the results snapshot with only the standard library. No inference or execution of model code."""

import json
import math
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    data = json.loads((HERE / "opus-evidence.json").read_text())
    pairs = json.loads((HERE / "bit-pairs.json").read_text())
    page = (HERE / "second-light.html").read_text()
    embedded = page.split('<script type="application/json" id="data">', 1)[1].split("</script>", 1)[0]
    assert json.loads(embedded) == data
    draws = data["draws"]
    assert len(draws) == len({r["solution"] for r in draws}) == 24
    assert math.isclose(sum(r["cost"] for r in draws), data["cost"])
    assert len(data["matched"]) == len({r["block"] for r in draws}) == 6
    for trial in data["matched"]:
        scores = {
            r["arm"]: r["conditions"]["i_relabeled_same_rule"]["intact_brier"]
            for r in draws
            if r["block"] == trial["block"]
        }
        assert scores == trial["brier"]
        assert math.isclose(
            trial["cue_gain"], (scores["P0"] + scores["S0"] - scores["P1"] - scores["S1"]) / 2
        )
        assert math.isclose(
            trial["source_gain"], (scores["P0"] + scores["P1"] - scores["S0"] - scores["S1"]) / 2
        )
    for key, count in data["passes"].items():
        rows = [r["conditions"][key] for r in draws]
        assert all(
            r["passed"] == (r["gain_vs_history_blind"] > 0.1 and r["cle_shuffled"] > 0.15) for r in rows
        )
        assert sum(r["passed"] for r in rows) == count
    assert set(pairs) == set(data["surgery"])
    for mode in ("original", "highest", "lowest"):
        total = 0
        for name, variants in pairs.items():
            rows = variants[mode]
            summary = data["surgery"][name][mode]
            assert len(rows) == 32 and all(r["errors"] == 0 and r["trials"] == 2 for r in rows)
            assert sum(r["both"] for r in rows) == summary["both"]
            assert sum(r["trials"] for r in rows) == summary["of"]
            assert math.isclose(statistics.mean(r["loss"] for r in rows), summary["brier"])
            total += summary["both"]
        print(mode, total, "/ 192")
    print("24 programs, 6 blocks, 4 conditions and the offline edition agree.")


if __name__ == "__main__":
    main()
