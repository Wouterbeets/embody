"""Fixture-frame manipulation: waist+arm SE(3) IK, compliant hands, and a contact-aware segment sequencer.

Pure stdlib, 500 Hz. A skill is data (skills.json); nothing here knows a task or a kitchen.
Fixture frame: origin at the grounded anchor, +y INTO the fixture, +x to the right when facing it, +z up.
The servo owns waist 12..14, arms 15..28 and hands 29..42. Legs belong to whole_body.

Contract
  Inputs   start(skill, frame, state): a skill dict (keys in the class text below) and the anchor Frame; then step(state) on every tick.
  Outputs  step: {'q','kp','kd','tau'}, 43 each, leg entries None. For the caller: done, jam, i (step number), meas (tool place, m), offset (m), empty, log, lean, h.
  Start    start(). End: `done` after the last step; the last reference is held from then on.
  Failure  `jam`: a probe stopped by a lip, a `must` probe that met nothing, fingers that closed on nothing, an error over `fail`; also set by `task_memory.py`.
  Used by  `task_act.py` (start, step, freeze, thaw, way_out), `task_tick.py` and `task_verdict.py` (results), `nav.py` (side_pose).
  Parts    hand_steps (sequencer), hand_probe (touch), hand_command (reference to motors), hand_retreat (way back), hand_ik, hand_shapes, hand_poses, hand_math,
           hand_joints. Every old name stays importable from here.
  Numbers  in _measure: 0.08, the share of a new force reading taken per tick, and 0.0008, the damping of the force estimate.
"""
import math

from robot_core import WAIST, mat_mul as mul
from hand_command import Command, F_MAX, K_YIELD
from hand_ik import ArmIK, BESIDE, PAD, STRAIGHT, TILT, TWIST
from hand_joints import ARM, HAND, JOINTS, LINK, MIRROR, SIGN
from hand_math import hand_rot, mul_wide, rot, rotlog, smooth, solve_spd, tapp, transpose
from hand_poses import PARK, REST, W_FULL, mirrored, rest_of, side_pose, world_kin
from hand_probe import BAR, PASSED, Probe
from hand_retreat import BACK_OUT, HOLD_BACK, OVERHEAD, RETRACE, Retreat, TRAIL
from hand_shapes import Hand, TOOLS, tool_offset
from hand_steps import PULLED, SHUT, Steps


class ManipServo(Steps, Probe, Retreat, Command):
    """Runs one skill. Every step is one of
         park  {"park": pose, "t": s}                         joint-space move of the working arm
         move  {"to": [x,y,z], "o": [yaw,pitch,roll], "t": s}  straight line, minimum jerk
         by    {"by": [dx,dy,dz], "t": s}                      relative to the present reference
         probe {"probe": [dx,dy,dz], "v": m/s, "f": N}         advance until the surface pushes back; learns the offset
         arc   {"arc": [cx,cy], "deg": a, "t": s, "turn": k}   swing about a vertical hinge; `again` [dx,dy,dz]: where to grip next if the hand comes away empty
         hold  {"hold": s}
       Shared keys: keep (on a step that hands over to the other `side`: the first hand holds on instead of parking), slack (a hand this many m behind ends the step where it is), lip (a probe stopped this many m early gives the skill up), dodge [dx,dy,dz] (a probe stopped more than `bar` m early tries again that far aside; with `hop` it first backs up so many m), hand, ap, w (6 weights), tool, waist, lean [x,y] (CoM shift), bow (trunk pitch at the hips, rad), tall (knees straightened by, rad), tilt, twist, elbow (limits of waist pitch, waist yaw, elbow, rad), stay (no pull toward the rest posture), h, stiff, need (max tip error to finish), along (cap force only along `by`, end when stuck 2 s).
    """
    empty = None                            # after a grasp: did the fingers close on nothing?

    def __init__(self, robot):
        self.robot = robot
        self.ik = ArmIK(robot.q_min, robot.q_max)
        self.kp0, self.kd0 = list(robot.kp0), list(robot.kd0)
        self.skill = None

    def start(self, skill, frame, state, kin=None):
        self.skill, self.frame = skill, frame
        self.side = skill.get('side', 'r')
        self.q_ref = list(state['motors']['q'])
        self.i, self.k, self.t = -1, 0, 0.0
        self.offset = [0.0, 0.0, 0.0]       # tactile correction of the fixture frame (fixture axes)
        self.integ = [0.0, 0.0, 0.0]
        self.p_ref, self.R_ref = None, None
        self.jam = self.done = False
        self.shape, self.ap, self.stiff = 'tucked', 0.0, 1.0
        self.w, self.tool, self.waist = W_FULL, 'tip', 0.25
        self.lean, self.h, self.bow = [0.0, 0.0], skill.get('h', 0.74), 0.0
        self.tall, self.tilt, self.twist, self.elbow, self.kept = 0.0, TILT, TWIST, STRAIGHT, None
        self.frozen, self.err, self.idle = None, 0.0, None
        self.force, self.give = [0.0] * 3, [0.0] * 3
        self.stalled = 0
        self.empty = None
        self.log = []
        self.parks, self.trail = [], []     # how the working hand got where it is: joint poses, then places passed
        self.meas, self.R_meas = self._measure(state, kin or world_kin(state))
        self._next(state)

    def _measure(self, state, kin):
        """Tool position, hand rotation and external hand force, all in fixture axes."""
        self.kin, self.F = kin, rot(2, self.frame.yaw)
        link, tool = LINK[self.side], tool_offset(self.tool, self.side)
        ids, tau = ARM[self.side], state['motors']['tau']
        Jv, _ = kin.jac(link, ids, tool)
        self.g_arm = {s: kin.gravity(ARM[s]) for s in 'lr'}
        self.g_waist = kin.gravity(WAIST)
        r = [g - tau[j] for g, j in zip(self.g_arm[self.side], ids)]
        A = [[sum(x * y for x, y in zip(Jv[i], Jv[k])) + (0.0008 if i == k else 0.0) for k in (0, 1, 2)] for i in (0, 1, 2)]
        f = tapp(self.F, solve_spd(A, [sum(x * y for x, y in zip(Jv[i], r)) for i in (0, 1, 2)]))
        self.force = [a + 0.08 * (b - a) for a, b in zip(self.force, f)]
        return self.frame.into(kin.point(link, tool)), mul(transpose(self.F), kin.rot(link))

    def step(self, state, kin=None):
        """-> {'q','kp','kd','tau'} (43 each; leg entries are None), after advancing the reference one tick."""
        q = state['motors']['q']
        meas, self.R_meas = self._measure(state, kin or world_kin(state))
        self.meas = meas
        if self.frozen is None:
            if not self.done:
                self._advance(state, meas)
            if self.p_ref is not None and 'park' not in self.seg:
                self._cartesian(state, meas)
                if not self.trail or math.dist(meas, self.trail[-1][0]) > TRAIL or self.tool != self.trail[-1][2]:
                    self.trail.append((list(meas), self.R_ref, self.tool))
        return self._command(q)
