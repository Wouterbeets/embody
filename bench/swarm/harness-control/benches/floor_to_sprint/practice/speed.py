"""Where a tick goes in v0: reflex round trip, codec, event append; one real spine state."""
import json,sys,time,tempfile
sys.path.insert(0,"/home/user/hypothesis-harness")
from pathlib import Path
from hh.reflex import Reflex; from hh.store import open_self; from hh.embody import Loop
st=[json.loads(l)["payload"]["state"] for i,l in zip(range(1500),open(sys.argv[1])) if '"embody.' in l[:80]]
st=[s for s in st if s.get("subject")=="spine"][-1000:]
def T(name,f,xs):
    t=time.perf_counter()
    for x in xs: f(x)
    print(f"{name:28s}{1e6*(time.perf_counter()-t)/len(xs):8.0f} us")
T("json dumps+loads state",lambda s:json.loads(json.dumps(s)),st)
from types import SimpleNamespace
import threading
def tim(_):
    t=threading.Timer(10,lambda:0); t.daemon=True; t.start(); t.cancel()
T("threading.Timer per call",tim,st)
d=Path(tempfile.mkdtemp()); me,h=open_self(d); L=Loop()
T("me.hear (log append)",lambda s:me.hear({"name":"embody.step","payload":{"state":s,"result":None,"bet":None,"wake":None}},via="embody"),st)
b=Path(tempfile.mkdtemp()); (b/"propose.py").write_text("def propose(s): return {'c':{'act':{'u':[0.0]*18},'expect':{'t':s['t']+1}}}\n")
with Reflex(b,use_bwrap=True,timeout_s=10) as r:
    r.propose(st[0]); T("reflex.propose (empty body)",r.propose,st)
