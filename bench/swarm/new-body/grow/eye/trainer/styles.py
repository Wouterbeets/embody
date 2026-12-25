"""New kitchen styles, mixed from the parts of training styles, with the microwave, sink and coffee machine stretched.

RoboCasa has one microwave, sink and coffee machine a style, so 29 styles teach only as many. Parts of a test, check, exam or held-out
style are left out, unless a training style has them too (every model belongs to some style, so there are no spare ones). Of those styles
only the names of the parts are read, to know what to avoid.
"""
import re
from pathlib import Path

import numpy as np
import robocasa
import yaml
from robocasa.models.scenes import kitchen_arena

import scene as S

ROOT = Path(robocasa.__file__).parent / "models/assets"
DEV = S.DEV
BIG = dict(microwave="microwaves", coffee_machine="coffee_machines", sink="sinks")


def parts():
    read = {int(re.findall(r"\d+", f.stem)[0]): yaml.safe_load(open(f)) for f in ROOT.glob("scenes/kitchen_styles/*/style*.yaml")}
    train = {k: v for k, v in read.items() if k in S.TRAIN and k not in DEV}
    shut = [v for k, v in read.items() if k not in train]
    names = lambda x: {x} if isinstance(x, str) else set().union(*map(names, x.values() if isinstance(x, dict) else x)) if x else set()
    used, taboo = set().union(*map(names, train.values())), set().union(*map(names, shut))
    pool = {}
    for key, folder in BIG.items():
        known = yaml.safe_load(open(ROOT / f"fixtures/fixture_registry/{key}.yaml"))
        pool[key] = sorted(n for n in known if (ROOT / "fixtures" / folder / n).is_dir() and (n in used or n not in taboo))
    pool["handle"] = sorted(p.name for p in (ROOT / "fixtures/handles").glob("CabinetHandle*") if p.name in used or p.name not in taboo)
    return train, pool, taboo - used


TRAIN, POOL, SHUT = parts()


def mix(rng):
    """-> a style as RoboCasa reads it from its file."""
    ids = sorted(TRAIN)
    pick = lambda: TRAIN[int(rng.choice(ids))]
    out = dict(pick())
    for key in out:
        if rng.random() < 0.6:
            out[key] = pick().get(key, out[key])
    for key in BIG:
        out[key] = str(rng.choice(POOL[key]))
    cab = {}
    for name in out["cabinet"]:
        default = out["cabinet"].get("default")
        look = lambda: [c for c in [pick()["cabinet"].get("default")] if isinstance(c, list) and len(c) == 3]
        a, b = look() or [default], look() or [default]
        cab[name] = [a[0][0], b[0][1], str(rng.choice(POOL["handle"]))] if isinstance(out["cabinet"][name], list) and isinstance(a[0], list) and isinstance(b[0], list) else out["cabinet"][name]
    out["cabinet"] = cab
    return out


def use(style):
    """The next kitchens of this process are built in this style, whatever number they are given."""
    path = Path(f"/tmp/style_{id(style)}.yaml")
    path.write_text(yaml.safe_dump(style))
    kitchen_arena.get_style_path = lambda style_id: str(path)


def stretch(rng, most=0.18):
    """Fixtures made after this are up to `most` wider, deeper and taller or less so, each way by itself."""
    from robocasa.models.fixtures.fixture import Fixture
    plain, by = Fixture.set_scale_from_size, {k: np.exp(rng.uniform(-most, most, 3)) for k in ("Microwave", "Sink", "CoffeeMachine")}
    by["Sink"][:2] = np.exp(rng.uniform(-1.3 * most, 0.0, 2))              # a sink that grows no longer fits its cabinet

    def set_scale_from_size(self, size, max_size=None):
        k = by.get(type(self).__name__)
        if k is not None:
            def scaled(scale, obj=None):
                scale *= k                                                 # in place: the caller scales the fixture's regions with it afterwards
                type(self).set_scale(self, scale)
            self.set_scale = scaled
        plain(self, size, max_size)
        self.__dict__.pop("set_scale", None)

    Fixture.set_scale_from_size = set_scale_from_size
    return by


if __name__ == "__main__":
    print({k: len(v) for k, v in POOL.items()}, "left out", len(SHUT))
    print({k: sum(n not in {str(s.get(k)) for s in TRAIN.values()} for n in v) for k, v in POOL.items() if k in BIG}, "used by no style")
    print(yaml.safe_dump(mix(np.random.default_rng(0)))[:700])
