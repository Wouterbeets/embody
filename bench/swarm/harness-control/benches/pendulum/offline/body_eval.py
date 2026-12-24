"""Direct (no hh) check of a plan in the original PendulumWorld."""
import sys,numpy as np
from model import world,H
def ctl(p,n,o):
    th=np.array(o['abs_q']);w=np.cumsum(o['dq']);t=o['t'];T=len(p['U'])
    if t<T:X=p['X'][t];K=p['K'][t];U=p['U'][t]
    else:X=np.zeros(2*n+2);K=p['Kf'];U=0
    d=np.r_[th-X[1:n+1]];d=(d+np.pi)%(2*np.pi)-np.pi
    return float(np.clip(U-K@np.r_[o['x']-X[0],d,o['vx']-X[n+1],w-X[n+2:]],-1,1))
def evaluate(n,seeds=range(1,7),**k):
    p=dict(np.load(H/'offline'/f'plan{n}.npz'));r=[]
    for s in seeds:
        w=world.PendulumWorld(n,s,**k);o=w.obs()
        while not o['done']:o=w.step(ctl(p,n,o))
        r.append(w.summary())
    print(n,'solved',sum(x['solved'] for x in r),len(r),[(x['first_upright_s'],x['max_streak_s']) for x in r]);return r
if __name__=='__main__':evaluate(int(sys.argv[1]),range(1,7))
