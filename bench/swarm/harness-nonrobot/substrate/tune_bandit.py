"""dev-seed tuning only (train 17,29 + 1000-1199), in process"""
import sys, tempfile, shutil, statistics, importlib.util, re
from pathlib import Path
O=Path(__file__).resolve().parent.resolve(); sys.path.insert(0,str(O/'bench')); import tasks
S=[17,29]+list(range(1000,1200))
def ev(hh,reflex,edit=None,decay=None,n=len(S)):
    with tempfile.TemporaryDirectory() as t:
        t=Path(t); 
        for f in('self.py','embody.py'): shutil.copy(Path(hh)/'hh'/f,t/f)
        shutil.copy('../variants/fold/hh/self.py',t/'self.py') # speed only
        src=(O/'reflexes'/reflex/'regime_bandit.py').read_text()
        if edit: src=re.sub(r'HAZARD = .*',f'HAZARD = {edit}',src)
        (t/'propose.py').write_text(src)
        if decay is not None: (t/'embody.py').write_text(re.sub(r'DECAY = [0-9.]+',f'DECAY = {decay}',(t/'embody.py').read_text()))
        x=[tasks.run_task('regime_bandit',s,t)['score'] for s in S[:n]]
        return round(statistics.mean(x),4),round(statistics.mean(x[:2]),4)
