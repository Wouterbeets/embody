"""Export RoboCasa's SonicG1 (29 body + 14 Dex3 joints) on a plain floor as one standalone MJCF."""
import os, shutil, sys
import xml.etree.ElementTree as ET
from robosuite.models.robots.manipulators.sonic_g1_robot import SonicG1
from robosuite.models.grippers.sonic_dex3_gripper import SonicDex3LeftGripper, SonicDex3RightGripper
from robosuite.models.arenas import EmptyArena
from robosuite.models.tasks import ManipulationTask
import mujoco
out=sys.argv[1]
r=SonicG1(idn=0)
r.add_gripper(SonicDex3RightGripper(idn="0_right"), r.eef_name["right"])
r.add_gripper(SonicDex3LeftGripper(idn="0_left"), r.eef_name["left"])
r.set_base_xpos([0,0,0.793])
t=ManipulationTask(mujoco_arena=EmptyArena(), mujoco_robots=[r])
root=ET.fromstring(t.get_xml())
c=root.find('compiler'); print(c.attrib); [c.attrib.pop(k,None) for k in ('meshdir','texturedir','assetdir')]
seen={}
for tag in('mesh','texture'):
    for e in root.iter(tag):
        f=e.get('file')
        if f:
            n=os.path.basename(f)
            if seen.get(n,f)!=f: n=f"{len(seen)}_{n}"
            seen[n]=f; shutil.copy(f,f"{out}/meshes/{n}"); e.set('file',f"meshes/{n}")
open(f"{out}/g1_raw.xml","w").write(ET.tostring(root,encoding='unicode'))
m=mujoco.MjModel.from_xml_path(f"{out}/g1_raw.xml")
print(m.nq,m.nv,m.nu,m.opt.timestep,m.body_mass.sum())
col=(m.geom_contype>0)|(m.geom_conaffinity>0)
for g in range(m.ngeom):
    if col[g]: print(m.body(m.geom_bodyid[g]).name,m.geom(g).name,m.geom_type[g],m.geom_contype[g],m.geom_conaffinity[g],m.geom_size[g].round(3),m.geom_friction[g])
for j in range(m.njnt): print(m.joint(j).name,m.dof_armature[m.jnt_dofadr[j]],m.dof_frictionloss[m.jnt_dofadr[j]],m.dof_damping[m.jnt_dofadr[j]],m.jnt_actfrcrange[j])
print(m.actuator_ctrlrange[:].tolist()); print([m.camera(i).name for i in range(m.ncam)], m.cam_fovy)
