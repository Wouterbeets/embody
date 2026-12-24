"""champion body + grasp.py + the two-line hook -> DIR.   python make_body.py CHAMPION DIR"""
import shutil, sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy(Path(__file__).with_name("grasp.py"), dst)


def hook(name, old, new):
    p = dst / name
    text = p.read_text()
    assert text.count(old) == 1, (name, old)
    p.write_text(text.replace(old, new))


hook("tasks.py", '        self.reset("episode")\n\n    # ------------------------------------------------------------ lifecycle',
     '        grasp.install(self)\n        self.reset("episode")\n\n    # ------------------------------------------------------------ lifecycle')
hook("tasks.py", "import pickplace\n", "import grasp\nimport pickplace\n")
hook("tasks.py", 's = pickplace.fit(next(p for p in self.pool[name] if p["id"] == s["id"]), self.scene)',
     's = (grasp if "grasp" in s else pickplace).fit(next(p for p in self.pool[name] if p["id"] == s["id"]), self.scene)')
