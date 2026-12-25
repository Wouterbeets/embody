"""The head camera: where it is and what a pixel means.

Contract
  Inputs   A Kin in world coordinates (`core_kin.py`) for the pose of the torso.
  Outputs  Camera.project(point) -> (u, v in px, depth in m) or None behind the lens; Camera.ray(u, v) -> (unit world ray, ray length per metre of depth).
  When     One Camera per camera frame, made by `vision.py`.
  Failure  project returns None closer than 0.05 m to the lens plane.
  Used by  `eye_sightings.py`, `eye_answers.py`.
  Numbers  CAM_POS (m), CAM_QUAT (w, x, y, z) in the torso frame; FOCAL, CX, CY, W, H (px).
"""
import math

from robot_core import mat_mul, quat_mat, mat_vec as rot

CAM_POS = (0.0576235, 0.01753, 0.42987)                       # head camera in the torso frame
CAM_QUAT = (0.65925249, 0.25570717, -0.25570717, -0.65925249)
FOCAL, CX, CY, W, H = 120.0 / math.tan(math.radians(89.2411275) / 2), 160.0, 120.0, 320, 240
CAM_ROT = quat_mat(CAM_QUAT)


class Camera:
    """Head-camera pose in the world for one body state (MuJoCo convention: looks along -z, +y up)."""
    __slots__ = ("R", "C")

    def __init__(self, kin):
        self.C = tuple(kin.point("torso", CAM_POS))
        self.R = mat_mul(kin.rot("torso"), CAM_ROT)

    def project(self, p):
        """-> (u, v, depth along the optical axis) or None behind the lens"""
        d = (p[0] - self.C[0], p[1] - self.C[1], p[2] - self.C[2])
        R = self.R
        x, y, z = (R[0][j] * d[0] + R[1][j] * d[1] + R[2][j] * d[2] for j in range(3))
        return None if z > -0.05 else (CX - FOCAL * x / z, CY + FOCAL * y / z, -z)

    def ray(self, u, v):
        """-> unit world ray through a pixel, and ray length per metre of optical depth"""
        d = ((u - CX) / FOCAL, (CY - v) / FOCAL, -1.0)
        n = math.sqrt(d[0] * d[0] + d[1] * d[1] + 1.0)
        r = rot(self.R, d)
        return (r[0] / n, r[1] / n, r[2] / n), n
