import sys; sys.path[:0]=["/root/w/fx"]
import mujoco,numpy as np
from frozen import Frozen
f=Frozen("/root/w/snap/OpenMicrowave-10-777"); m,d=f.m,f.d
spot,into=f.target(); rot=f.meta["rot"]
import math
i=np.round((-math.sin(rot),math.cos(rot),0)); F=np.stack(((i[1],-i[0],0),i,(0,0,1)),1)
print(spot, i, spot@F)
for g in range(m.ngeom):
    n=m.geom(g).name
    if "microwave" in n and m.geom_contype[g]|m.geom_conaffinity[g]:
        p=F.T@(d.geom_xpos[g]-spot); s=np.abs(F.T@d.geom_xmat[g].reshape(3,3))@m.geom_size[g] if m.geom_type[g]==6 else m.geom_size[g]
        print(n[:46].ljust(46), m.body(m.geom_bodyid[g]).name[-20:], np.round(p-s,3), np.round(p+s,3))
