import json,sys
from copy import deepcopy
b=sys.argv[1]; p=f'/home/user/q18/bodies/{b}/skills.json'; d=json.load(open('/home/user/q18/bodies/champ/skills.json')); C=d['OpenCabinet']
sys.path.insert(0,f'/home/user/q18/bodies/{b}')
from manip import mirrored
W=[1,1,1,.1,.1,.1]
# right hand, right door
def door(X=.06,Y=.038,R=-1.57,pitch=-.5,yaw=0.,P=16,D=48,t=4.5,lean=(0.,0.),turn=.5,low=1.32,in_y=-.22,far=.6,over=.045,wy=0.,wp=None):
    o=[yaw,pitch,R]; o2=[wy,pitch if wp is None else wp,R]
    return [
     dict(to=[X,Y-.14,.5],top=low-.04,o=o,t=1.6,tool='tip',hand='flat',need=.02,w=W,lean=[0.,0.],tall=.3),
     dict(to=[X,Y,.5],top=low,t=.8,need=.012,wait=.6,w=W,grip=True),
     dict(probe=[0,0,.17],v=.09,f=6.0,f_max=20,w=W,press=0.0),
     dict(drag=.40,under=True,deg=D,t=t,push=P,f_max=28,w=W,turn=turn,tries=2,slip=.03),
     dict(by=[0,0,-.06],t=.4),
     dict(to=[.13,-.07,.5],top=low,t=.8,need=.03,w=W,lean=list(lean)),
     dict(by=[0,0,.1],over=over,t=.5,need=.03,w=W),
     dict(by=[.05,in_y+.07,0],t=.8,o=o2,need=.04,w=W,f_max=25),
     dict(probe=[far,0,0],v=.2,f=14.,f_max=25,slack=.08,w=W),
     dict(hold=.3)]
S=dict(anchor='door',stance=[0,-.36,0],want=.99,h=.77,grip=3.0)
def one(id,sx=0.,sy=-.42,**k): return dict(S,id=id,side='r',mirror=True,hinge='r',stance=[sx,sy,0],steps=[dict(park='lift',t=.9,hand='tucked')]+door(**k)+[dict(hold=.3)])
def flip(steps): return mirrored(dict(S,id='x',side='r',hinge='r',steps=steps))['steps']
def pair(id,first='r',sx=0.,sy=-.42,**k):
    a=door(**k); m=flip(a); s=1
    ready=dict(to=[.24,-.24,.5],top=1.18,o=a[0]['o'],t=1.2,tool='tip',hand='flat',need=.06,wait=1.,w=W,tall=.3)
    steps=[dict(park='lift',t=1.2,hand='tucked',side='l'),dict(park='high',t=.8),*flip([ready]),dict(park='lift',t=.8,hand='tucked',side='r',keep=True)]+a
    steps+=[dict(by=[-.10,-.02,-.13],t=.6)]
    m[0]=dict(m[0],side='l',keep=True)
    sk=dict(S,id=id,side='l',hinge='both',stance=[sx,sy,0],steps=steps+m)
    return sk if first=='r' else dict(mirrored(sk),id=id)
def save(pool): d['OpenCabinet']=pool+C; json.dump(d,open(p,'w'))
