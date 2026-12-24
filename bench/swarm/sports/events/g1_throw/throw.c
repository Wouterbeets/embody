// The inner loop of one throw: servo, balance, finger release, air, and what the referee watches. Built by rig.py.
#include <math.h>
#include <string.h>
#include <mujoco/mujoco.h>
#define NU 43
#define PATH0 700
#define PI 3.14159265358979

typedef struct {
  // layout of the model
  int q0, v0, root, oq, ov, palm, obj_body, obj_geom, floor, nfeet, feet[8], foot_body[2], fing[7], pitch[2], roll[2], hip[2], javelin;
  double kp[NU], kd[NU], tau[NU], x1[NU], x2[NU], grip[3], close[7], open[7];
  double radius, mass, half, fin;
  // this throw
  double goal, call[9];                                // goal > 0: let go when the called distance, a fit on the hand's state, reaches it
  double soon, late, lag, ca, sa, mark, bal[8], turn, p0[3], rel;
  double kp2[NU], kd2[NU], hold[NU];                   // the legs' own policy: gains and the present targets
  double dt;
  int i, have_p0, nT, legs;
  // what was seen
  double path[1500][3];                               // the grip point on every step from the wind-up on, from the joint angles
  int out, landed, fall, rehit, broken;
  double last_t, last_p[3], last_v[3], land[3], axis[3], t_land, t_fall, line, cx0, cy0, up, peak_speed[NU];
} Ctx;

static void air(const Ctx* c, const mjModel* m, mjData* d) {
  mjtNum* w = d->xfrc_applied + 6 * c->obj_body;
  const mjtNum* v = d->qvel + c->ov;
  double speed = sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]), area = PI * c->radius * c->radius;
  if (!c->javelin) {
    for (int k = 0; k < 3; k++) w[k] = -0.5 * 1.2 * 0.5 * area * speed * v[k];
    return;
  }
  const mjtNum* R = d->xmat + 9 * c->obj_body;
  mjtNum b[3], f[3] = {0, 0, -0.5 * 1.2 * 0.2 * area * speed}, t[3] = {0, 0, 0};
  mju_mulMatTVec3(b, R, v);
  f[2] *= b[2];
  for (int k = 0; k < 10; k++) {                       // ten strips of the shaft, the first carries the fins
    double z = c->half * .9 * (-1 + 2 * k / 9.0), px = b[0] + v[4] * z, py = b[1] - v[3] * z;
    double s = 0.5 * 1.2 * 1.1 * 2 * c->radius * c->half / 5 * sqrt(px * px + py * py);
    if (!k) s += 0.5 * 1.2 * 3.0 * c->fin * speed;
    f[0] -= s * px; f[1] -= s * py; t[0] += z * s * py; t[1] -= z * s * px;
  }
  mju_mulMatVec3(w, R, f); mju_mulMatVec3(w + 3, R, t);
}

// Servo one step towards q.
void servo(Ctx* c, const mjModel* m, mjData* d, const double* q) {
  air(c, m, d);
  for (int j = 0; j < NU; j++) {
    double v = d->qvel[c->v0 + j], a = fabs(v), t = (c->legs ? c->kp2 : c->kp)[j] * (q[j] - d->qpos[c->q0 + j]) - (c->legs ? c->kd2 : c->kd)[j] * v, lim = c->tau[j];
    if (t * v > 0) lim *= mju_clip((c->x2[j] - a) / (c->x2[j] - c->x1[j]), 0, 1);
    t = mju_clip(t, -lim, lim);
    if (a > c->x2[j]) {                                // spun faster than its top speed, a motor can only brake
      double brake = c->tau[j] * mju_min(1, (a - c->x2[j]) / (.05 * c->x2[j]));
      t = v > 0 ? mju_min(t, -brake) : mju_max(t, brake);
    }
    d->ctrl[j] = t;
    if (!c->out && a > c->peak_speed[j]) c->peak_speed[j] = a;
  }
  mj_step(m, d);
}

static int foot(const Ctx* c, const mjModel* m, int g) { int b = m->geom_bodyid[g]; return b == c->foot_body[0] || b == c->foot_body[1]; }

// What the fit sees at step i: place, velocity over the last 4 ms, and where that would fly without air.
void hand_state(const Ctx* c, int i, double* f) {
  const double *p = c->path[i - PATH0], *p0 = c->path[i - PATH0 - 4];
  double v[3], z = mju_max(p[2], .05);
  for (int k = 0; k < 3; k++) v[k] = (p[k] - p0[k]) / (4 * c->dt);
  double T = (v[2] + sqrt(v[2] * v[2] + 2 * 9.81 * z)) / 9.81;
  f[0] = p[2]; f[1] = v[0]; f[2] = v[1]; f[3] = v[2]; f[4] = T; f[5] = p[0] + v[0] * T; f[6] = p[1] + v[1] * T; f[7] = v[0] * v[2];
}

