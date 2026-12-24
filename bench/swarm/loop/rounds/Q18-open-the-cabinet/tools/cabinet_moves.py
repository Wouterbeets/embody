"""Writes the lower-edge cabinet motions into a body's skills.json. Usage: build6.py BODY_DIR CHAMPION_SKILLS"""
import json,sys
from copy import deepcopy
body,champ=sys.argv[1:3]; p=body+'/skills.json'; d=json.load(open(p)); C=json.load(open(champ))['OpenCabinet']
sys.path.insert(0,body); sys.dont_write_bytecode=True
from manip import mirrored
W=[1,1,1,.1,.1,.1]; EDGE=-.19          # the lower edge hangs this far below the middle of the handle
S=dict(stance=[0,-.42,0],anchor='door',h=.77,grip=3.0,steady=True)
def behind(o,in_y=-.22,far=.6,low=1.32,over=None):
    up=dict(by=[0,0,.1],over=over,t=.5,need=.03,w=W) if over else dict(to=[.13,-.01,EDGE+.04],t=.6,need=.03,w=W)
    return [dict(to=[.13,-.01,.5],top=low,t=.8,o=o,tool='tip',hand='flat',need=.03,w=W), up,
     dict(by=[.05,in_y+.01,0],t=.8,need=.04,w=W,f_max=25), dict(probe=[far,0,0],v=.2,f=22.,f_max=35,slack=.08,w=W,lean=[.03,0.]), dict(hold=.3,mark='r')]
def door(X=.09,Y=.05,R=-1.57,pitch=-.5,P=24,D=21,t=9.,low=1.32,feel=True,XF=.15,haul=.45,gap=.15,far=.6):     # right hand, right door
    o=[0.,pitch,R]
    a=[dict(to=[XF,-.10,EDGE+.06],o=o,t=1.6,tool='tip',hand='flat',need=.02,w=W,lean=[0.,0.],tall=.3),
       dict(probe=[0,.18,0],v=.09,f=5.0,f_max=14,w=W,at=[0,0,0],press=0.0,lag=.05),
       dict(by=[0,-.05,0],t=.3,w=W), dict(to=[X,-.07,.5],top=low-.02,t=.6,need=.03,w=W)] if feel else [dict(to=[X,Y-.14,.5],top=low-.04,o=o,t=1.6,tool='tip',hand='flat',need=.02,w=W,lean=[0.,0.],tall=.3)]
    return a+[dict(to=[X,Y,.5],top=low,t=.7,need=.010,wait=.6,w=W,grip=True),
     dict(probe=[0,0,.17],v=.09,f=6.0,f_max=20,w=W,press=0.0),
     dict(drag=.55,deg=D,t=t,push=P,f_max=40,w=W,turn=.5,tries=4,haul=haul,back=.085),
     dict(by=[0,0,0],over=-.035,t=.2,need=.03,wait=.1,w=W), dict(by=[0,gap,0],deep=-.01,over=-.035,t=.45,o=[0.,-1.05,R],need=.02,wait=.2,w=W), dict(by=[0,0,0],over=.04,t=.25,need=.012,wait=.6,fail=.045,w=W),
     dict(to=[.18,-.22,0],over=.07,t=1.0,need=.05,w=W,f_max=35), dict(probe=[far,0,0],v=.2,f=22.,f_max=35,slack=.08,w=W,lean=[.03,0.]), dict(hold=.3,mark='r')]
LIFT=lambda side,**k:[dict(park='curl',t=.7,hand='tucked',side=side,**k),dict(park='lift',t=.6)]
def one(id,want,sy=-.50,**k): return dict(S,id=id,side='r',mirror=True,want=want,hinge='r',stance=[0,sy,0],steps=LIFT('r')+door(**k))
def flip(steps): return mirrored(dict(S,id='x',side='r',hinge='r',steps=steps))['steps']
def pair(id,want,sy=-.50,**k):
    a=door(**k); m=flip(door(**dict(k,feel=False)))
    ready=dict(to=[.17,-.30,.5],top=1.12,o=a[0]['o'],t=1.2,tool='tip',hand='flat',need=.06,wait=1.,w=W,tall=.3)
    steps=LIFT('l')+[dict(park='high',t=.8),*flip([ready])]+LIFT('r',keep=True)+a+[dict(by=[-.10,-.02,-.13],t=.6)]
    m[0]=dict(m[0],side='l',keep=True)
    return dict(S,id=id,side='l',mirror=True,want=want,hinge='both',stance=[0,sy,0],steps=steps+m)
new=[pair('cab_edges',.99),one('cab_edge',.98),one('cab_edge_far',.80,X=.30,XF=.30),one('cab_edge_up',.78,pitch=-1.1),
     dict(one('cab_ajar',.97),ajar='r',steps=LIFT('r')+behind([0.,-.5,-1.57]))]
for s in C: s['want']=round(s['want']*.5,3) if 'want' in s else s.get('want')
C=[{k:v for k,v in s.items() if v is not None} for s in C]
import os
if os.environ.get('TEST'): new+=eval(os.environ['TEST'])
d['OpenCabinet']=new+C
json.dump(d,open(p,'w'),indent=None)
