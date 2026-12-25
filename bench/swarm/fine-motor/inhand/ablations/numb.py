"""The touch body with every touch reading set to zero: how much does the reflex lean on touch once it has it?"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import body  # noqa: E402


class Body(body.Body):
    def reflex(self, net, raw):
        o = raw['observation'].copy()
        o[61:] = 0
        return super().reflex(net, dict(raw, observation=o))
