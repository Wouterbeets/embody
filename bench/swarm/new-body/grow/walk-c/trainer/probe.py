"""Deterministic policy in the batch: tracking, foot lift and falls by shove size. python probe.py ckpt [entropy-free]"""
import sys, numpy as np, torch
from env import *; from train import Actor
torch.set_num_threads(1); a=Actor(); a.load_state_dict((lambda c: c.get('slow', c['actor']))(torch.load(sys.argv[1],weights_only=True)))
e=Env(192,threads=1,seed=5,variants=8); e.level[:]=0; lift=[];ev=[];ew=[];rr=[]
G=np.array([(.5,0,0),(1,0,0),(-.4,0,0),(0,.3,0),(0,-.3,0),(0,0,.8),(0,0,-.8),(.4,0,.5),(0,0,0)]); g=G[np.arange(192)%9]; f=0; V=[]
for k in range(300):
    e.goal[:]=g; e.t[:]=0; e.t_cmd[:]=99; e.t_push[:]=99
    with torch.no_grad(): m=torch.tanh(a(torch.from_numpy(e.o))[0]).numpy()
    l=e.last.copy(); _,_,_,fell,_=e.step(m); f+=fell.sum()
    if k>150: rr.append(((m-l)**2).sum(1)); V.append(np.c_[e.vb[:,:2],e.b.qvel[:,5]]); lift.append(np.c_[e.rel[0][:,2],e.rel[1][:,2]])
V=np.mean(V,0); L=np.max(lift,0); R=np.mean(rr,0)
for c in range(9):
    i=np.arange(192)%9==c; print(G[c],'got',V[i].mean(0).round(2),'spread',V[i].std(0).round(2),'lift cm',(100*L[i].mean(0)).round(1),'rate',R[i].mean().round(2))
print('falls',f)
