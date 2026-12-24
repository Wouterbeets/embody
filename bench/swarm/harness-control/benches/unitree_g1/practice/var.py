import opt,json,sys,numpy as np
b={**opt.ctl.default(),**json.load(open(sys.argv[1]))["p"]}
W=[]; o0=opt.ctl.Ctl.__call__
def c(s,o):
    if s.phase=="stand" and o["task"]["upright"]: W.append(o["body"]["imu"]["pelvis_w"][1])
    return o0(s,o)
opt.ctl.Ctl.__call__=c
for v in ({},dict(dtr=.03),dict(dtr=.045),dict(ktr=120,dtr=.06),dict(ktr=120,dtr=.04),dict(chest=1),dict(chest=1,dtr=.04),dict(chest=1,ktr=300,dtr=.06),dict(chest=1,ktr=120)):
    r=[]; W.clear()
    for d in (0,9,20): r.append(opt.ep({**b,**v},T=9,delay=d))
    print(v,[(round(float(x[0]),2),x[1],x[2]) for x in r],"wy rms",round(float(np.std(W)),1) if W else None,flush=True)
