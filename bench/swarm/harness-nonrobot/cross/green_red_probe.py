"""Probe, NOT the Pantheon bench: its "green bets, stalled progress" alarm asked of the kernel alone.
A walker hits a wall at x=20. The motor bets only that the clock advances. Does anything wake?"""
import importlib.util,sys
def load(p):
    s=importlib.util.spec_from_file_location("e",p+"/hh/embody.py"); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
def run(hh,watch):
    loop,x,wakes=load(hh).Loop(),0,[]
    for t in range(600):
        lines=[{"subject":"motor","t":t,"x":x}]+([{"subject":"progress","t":t,"x":x}] if watch else [])
        for s in lines:
            f=(lambda s:{"walk":{"act":"fwd","expect":{"t":s["t"]+1}}}) if s["subject"]=="motor" else (lambda s:{"advancing":{"act":"watch","expect":{"x":s["x"]+5},"within":30}})
            if loop.tick(s,f)["wake"]: wakes.append(t)
        x=min(20,x+1)
    return dict(wakes=len(wakes),first=wakes[:1],kept_motor=round(loop.score["walk"][0]/sum(loop.score["walk"]),3))
for n,p in (("base","base"),("pick","hhv/pick"),("flight","hhv/flight")):
    for w in (False,True): print(n,"with progress bet" if w else "clock bet only",run("/home/user/lab/"+p,w))
