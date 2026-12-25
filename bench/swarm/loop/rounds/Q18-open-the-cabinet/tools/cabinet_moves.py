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
def door(X=.09,Y=.05,R=-1.57,pitch=-.5,P=24,D=19,t=9.,low=1.32,feel=True,XF=.15,haul=.55,gap=.15,far=.6,wide=.55,quick=True):     # right hand, right door
    o=[0.,pitch,R]
    a=[dict(to=[XF,-.13,EDGE+.06],o=o,t=1.6,tool='tip',hand='flat',need=.02,w=W,lean=[0.,0.],tall=.3),
       dict(probe=[0,.23,0],v=.10,f=5.0,f_max=14,w=W,at=[0,0,0],press=0.0,lag=.05),
       dict(by=[0,-.05,0],t=.3,w=W), dict(to=[X,-.07,.5],top=low-.02,t=.6,need=.03,w=W)] if feel else [dict(to=[X,Y-.14,.5],top=low-.04,o=o,t=1.6,tool='tip',hand='flat',need=.02,w=W,lean=[0.,0.],tall=.3)]
    return a+[dict(to=[X,Y,.5],top=low,t=.7,need=.010,wait=.6,w=W,grip=True),
     dict(probe=[0,0,.19],v=.09,f=6.0,f_max=20,w=W,press=0.0,near=EDGE),
     dict(drag=wide,deg=D,t=t,push=P,f_max=40,w=W,turn=.5,tries=4,haul=haul,back=.085),
     *([dict(by=[0,.02,0],over=-.035,t=.12,need=.03,wait=.04,w=W), dict(by=[0,gap,0],deep=-.03,over=-.035,t=.22,o=[0.,-1.05,R],need=.03,wait=.06,w=W), dict(by=[0,0,0],over=.04,t=.15,need=.012,wait=.6,fail=.045,w=W)] if quick else [dict(by=[0,0,0],over=-.035,t=.2,need=.03,wait=.1,w=W), dict(by=[0,gap,0],deep=-.03,over=-.035,t=.45,o=[0.,-1.05,R],need=.02,wait=.2,w=W), dict(by=[0,0,0],over=.04,t=.25,need=.012,wait=.6,fail=.045,w=W)]),
     dict(to=[.18,-.22,0],over=.07,t=1.0,need=.05,slack=9.,w=W,f_max=35), dict(probe=[far,0,0],v=.2,f=22.,f_max=35,slack=.08,w=W,lean=[.03,0.]), dict(hold=.3,mark='r')]
def ins(yaw=.6,z=-.03,tx=-.10,ty=.14,pitch=-.3,far=.25,roll=1.0):           # right hand goes in through the open right half and takes the left door along from behind
    o=[yaw,pitch,roll]
    return [dict(to=[.24,-.20,z],o=o,t=.8,need=.05,w=W,f_max=35), dict(to=[.10,-.02,z],t=.5,need=.04,w=W,f_max=35), dict(to=[.08,ty+.03,z],t=.5,need=.04,w=W,f_max=35), dict(to=[tx,ty,z],t=.4,need=.04,w=W,f_max=35),
     dict(to=[tx,-.14,z],t=.7,need=.06,w=W,f_max=35), dict(to=[tx-.08,-.20,z],t=.5,need=.06,w=W,f_max=35),
     dict(probe=[-far,0,0],v=.25,f=22.,f_max=35,slack=.08,w=W), dict(hold=.1)]     # halfway is enough: the other hand finishes it
INS=[dict(pitch=-.3,z=-.03,roll=1.57),dict(pitch=-.3,z=-.03,roll=0.),dict(pitch=-.8,z=-.03,roll=1.57),dict(pitch=-.3,z=-.05,roll=.8,yaw=.6)]
LIFT=lambda side,**k:[dict(park='curl',t=.7,hand='tucked',side=side,**k),dict(park='lift',t=.6)]
def one(id,want,sy=-.46,**k): return dict(S,id=id,side='r',mirror=True,want=want,hinge='r',stance=[0,sy,0],steps=LIFT('r')+door(**k))
def flip(steps): return mirrored(dict(S,id='x',side='r',hinge='r',steps=steps))['steps']
def pair(id,want,sy=-.46,**k):
    a=door(**k); m=flip(door(**dict(k,feel=False)))
    ready=dict(to=[.17,-.30,.5],top=1.12,o=a[0]['o'],t=1.2,tool='tip',hand='flat',need=.06,wait=1.,w=W,tall=.3)
    steps=LIFT('l')+[dict(park='high',t=.8),*flip([ready])]+LIFT('r',keep=True)+a+[dict(by=[-.10,-.02,-.13],t=.6),dict(park='high',t=.7)]     # tucked, or its weight topples us in the second pull
    m[0]=dict(m[0],side='l',keep=True)
    return dict(S,id=id,side='l',mirror=True,want=want,hinge='both',stance=[0,sy,0],steps=steps+m)
new=[pair('cab_edges',.99),one('cab_edge',.98),one('cab_edge_far',.80,X=.30,XF=.30,wide=.32,P=30),one('cab_edge_up',.78,pitch=-1.1),
     dict(one('cab_ajar',.97),ajar='r',steps=LIFT('r')+behind([0.,-.5,-1.57]))]
for s in C: s['want']=round(s['want']*.5,3) if 'want' in s else s.get('want')
C=[{k:v for k,v in s.items() if v is not None} for s in C]
def inside(id,want,sx=.16,sy=-.42,**k): return dict(S,id=id,side='r',mirror=True,want=want,hinge='l',through='r',stance=[sx,sy,0],steps=LIFT('r')+ins(**k))
new+=[inside('cab_in',.80),inside('cab_in_far',.60,sx=.20,tx=-.13,ty=.16)]
import os
if os.environ.get('TEST'): new+=eval(os.environ['TEST'])
d['OpenCabinet']=new+C
json.dump(d,open(p,'w'),indent=None)
