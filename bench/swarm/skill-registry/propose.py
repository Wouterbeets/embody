"""The body's reflex table: the bets of every skill that is installed, and nothing else. Installing a skill adds a folder next door."""
import importlib.util
from pathlib import Path

SKILLS = {}
for f in sorted((Path(__file__).resolve().parent / "skills").glob("*/bets.py")):
    spec = importlib.util.spec_from_file_location("bets_" + f.parent.name.replace("-", "_"), f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    SKILLS[f.parent.name] = mod.bets


def propose(state):
    return {k: b for bets in SKILLS.values() for k, b in bets(state).items()}
