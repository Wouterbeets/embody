/* Steps many G1 bodies: 500 Hz joint servo with Unitree's measured torque-speed curve, then mj_step, then a contact summary.
   Per body k:   tgt[k*nu] joint targets.  Shared per joint: kp kd y1 y2 x1 x2 (see g1.py).  cls[geom]: 0 ignore, 1 left foot,
   2 right foot, 3 rest of the robot, 4 ground, 5 and up: props (5 + prop number).
   out[k*OUT]:   0,1 foot on ground (last tick)  2,3 mean normal force N  4 rest of the robot touched the ground
                 5 robot touched a prop (bit mask)  6 highest joint speed / no-load speed  7 joint work J
                 8 min x and 9 max x of robot-ground contact points, 10,11 the same for each foot's min x, 12,13 max x
                 14 largest |force| between body (not feet) and ground N
                 16,17 last physics step (1..nsub) at which each foot was on the ground, 0 if it was not */
#include <math.h>
#include <string.h>
#include <mujoco/mujoco.h>
#define OUT 18

void g1_step(int k, const mjModel **ms, mjData **ds, int nsub, int nu, const int *qa, const int *va, const int *act,
             const double *tgt, const double *kp, const double *kd, const double *y1, const double *y2, const double *x1,
             const double *x2, const double *strength, const int *cls, double *out, const double *ff) {
  for (int b = 0; b < k; b++) {
    const mjModel *m = ms[b];
    mjData *d = ds[b];
    double *o = out + b * OUT;
    memset(o, 0, OUT * sizeof(double));
    o[8] = o[10] = o[11] = 1e9;
    o[9] = o[12] = o[13] = -1e9;
    int props = 0;
    for (int s = 0; s < nsub; s++) {
      double work = 0;
      for (int j = 0; j < nu; j++) {
        double v = d->qvel[va[j]], a = fabs(v), t = kp[j] * (tgt[b * nu + j] - d->qpos[qa[j]]) - kd[j] * v;
        if (ff) t += ff[b * nu + j];
        double lim = (t * v > 0 ? y1[j] : y2[j]) * strength[b];
        if (a > x1[j]) lim *= a < x2[j] ? (x2[j] - a) / (x2[j] - x1[j]) : 0;
        t = t > lim ? lim : t < -lim ? -lim : t;
        d->ctrl[act[j]] = t;
        work += fabs(t * v);
        if (j < 29 && a / x2[j] > o[6]) o[6] = a / x2[j];
      }
      mj_step(m, d);
      o[7] += work * m->opt.timestep;
      o[0] = o[1] = 0;
      for (int c = 0; c < d->ncon; c++) {
        const mjContact *q = d->contact + c;
        int g = cls[q->geom1], h = cls[q->geom2];
        if (g > h) { int x = g; g = h; h = x; }
        if (g < 1 || g > 3 || h < 4 || q->efc_address < 0) continue;
        if (h > 4) { props |= 1 << (h - 5); continue; }
        mjtNum f[6];
        mj_contactForce(m, d, c, f);
        double x = q->pos[0];
        if (g == 3) {
          o[4] = 1;
          if (f[0] > o[14]) o[14] = f[0];
        } else {
          o[g - 1] = 1;
          o[15 + g] = s + 1;
          o[g + 1] += f[0] / nsub;
          if (x < o[9 + g]) o[9 + g] = x;
          if (x > o[11 + g]) o[11 + g] = x;
        }
        if (x < o[8]) o[8] = x;
        if (x > o[9]) o[9] = x;
      }
    }
    o[5] = props;
  }
}
