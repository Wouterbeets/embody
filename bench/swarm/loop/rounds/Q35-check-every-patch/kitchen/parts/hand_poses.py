"""Arm postures by name, and the reflection of a skill to the other hand.

Contract
  Inputs   A posture name and a side; for mirrored() a skill dict; for world_kin() a state.
  Outputs  side_pose: seven arm angles (rad). rest_of: ten angles the null space of the IK is drawn to. mirrored: a new skill dict, id + "_m". world_kin: a Kin in world.
  When     side_pose and rest_of per tick; mirrored once at load.
  Failure  KeyError for an unknown posture name.
  Used by  hand_*.py and `manip.py`; `task_book.py` (mirrored); `nav.py` (side_pose 'back' for tucked arms).
  Numbers  PARK, REST (rad, left arm; shoulder pitch, roll, yaw, elbow, wrist roll, pitch, yaw;
           REST has waist yaw, roll, pitch before these), W_FULL (six IK weights).
"""
from robot_core import Kin
from hand_joints import MIRROR

REST = (0.0, 0.0, 0.0, 0.1, 0.35, 0.0, 0.6, 0.0, 0.0, 0.0)          # elbow-out posture, left arm
PARK = {'fold': (0.25, 0.25, 0.0, -0.35, 0.0, 0.0, 0.0), 'side': (0.35, 0.30, 0.0, 0.7, 0.0, 0.0, 0.0),
        'lift': (0.55, 0.35, 1.30, -1.0, 0.0, 0.0, 0.0),
        'back': (0.95, 0.25, 0.0, 0.10, 0.0, 0.0, 0.0), 'high': (0.45, 0.25, 0.0, -1.0, 0.0, 0.0, 0.0)}
W_FULL = (1.0, 1.0, 1.0, 0.16, 0.16, 0.16)


def side_pose(name, side):
    p = PARK[name]
    return [v * m for v, m in zip(p, MIRROR)] if side == 'r' else list(p)


def rest_of(side):
    return REST if side == 'l' else REST[:3] + tuple(v * m for v, m in zip(REST[3:], MIRROR))


def world_kin(state):
    b = state['body']
    return Kin(state['motors']['q'], b['pelvis_quat'], b['pelvis_pos'])


def mirrored(skill):
    """The same skill for the other hand: reflect x, yaw and roll."""
    out = dict(skill, side='l' if skill.get('side', 'r') == 'r' else 'r', id=skill['id'] + '_m')
    if skill.get('hinge') in ('l', 'r'):
        out['hinge'] = 'l' if skill['hinge'] == 'r' else 'r'
    x, y, yaw = skill['stance']
    out['stance'] = [-x, y, -yaw]
    if 'beside' in skill:               # m the body may stand to the right (+) of its stance when furniture stops it there
        out['beside'] = -skill['beside']
    out['steps'] = []
    for s in skill['steps']:
        s = dict(s)
        for k in ('to', 'by', 'probe', 'at', 'arc', 'lean', 'dodge', 'again'):
            if k in s:
                s[k] = [-s[k][0]] + list(s[k][1:])
        if 'o' in s:
            s['o'] = [-s['o'][0], s['o'][1], -s['o'][2]]
        if 'torso' in s:
            s['torso'] = [-s['torso'][0], -s['torso'][1], s['torso'][2]]
        if 'deg' in s:
            s['deg'] = -s['deg']
        if 'side' in s:
            s['side'] = 'l' if s['side'] == 'r' else 'r'
        out['steps'].append(s)
    return out
