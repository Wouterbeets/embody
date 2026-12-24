"""The robot as 30 links (pelvis + 29), fingers lumped into the wrist at joint zero.
python make_tree.py KIT/rig SENSORS OUT   writes tree.json (the rig's and RoboCasa's G1) and tree_menagerie.json (the plain kitchen's),
whose torso joint sits 1 to 2 cm elsewhere and whose torso is 1.8 kg lighter."""
import json,sys; sys.path[:0]=sys.argv[1:3]; OUT=sys.argv[3]
import numpy as np, mujoco
import g1_world as G
import plain_kitchen as K


def export(m,names,pelvis,path):
    d=mujoco.MjData(m); base=m.jnt_qposadr[m.body_jntadr[pelvis]]; d.qpos[:]=0; d.qpos[base+3]=1; mujoco.mj_kinematics(m,d); mujoco.mj_comPos(m,d)
    bj=[m.jnt_bodyid[m.joint(n).id] for n in names]; idx={b:i+1 for i,b in enumerate(bj)}; idx[pelvis]=0
    owner={}
    for b in range(1,m.nbody):
        a=b
        while a and a not in idx: a=m.body_parentid[a]
        if a: owner[b]=idx[a]
    base=[pelvis]+bj; links=[]
    for i,b in enumerate(base):
        own=[k for k in owner if owner[k]==i]; mass=float(sum(m.body_mass[k] for k in own))
        R,p=d.xmat[b].reshape(3,3),d.xpos[b]
        com=R.T@(sum(m.body_mass[k]*d.xipos[k] for k in own)/mass-p)
        L=dict(name=m.body(b).name.replace('robot0_',''),mass=round(mass,6),com=com.round(6).tolist())
        if i:
            a=m.body_parentid[b]; pr,pp=np.eye(3),np.zeros(3)
            while a not in idx: a=m.body_parentid[a]
            Rp,pp=d.xmat[a].reshape(3,3),d.xpos[a]
            ax=m.jnt_axis[m.joint(names[i-1]).id]; assert np.allclose(np.sort(np.abs(ax)),[0,0,1]) and ax.max()>.99 and np.allclose(m.jnt_pos[m.joint(names[i-1]).id],0)
            L.update(parent=idx[a],pos=(Rp.T@(p-pp)).round(6).tolist(),rot=(Rp.T@R).round(8).ravel().tolist(),axis=int(ax.argmax()))
        links.append(L)
    print(sum(l['mass'] for l in links)); json.dump(links,open(path,'w'),indent=0)


m=G.build_model(); export(m,[j['name'] for j in G.SPEC['joints'][:29]],G.World(m).pelvis,OUT+'/tree.json')
w=K.PlainKitchen(0,supine=False); export(w.m,K.joint_names()[:29],w.pelvis,OUT+'/tree_menagerie.json')
