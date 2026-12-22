import mujoco
import numpy as np
import world

HALF = 0.5
_match = world.match_base_sim_physics


def thicken(m):
    for g in range(m.ngeom):
        n, b = m.geom(g).name, m.body(m.geom_bodyid[g]).name
        if m.geom_type[g] == mujoco.mjtGeom.mjGEOM_BOX and m.geom_contype[g] and (b == "floor_room_main" or n.startswith("floor_room_")) and m.geom_size[g][2] < HALF:
            m.geom_pos[g][2] += m.geom_size[g][2] - HALF
            m.geom_size[g][2] = HALF
            m.geom_aabb[g][3:] = m.geom_size[g]
            m.geom_rbound[g] = np.linalg.norm(m.geom_size[g])
            m.geom_sameframe[g] = 0


def match_base_sim_physics(m, *args, **kwargs):
    out = _match(m, *args, **kwargs)
    thicken(m)
    return out


world.match_base_sim_physics = match_base_sim_physics
