"""champion body + grasp.py + fair_grasp.py -> DIR, a body that grasps without touch wherever it runs.   python make_fair_body.py CHAMPION DIR"""
import shutil
import subprocess
import sys
from pathlib import Path

here, dst = Path(__file__).resolve().parent, Path(sys.argv[2])
subprocess.run([sys.executable, str(here / "make_body.py"), sys.argv[1], str(dst)], check=True)
shutil.copy(here / "fair_grasp.py", dst)
p = dst / "tasks.py"
text = p.read_text()
for old, new in (("import grasp\n", "import fair_grasp\nimport grasp\n"), ("        grasp.install(self)\n", "        fair_grasp.install(self)\n")):
    assert text.count(old) == 1, old
    text = text.replace(old, new)
p.write_text(text)
