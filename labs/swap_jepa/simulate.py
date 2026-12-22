import sys
from pathlib import Path

lab, base = Path(sys.argv.pop(1)), int(sys.argv.pop(1))
sys.path.insert(0, str(lab / 'src'))
import trials

trials.BASE['dev'] = base
trials.main()
