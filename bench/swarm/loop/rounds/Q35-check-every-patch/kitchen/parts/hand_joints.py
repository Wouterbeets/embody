"""Which joints and links belong to which side: indices into the 43 motors.

Contract
  Inputs   WAIST from `core_tables.py`.   Outputs  ARM, HAND, JOINTS (waist + arm), LINK per side 'l' / 'r'; SIGN and MIRROR for left-to-right.
  Used by  hand_*.py and `manip.py`. Nothing here changes while running.
"""
from robot_core import WAIST

ARM = {'l': tuple(range(15, 22)), 'r': tuple(range(22, 29))}
HAND = {'l': tuple(range(29, 36)), 'r': tuple(range(36, 43))}
SIGN = {'l': 1.0, 'r': -1.0}
MIRROR = (1, -1, -1, 1, -1, 1, -1)          # left arm pose -> right arm pose
LINK = {'l': 'l_hand', 'r': 'r_hand'}
JOINTS = {s: WAIST + ARM[s] for s in 'lr'}
