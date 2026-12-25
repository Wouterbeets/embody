"""champion body + grasp.py + grasp_real.py -> DIR.   python make_real_body.py CHAMPION DIR [push]

With `push` it never grasps: the champion's own push, but with the two rules of grasp_real.py about where to aim (`peek`)."""
import shutil
import subprocess
import sys
from pathlib import Path

here, dst = Path(__file__).resolve().parent, Path(sys.argv[2])
subprocess.run([sys.executable, str(here / "make_fair_body.py"), sys.argv[1], str(dst)], check=True)
(dst / "fair_grasp.py").unlink()
module, tasks = (here / "grasp_real.py").read_text(), (dst / "tasks.py").read_text()


def swap(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


if sys.argv[3:] == ["push"]:
    module = swap(module, 'FORCE = os.environ.get("GRASP_KIND", "")', 'FORCE = "push"')
(dst / "grasp_real.py").write_text(module)
tasks = swap(tasks, "import fair_grasp\n", "import grasp_real\n")
tasks = swap(tasks, "        fair_grasp.install(self)\n", "        grasp_real.install(self)\n")
tasks = swap(tasks, '(grasp if "grasp" in s', '(grasp_real if "grasp" in s')
(dst / "tasks.py").write_text(tasks)
