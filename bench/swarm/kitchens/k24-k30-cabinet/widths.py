"""Door width (free edge to hinge, seen from the front) of each kitchen's OpenCabinet scene. No robot code, no physics. Usage: widths.py K..."""
import sys, os, json
os.environ.setdefault("MUJOCO_GL","egl")
sys.path[:0]=["/home/user/embody/bench/robocasa"]
import yaml; yaml.safe_load=lambda f: yaml.load(f,Loader=yaml.CSafeLoader)
import numpy as np, robosuite, world
for k in map(int,sys.argv[1:]):
    err=None
    for a in range(4):          # world.py retries the same kitchen with the next seed
        try:
            env=robosuite.make("OpenCabinet",robots=["SonicG1"],controller_configs=world.G1_PD_CFG,has_renderer=False,has_offscreen_renderer=True,use_camera_obs=False,
              ignore_done=True,control_freq=world.CTRL_HZ,layout_ids=k,style_ids=k,seed=1377+a,generative_textures=None,obj_registries=("objaverse","lightwheel")); env.reset(); break
        except Exception as e: err=e; env=None
    if env is None: print(json.dumps(dict(kitchen=k,error=str(err)[:200])),flush=True); continue
    m,d,f=env.sim.model._model,env.sim.data._data,env.fxtr; J=f.door_joint_names; out=[]
    for i in [i for i in range(m.njnt) if m.joint(i).name in J]:
        n=m.joint(i).name; side=next((x for x in ("left","right") if n.endswith(x+"doorhinge")),""); hs=[g for g in range(m.ngeom) if (bn:=m.body(m.geom_bodyid[g]).name).startswith(f.name) and "handle" in bn and (side+"_door" in bn[len(f.name):] or not side)]
        h=d.geom_xpos[hs].mean(0); out.append(dict(hinge_to_handle=round(float(np.linalg.norm(h[:2]-d.xanchor[i][:2])),3),handle_z=round(float(h[2]),3),stiffness=float(m.jnt_stiffness[i]),damping=float(m.dof_damping[m.jnt_dofadr[i]])))
    print(json.dumps(dict(kitchen=k,cabinet=type(f).__name__,name=f.name,attempt=a,doors=out)),flush=True); env.close()