// Up to n steps of the throw, following table T (nT rows). Returns 0 when the throw is over.
int run(Ctx* c, mjModel* m, mjData* d, const double* T, int n, double end, double after) {
  const double dt = c->dt;
  const int check = mju_max(1, round(.004 / dt));
  double q[NU];
  for (int s = 0, jump; s < n; s += jump, c->i += jump) {
    double t = c->i * dt;
    jump = c->out && c->legs && !(c->i & 1) && s + 1 < n && (c->landed || d->qpos[c->oq + 2] > .5) ? 2 : 1;
    if (t > end || (after > 0 && c->landed && t > c->t_land + after)) return 0;
    memcpy(q, c->legs ? c->hold : T + NU * (c->i < c->nT ? c->i : c->nT - 1), sizeof q);
    if (c->i >= PATH0 && c->i < PATH0 + 1500) {
      mjtNum* p = c->path[c->i - PATH0];
      mju_mulMatVec3(p, d->xmat + 9 * c->palm, c->grip); mju_addTo3(p, d->xpos + 3 * c->palm);
    }
    if (c->rel > 8 && t > c->soon - .01) {             // which way is the hand going, from the joint angles
      mjtNum p[3];
      mju_mulMatVec3(p, d->xmat + 9 * c->palm, c->grip); mju_addTo3(p, d->xpos + 3 * c->palm);
      if (c->have_p0) {
        double vx = (p[0] - c->p0[0]) / dt, vy = (p[1] - c->p0[1]) / dt, vz = (p[2] - c->p0[2]) / dt;
        double now = c->ca * atan2(vy, vx) + c->sa * atan2(vz, hypot(vx, vy)), was = c->turn, mark = c->mark;
        if (c->goal > 0) {
          double f[8];
          hand_state(c, c->i, f);
          now = c->call[8]; mark = c->goal;
          for (int k = 0; k < 8; k++) now += c->call[k] * f[k];
        }
        c->turn = now;
        if ((t > c->soon && was < mark && mark <= now && now - was < 1 && vx > 2) || t > c->late) c->rel = t;
      }
      c->have_p0 = 1; mju_copy3(c->p0, p);
    }
    for (int k = 0; k < 7; k++) q[c->fing[k]] = t > c->rel + (k < 3 ? 0 : c->lag) ? c->open[k] : c->close[k];
    const mjtNum* r = d->qpos + c->root;
    double w = r[3], x = r[4], y = r[5], z = r[6], pit = 2 * (w * y - x * z), rol = 2 * (w * x + y * z);
    // where the pelvis is heading relative to the feet, from the leg angles; zero at the start
    const mjtNum *fa = d->xpos + 3 * c->foot_body[0], *fb = d->xpos + 3 * c->foot_body[1];
    double cx = r[0] - (fa[0] + fb[0]) / 2, cy = r[1] - (fa[1] + fb[1]) / 2;
    if (!c->i) { c->cx0 = cx; c->cy0 = cy; }
    cx += .25 * d->qvel[0] - c->cx0; cy += .25 * d->qvel[1] - c->cy0;
    for (int k = 0; k < 2 && !c->legs; k++) {
      q[c->pitch[k]] += c->bal[0] * pit + c->bal[1] * d->qvel[4] + c->bal[4] * cx;
      q[c->roll[k]] += c->bal[2] * rol + c->bal[3] * d->qvel[3] - c->bal[5] * cy;
      q[c->hip[k]] += c->bal[6] * pit + c->bal[7] * cx;
    }
    // a quarter of the step while the object leaves the hand, twice the step once it flies and only the legs matter
    int parts = t >= c->soon - .02 && !c->out ? 4 : 1;
    m->opt.timestep = dt * jump / parts;
    for (int k = 0; k < parts; k++) servo(c, m, d, q);
    m->opt.timestep = dt;
    if (d->warning[mjWARN_BADQACC].number || d->warning[mjWARN_BADQPOS].number || d->warning[mjWARN_BADQVEL].number) {
      c->broken = c->fall = 1; c->t_fall = t; return 0;
    }
    c->up = 1 - 2 * (r[4] * r[4] + r[5] * r[5]);
    if (c->i % check >= jump && (c->landed || d->qpos[c->oq + 2] >= .4)) continue;    // every step near the ground
    int ground = 0, held = 0, body = 0;
    for (int k = 0; k < d->ncon; k++) {
      int a = d->contact[k].geom[0], b = d->contact[k].geom[1], f = a == c->floor || b == c->floor, o = a == c->obj_geom || b == c->obj_geom;
      if (f && o) ground = 1; else if (o) held = 1; else if (f && !foot(c, m, a == c->floor ? b : a)) body = 1;
    }
    if (!c->out) {
      if (held || t < .2) { c->last_t = t; mju_copy3(c->last_p, d->qpos + c->oq); mju_copy3(c->last_v, d->qvel + c->ov); }
      else if (t - c->last_t > .03) c->out = 1;
    } else if (held && !c->landed) c->rehit = 1;
    if (ground && !c->landed) {
      c->landed = c->out = 1; c->t_land = t; mju_copy3(c->land, d->qpos + c->oq);
      const mjtNum* R = d->xmat + 9 * c->obj_body;
      for (int k = 0; k < 3; k++) c->axis[k] = R[3 * k + 2];
      if (c->javelin) mju_addToScl3(c->land, c->axis, c->axis[2] > 0 ? -c->half : c->half);   // the lower end marks
    }
    for (int k = 0; k < c->nfeet; k++) c->line = mju_max(c->line, d->geom_xpos[3 * c->feet[k]] + .005);
    if ((body || r[2] < .4 || c->up < .5) && !c->fall) { c->fall = 1; c->t_fall = t; }
    if (c->fall && c->landed) return 0;
  }
  return 1;
}
