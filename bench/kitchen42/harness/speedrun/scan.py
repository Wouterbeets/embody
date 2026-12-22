import os,sys,json,time
sys.dont_write_bytecode=True
D=sys.argv[1]; sys.path[:0]=[D+"/kit","/home/wouter/embody-hand-lab/bench/robocasa"]
import sim_env,world,numpy as np
T=world.DEFAULT_TASKS
orig=world.robosuite.make
for spec in sys.argv[3:]:
    lay,sty=map(int,spec.split(':')); r={'layout':lay,'style':sty,'bad':{},'spawn':{}}
    t0=time.time()
    for t in T:
        used=[]
        def mk(*a,**k): used.append((k['layout_ids'],k['style_ids'])); return orig(*a,**k)
        world.robosuite.make=mk; sim_env._ORIG_MAKE=mk
        try:
            w=sim_env.make_sim_world(task=t,seed=lay,layout_id=lay,style_id=sty,settle_ticks=60)
            if used[-1]!=(lay,sty): r['bad'][t]=f'fell back to {used[-1]}'
            else:
                m,d=w.env.sim.model._model,w.env.sim.data._data; worst=0
                rob=np.array([m.body(b).name.startswith(('robot0','gripper0')) for b in m.geom_bodyid]); fl=np.array([m.geom(g).name.startswith('floor_room_') or m.body(m.geom_bodyid[g]).name=='floor_room_main' for g in range(m.ngeom)])
                for i in range(d.ncon):
                    a,b=d.contact[i].geom1,d.contact[i].geom2
                    if rob[a]!=rob[b] and not fl[a] and not fl[b]: worst=max(worst,-d.contact[i].dist)
                if worst>.005: r['spawn'][t]=round(worst*1000)
                if w.spawn_moved!=0: r.setdefault('moved',{})[t]=w.spawn_moved
            w.close()
        except Exception as e: r['bad'][t]=str(e)[-90:]
    r['s']=round(time.time()-t0); open(sys.argv[2],'a').write(json.dumps(r)+'\n')
