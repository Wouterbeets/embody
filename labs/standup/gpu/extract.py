"""Export physics-only MJCF from the local 3.3.1 kitchen. Do not distribute the assets."""
import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco as mj
import numpy as np
from scipy.spatial import ConvexHull


def vec(a):
    return ' '.join(format(x, '.16g') for x in np.ravel(a))


def dojo(m, rig, primitive):
    root = ET.Element('mujoco', model='G1 floor drill')
    ET.SubElement(root, 'compiler', angle='radian', inertiafromgeom='false')
    ET.SubElement(root, 'option', timestep='0.002', integrator='Euler', cone='pyramidal', solver='CG',
                  iterations=str(m.opt.iterations), tolerance=str(m.opt.tolerance))
    assets = ET.SubElement(root, 'asset')
    world = ET.SubElement(root, 'worldbody')
    ET.SubElement(world, 'geom', name='floor', type='box', size='6 6 .02', pos='0 0 -.02')
    base = int(rig['pelvis_body_id'])
    bodies = {0: world}
    for i in range(base, m.nbody):
        if i != base and (not m.body_parentid[i] or m.body_parentid[i] not in bodies):
            continue
        parent = bodies[m.body_parentid[i]]
        b = bodies[i] = ET.SubElement(parent, 'body', name=m.body(i).name, pos=vec(m.body_pos[i]),
                                      quat=vec(m.body_quat[i]))
        if m.body_mass[i]:
            ET.SubElement(b, 'inertial', pos=vec(m.body_ipos[i]), quat=vec(m.body_iquat[i]),
                          mass=str(m.body_mass[i]), diaginertia=vec(m.body_inertia[i]))
        for j in np.flatnonzero(m.jnt_bodyid == i):
            if m.jnt_type[j] == mj.mjtJoint.mjJNT_FREE:
                ET.SubElement(b, 'freejoint', name=m.joint(j).name)
                continue
            v = m.jnt_dofadr[j]
            joint = ET.SubElement(b, 'joint', name=m.joint(j).name, type='hinge', pos=vec(m.jnt_pos[j]),
                                  axis=vec(m.jnt_axis[j]), range=vec(m.jnt_range[j]),
                                  damping=str(m.dof_damping[v]), armature=str(m.dof_armature[v]),
                                  frictionloss=str(m.dof_frictionloss[v]), solreflimit=vec(m.jnt_solref[j]),
                                  solimplimit=vec(m.jnt_solimp[j]), solreffriction=vec(m.dof_solref[v]),
                                  solimpfriction=vec(m.dof_solimp[v]))
            if m.jnt_actfrclimited[j]:
                joint.set('actuatorfrcrange', vec(m.jnt_actfrcrange[j]))
        for g in np.flatnonzero(m.geom_bodyid == i):
            if not (m.geom_contype[g] or m.geom_conaffinity[g]):
                continue
            geom = ET.SubElement(b, 'geom', name=m.geom(g).name, pos=vec(m.geom_pos[g]), quat=vec(m.geom_quat[g]),
                                 friction=vec(m.geom_friction[g]), solref=vec(m.geom_solref[g]),
                                 solimp=vec(m.geom_solimp[g]), condim=str(m.geom_condim[g]))
            kind = mj.mjtGeom(m.geom_type[g]).name.removeprefix('mjGEOM_').lower()
            if kind == 'mesh':
                k = m.geom_dataid[g]
                verts = m.mesh_vert[m.mesh_vertadr[k]:m.mesh_vertadr[k]+m.mesh_vertnum[k]]
                if primitive:
                    # Fit one capsule on the longest principal axis of the original collider.
                    lo, hi = verts.min(0), verts.max(0)
                    center, radii = .5*(lo+hi), .5*(hi-lo)
                    axis = radii.argmax()
                    radius = float(np.mean(np.delete(radii, axis)))
                    half = max(.0001, float(radii[axis]) - radius)
                    rot = np.empty(9)
                    mj.mju_quat2Mat(rot, m.geom_quat[g])
                    pos = m.geom_pos[g] + rot.reshape(3, 3) @ center
                    delta = half * rot.reshape(3, 3)[:, axis]
                    del geom.attrib['pos'], geom.attrib['quat']
                    geom.attrib.update(type='capsule', size=str(radius), fromto=vec([pos-delta, pos+delta]))
                else:
                    name = f'hull_{g}'
                    ET.SubElement(assets, 'mesh', name=name, vertex=vec(verts[ConvexHull(verts).vertices]))
                    geom.attrib.update(type='mesh', mesh=name)
            else:
                geom.attrib.update(type=kind, size=vec(m.geom_size[g]))
    actuators = ET.SubElement(root, 'actuator')
    for a in sorted(rig['actuator_ids']):
        ET.SubElement(actuators, 'motor', name=m.actuator(a).name, joint=m.joint(m.actuator_trnid[a, 0]).name,
                      ctrlrange=vec(m.actuator_ctrlrange[a]), gear=vec(m.actuator_gear[a]))
    return ET.tostring(root, encoding='unicode')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('rig', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    args.out.mkdir(exist_ok=True)
    m = mj.MjModel.from_binary_path(str(args.rig / 'kitchen.mjb'))
    with np.load(args.rig / 'rig.npz') as rig:
        assert int(rig['base_qpos_adr']) == int(rig['base_qvel_adr']) == 0
        for name in ('capsule', 'hull'):
            path = args.out / (name + '.xml')
            path.write_text(dojo(m, rig, name == 'capsule'))
            reduced = mj.MjModel.from_xml_path(str(path))
            assert (reduced.nq, reduced.nv, reduced.nu) == (50, 49, 43)
            assert [m.joint(i).name for i in range(44)] == [reduced.joint(i).name for i in range(44)]
            np.testing.assert_allclose(reduced.body_subtreemass[1], m.body_subtreemass[int(rig['pelvis_body_id'])])
            np.testing.assert_array_equal(reduced.actuator_trnid, m.actuator_trnid[:43])
            for field in ('dof_armature', 'dof_damping', 'dof_frictionloss'):
                np.testing.assert_allclose(getattr(reduced, field), getattr(m, field)[:49])
            print(name, reduced.nv, 'dofs', reduced.ngeom, 'colliders', reduced.body_subtreemass[1], 'kg')


if __name__ == '__main__':
    main()
