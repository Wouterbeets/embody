"""Let a cabinet door go at several angles with nobody touching it (robot lying far away on the floor, motors off): where does it end up?
Usage: drift.py KITCHEN..."""
import sys, os
os.environ.setdefault("MUJOCO_GL","egl"); sys.path[:0]=["/home/user/embody/bench/robocasa"]
import yaml; yaml.safe_load=lambda f: yaml.load(f,Loader=yaml.CSafeLoader)
import numpy as np, mujoco, robosuite, world
for k in map(int,sys.argv[1:]):
    env=robosuite.make("OpenCabinet",robots=["SonicG1"],controller_configs=world.G1_PD_CFG,has_renderer=False,has_offscreen_renderer=True,use_camera_obs=False,
      ignore_done=True,control_freq=world.CTRL_HZ,layout_ids=k,style_ids=k,seed=1377,generative_textures=None,obj_registries=("objaverse","lightwheel")); env.reset()
    world.match_base_sim_physics(env.sim.model._model)
    m,d,f=env.sim.model._model,env.sim.data._data,env.fxtr; m.opt.solver=int(mujoco.mjtSolver.mjSOL_CG)
    d.qpos[:]=d.qpos; mujoco.set_mjcb_control(None)
    js=[i for i in range(m.njnt) if m.joint(i).name in f.door_joint_names]; j=js[-1]; a,v=m.jnt_qposadr[j],m.jnt_dofadr[j]
    sgn=1 if m.jnt_range[j][1]>0 else -1; q0,v0=d.qpos.copy(),d.qvel.copy(); b=m.jnt_bodyid[j]
    fr=[i for i in range(m.nbody) if m.body(i).name.endswith("pelvis")]
    print("KITCHEN",k,m.joint(j).name,"mass",round(float(m.body_subtreemass[b]),2),"inertia about hinge",round(float(d.cinert.shape[0] and m.dof_M0[v]),3),"timestep",m.opt.timestep,"axis",d.xaxis[j],"gravcomp",m.body_gravcomp[b],flush=True)
    for deg in (5,10,15,18,20,22,24,26,30,40,60,85):
        d.qpos[:]=q0; d.qvel[:]=0; d.ctrl[:]=0; d.qpos[a]=sgn*np.radians(deg); mujoco.mj_forward(m,d); tr=[]; cons=set()
        for t in range(3000):
            mujoco.mj_step(m,d)
            if t%500==499: tr.append(round(float(np.degrees(d.qpos[a]))*sgn))
            for c in d.contact[:d.ncon]:
                x,y=m.geom_bodyid[c.geom1],m.geom_bodyid[c.geom2]
                if (x==b or m.body_parentid[x]==b)!=(y==b or m.body_parentid[y]==b): cons.add(m.body(y if (x==b or m.body_parentid[x]==b) else x).name)
        print(f"  released at {deg:2}: after 1..6 s {tr}  passive {d.qfrc_passive[v]:.3f} touching {sorted(cons)[:4]}",flush=True)
    env.close()
