"""Stand with nothing to do: height and fall over time. rig World and plain kitchen, after a getup.  python t_still.py [seconds]"""
import sys,os,tempfile,math; sys.path[:0]=['/root/w/body','/root/w/kit/rig','/root/w/sensors']
import numpy as np
os.environ.setdefault('EYE','stand-in')
from multiprocessing import Pool
T=float(sys.argv[1]) if len(sys.argv)>1 else 60
def one(a):
    kind,i=a; os.environ['SELF_HOME']=tempfile.mkdtemp()
    if kind=='rig':
        os.environ['G1_SPEC']='/root/w/kit/rig/spec.json'
        from g1_world import World; W=World(); s=W.reset_floor(yaw=i*math.pi/6)
    else:
        from plain_kitchen import PlainKitchen; import robot_core
        W=PlainKitchen(i,()); sp=os.environ['SELF_HOME']+'/s.json'; W.spec(sp); robot_core.SPEC_PATHS=(sp,); s=W.step(None)
    from servo import Servo; sv=Servo(); Z=[]
    for t in range(int(T*500)):
        s.pop('task',None); c=sv.tick(s)
        if kind=='rig': W.command(c); s=W.step()
        else: s=W.step(c)
        if t%int(T*50)==int(T*50)-1:
            n=sv.body.ctx.modules['nav']; Z.append('%.3f%s'%(s['body']['pelvis_pos'][2],'p' if n.last_stand==sv.body.ctx.s.tick else 'w'))
    return kind,i,'falls',W.falls,' '.join(Z)
if __name__=='__main__':
    with Pool(4) as p:
        for r in p.imap(one,[('rig',i) for i in range(4)]+[('kitchen',i) for i in range(60,64)]): print(*r,flush=True)
