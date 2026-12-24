/* bench/robo's world, kit/robo12late's faults, delays and score, and the walking body in one process. Numbers follow the Python world draw by
   draw, so a trial here can be laid beside the same trial in the kit. New telemetry formats are taken as read perfectly.
   mode 0: the real physics (Runge-Kutta, 2 x 1 ms). Cheaper ones for coarse search only: 1 Runge-Kutta 1 x 2 ms,
   2 implicitfast 2 x 1 ms, 3 implicitfast 1 x 2 ms, 4 Euler 2 x 1 ms. */
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <mujoco/mujoco.h>
#include "walk.h"

#define HZ 500
#define TICKS 20000

/* ---- Python's random.Random(int) ---- */
typedef struct { uint32_t s[624]; int i, has; double next; } Rng;
static void init1(Rng *r, uint32_t v) { r->s[0] = v; for (int i = 1; i < 624; i++) r->s[i] = 1812433253u * (r->s[i-1] ^ (r->s[i-1] >> 30)) + i; }
static void rng_seed(Rng *r, uint64_t v) {
  uint32_t key[2] = {(uint32_t)v, (uint32_t)(v >> 32)}; int n = key[1] ? 2 : 1, i = 1, j = 0;
  init1(r, 19650218u);
  for (int k = 624; k; k--) { r->s[i] = (r->s[i] ^ ((r->s[i-1] ^ (r->s[i-1] >> 30)) * 1664525u)) + key[j] + j; if (++i > 623) { r->s[0] = r->s[623]; i = 1; } if (++j >= n) j = 0; }
  for (int k = 623; k; k--) { r->s[i] = (r->s[i] ^ ((r->s[i-1] ^ (r->s[i-1] >> 30)) * 1566083941u)) - i; if (++i > 623) { r->s[0] = r->s[623]; i = 1; } }
  r->s[0] = 0x80000000u; r->i = 624; r->has = 0;
}
static uint32_t rng32(Rng *r) {
  if (r->i >= 624) {
    for (int k = 0; k < 624; k++) { uint32_t y = (r->s[k] & 0x80000000u) | (r->s[(k+1) % 624] & 0x7fffffffu); r->s[k] = r->s[(k+397) % 624] ^ (y >> 1) ^ (y & 1 ? 0x9908b0dfu : 0); }
    r->i = 0;
  }
  uint32_t y = r->s[r->i++]; y ^= y >> 11; y ^= (y << 7) & 0x9d2c5680u; y ^= (y << 15) & 0xefc60000u; return y ^ (y >> 18);
}
static double rnd(Rng *r) { uint32_t a = rng32(r) >> 5, b = rng32(r) >> 6; return (a * 67108864.0 + b) * (1.0 / 9007199254740992.0); }
static double gauss(Rng *r, double sd) {
  if (r->has) { r->has = 0; return r->next * sd; }
  double a = rnd(r) * (2 * M_PI), g = sqrt(-2.0 * log(1.0 - rnd(r)));
  r->next = sin(a) * g; r->has = 1; return cos(a) * g * sd;
}

/* ---- one trial, prepared by fast.py ---- */
typedef struct {
  int64_t seed; int family, nev; int ev_t[3], late;       /* late: age of the senses in ticks */
  double motor;                                            /* time constant of the motors in ms */
  double ev[3][4];              /* knee: leg gain; shove: fx fy; payload: mult; ice: fric; imu: roll pitch */
  double route[401][2];
} Trial;
typedef struct { double score, progress, uptime, falls, reached, effort, slide, skated, steps, lag; double fall_t[4]; } Result;    /* steps: touchdowns per upright second; lag: the delay the body believes it has, ms */
enum { KNEE, SHOVE, PAYLOAD, ICE, IMU, FIRMWARE };

/* ---- tilt.py ---- */
#define WINDOW 12
#define JUMP .03
typedef struct { double bias[2], tru[2], gyro[3], rec[WINDOW][2]; int on, n, fresh; } Tilt;
static void rates(double r, double p, double wx, double wy, double wz, double *o) { double sr = sin(r), cr = cos(r); o[0] = wx + tan(p) * (sr * wy + cr * wz); o[1] = cr * wy - sr * wz; }
static void tilt_fix(Tilt *t, State *s) {
  double seen[2] = {s->roll, s->pitch}, g[3] = {s->wx, s->wy, s->wz}, off[2], mean[2] = {0, 0};
  if (!t->on) { for (int i = 0; i < 2; i++) t->tru[i] = seen[i] - t->bias[i]; t->on = 1; }
  else { double o[2]; rates(t->tru[0], t->tru[1], (g[0] + t->gyro[0]) / 2, (g[1] + t->gyro[1]) / 2, (g[2] + t->gyro[2]) / 2, o); t->tru[0] += DT * o[0]; t->tru[1] += DT * o[1]; }
  memcpy(t->gyro, g, sizeof g);
  for (int i = 0; i < 2; i++) off[i] = seen[i] - t->bias[i] - t->tru[i];
  if (t->n == WINDOW) { memmove(t->rec, t->rec + 1, sizeof(double) * 2 * (WINDOW - 1)); t->n--; }
  memcpy(t->rec[t->n++], off, sizeof off);
  for (int k = 0; k < t->n; k++) for (int i = 0; i < 2; i++) mean[i] += t->rec[k][i];
  for (int i = 0; i < 2; i++) mean[i] /= t->n;
  if (t->n == WINDOW && (t->fresh || fmax(fabs(mean[0]), fabs(mean[1])) > JUMP)) {
    int from = t->fresh ? 0 : WINDOW - WINDOW / 3;
    for (int i = 0; i < 2; i++) { double a = 0; for (int k = from; k < WINDOW; k++) a += t->rec[k][i]; t->bias[i] += a / (WINDOW - from); }
    t->n = 0; t->fresh = !t->fresh;
  } else if (t->fresh) {}
  else if (fmax(fabs(off[0]), fabs(off[1])) < JUMP + .02) for (int i = 0; i < 2; i++) t->tru[i] += .002 * off[i];
  s->roll = t->tru[0]; s->pitch = t->tru[1];
}

static void euler(const double *q, double *r, double *p, double *y) {
  *r = atan2(2 * (q[0] * q[1] + q[2] * q[3]), 1 - 2 * (q[1] * q[1] + q[2] * q[2]));
  *p = asin(fmax(-1, fmin(1, 2 * (q[0] * q[2] - q[3] * q[1]))));
  *y = atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] * q[2] + q[3] * q[3]));
}
static void stand(const mjModel *m, mjData *d, Rng *n, double x, double y, double yaw) {
  static const double q0[12] = {0,0,-0.12,0.24,-0.12,0,0,0,-0.12,0.24,-0.12,0};
  mj_resetData(m, d);
  d->qpos[0] = x; d->qpos[1] = y; d->qpos[2] = .915; d->qpos[3] = cos(yaw / 2); d->qpos[4] = d->qpos[5] = 0; d->qpos[6] = sin(yaw / 2);
  for (int i = 0; i < 12; i++) d->qpos[7+i] = q0[i] + gauss(n, .008);
  mj_forward(m, d);
}

typedef struct { int floor, torso, foot[2]; double mass, fric; } Ids;
static double dist(const Trial *t, int wp, const mjData *d) { return hypot(t->route[wp][0] - d->qpos[0], t->route[wp][1] - d->qpos[1]); }

/* play.py's Slide: speed of the floor contacts along the floor, weighted by load, mean of the last half second under load */
#define HALF (HZ / 2)
#define SKATING .8
typedef struct { double last[HALF][2], load, sum, all_load, all_sum, now; int n, at; } Slide;
static double slide_tick(Slide *s, const mjModel *m, const mjData *d, const Ids *id, int *loaded) {
  double load = 0, total = 0; loaded[0] = loaded[1] = 0;
  for (int i = 0; i < d->ncon; i++) {
    const mjContact *c = d->contact + i; int g = c->geom[0] == id->floor ? c->geom[1] : c->geom[1] == id->floor ? c->geom[0] : -1; double f[6], v[6];
    if (g < 0) continue;
    mj_contactForce(m, d, i, f); if (f[0] <= 0) continue;
    mj_objectVelocity(m, d, mjOBJ_GEOM, g, v, 0);
    double x = c->pos[0] - d->geom_xpos[3*g], y = c->pos[1] - d->geom_xpos[3*g+1], z = c->pos[2] - d->geom_xpos[3*g+2];
    load += f[0]; total += f[0] * hypot(v[3] + v[1] * z - v[2] * y, v[4] + v[2] * x - v[0] * z);
    if (g == id->foot[0]) loaded[0] = 1; else if (g == id->foot[1]) loaded[1] = 1;
  }
  if (load > 0) {
    s->load += load; s->sum += total; s->all_load += load; s->all_sum += total;
    if (s->n == HALF) { s->load -= s->last[s->at][0]; s->sum -= s->last[s->at][1]; } else s->n++;
    s->last[s->at][0] = load; s->last[s->at][1] = total; s->at = (s->at + 1) % HALF; s->now = s->sum / s->load;
  }
  return s->now;
}
static void slide_restart(Slide *s) { s->n = s->at = 0; s->load = s->sum = s->now = 0; }

/* trace: per 50 ticks, x y z roll pitch yaw vx vy heading ease family-time-tick (12 numbers), or NULL */
static void episode(mjModel *m, mjData *d, const Ids *id, const Trial *t, const double *p, int sub, int ticks, int maxfalls, Result *R, double *trace) {
  Rng n; rng_seed(&n, (uint64_t)t->seed * 104729 + 11);
  m->body_mass[id->torso] = id->mass; m->geom_friction[3 * id->floor] = m->geom_friction[3 * id->foot[0]] = m->geom_friction[3 * id->foot[1]] = id->fric;
  Walk b; walk_init(&b, p);
  State old[16]; int lying[16]; double torque[12] = {0}, share = t->motor > 0 ? 1 - exp(-2 / t->motor) : 1;
  Tilt tilt; memset(&tilt, 0, sizeof tilt);
  double gain[12], bias[2] = {0, 0}, push[2] = {0, 0}, u[12], progress = 0, energy = 0; long up = 0, push_until = -1, down = -1;
  int wp = 1, ev = 0, on = 0, loaded[2], lifted[2] = {0, 0}; memset(R, 0, sizeof *R);
  Slide sl; memset(&sl, 0, sizeof sl);
  for (int i = 0; i < 12; i++) gain[i] = 1;
  stand(m, d, &n, 0, 0, 0);
  double prev = dist(t, wp, d);
  for (long k = 0; k < ticks; k++) {
    if (maxfalls && R->falls >= maxfalls) break;               /* search only: a hopeless trial ends, and what is left earns nothing */
    State s; double roll, pitch, yaw;
    euler(d->qpos + 3, &roll, &pitch, &yaw);
    s.roll = r5(roll + (bias[0] + gauss(&n, .004))); s.pitch = r5(pitch + (bias[1] + gauss(&n, .004))); s.yaw = r5(yaw + gauss(&n, .004));
    for (int i = 0; i < 12; i++) s.q[i] = r5(d->qpos[7+i] + gauss(&n, .003));
    for (int i = 0; i < 12; i++) s.dq[i] = r5(d->qvel[6+i] + gauss(&n, .015));
    s.x = r5(d->qpos[0] + gauss(&n, .002)); s.y = r5(d->qpos[1] + gauss(&n, .002)); s.z = r5(d->qpos[2] + gauss(&n, .002));
    s.vx = r5(d->qvel[0] + gauss(&n, .008)); s.vy = r5(d->qvel[1] + gauss(&n, .008)); gauss(&n, .008);
    s.wx = r5(d->qvel[3] + gauss(&n, .015)); s.wy = r5(d->qvel[4] + gauss(&n, .015)); s.wz = r5(d->qvel[5] + gauss(&n, .015));
    s.c[0] = s.c[1] = 0;
    for (int i = 0; i < d->ncon; i++) { int a = d->contact[i].geom[0], c = d->contact[i].geom[1], o = a == id->floor ? c : c == id->floor ? a : -1; if (o == id->foot[0]) s.c[0] = 1; else if (o == id->foot[1]) s.c[1] = 1; }
    s.goal[0] = t->route[wp][0]; s.goal[1] = t->route[wp][1];
    old[k % 16] = s; lying[k % 16] = down >= 0;
    long then = k > t->late ? k - t->late : 0; s = old[then % 16];
    if (lying[then % 16]) { memset(u, 0, sizeof u); walk_rest(&b); tilt.on = tilt.n = 0; if (on) { on = 0; if (b.ticks < 1500) b.first ^= 1; } }
    else { tilt_fix(&tilt, &s); if (!on) { walk_start(&b, &s); on = 1; } walk_act(&b, &s, u); }
    if (trace && k % 50 == 0) { double *o = trace + k / 50 * 12; o[0] = d->qpos[0]; o[1] = d->qpos[1]; o[2] = d->qpos[2]; o[3] = roll; o[4] = pitch; o[5] = yaw; o[6] = d->qvel[0]; o[7] = d->qvel[1]; o[8] = b.heading; o[9] = b.ear.lag; o[10] = down >= 0; o[11] = wp; }

    while (ev < t->nev && t->ev_t[ev] <= k) {
      const double *e = t->ev[ev++];
      if (t->family == SHOVE) { push[0] = e[0]; push[1] = e[1]; push_until = k + 60; }
      else if (t->family == KNEE) gain[(int)e[0] * 6 + 3] = e[1];
      else if (t->family == PAYLOAD) m->body_mass[id->torso] = id->mass * fmax(1, e[0]);
      else if (t->family == ICE) m->geom_friction[3 * id->floor] = m->geom_friction[3 * id->foot[0]] = m->geom_friction[3 * id->foot[1]] = fmin(id->fric, e[0]);
      else if (t->family == IMU) { bias[0] = e[0]; bias[1] = e[1]; }
    }
    for (int i = 0; i < 12; i++) torque[i] += share * (u[i] - torque[i]);
    double *f = d->xfrc_applied + 6 * id->torso;
    if (down >= 0) {
      if (k >= down) { euler(d->qpos + 3, &roll, &pitch, &yaw); stand(m, d, &n, d->qpos[0], d->qpos[1], yaw); memset(torque, 0, sizeof torque); down = -1; prev = dist(t, wp, d); }
      else if (!maxfalls) { memset(d->ctrl, 0, 12 * sizeof(double)); f[0] = f[1] = f[2] = 0; for (int i = 0; i < sub; i++) mj_step(m, d); }
    } else {
      for (int i = 0; i < 12; i++) { d->ctrl[i] = lim(torque[i] * gain[i], 1); energy += torque[i] * torque[i] / 12; }
      int hit = k < push_until; f[0] = hit ? push[0] : 0; f[1] = hit ? push[1] : 0; f[2] = 0;
      for (int i = 0; i < sub; i++) mj_step(m, d);
      euler(d->qpos + 3, &roll, &pitch, &yaw);
      if (!(d->qpos[2] >= .52) || !(fabs(roll) <= 1.05) || !(fabs(pitch) <= 1.05)) { if (R->falls < 4) R->fall_t[(int)R->falls] = k / (double)HZ; R->falls++; down = k + 2 * HZ; slide_restart(&sl); memset(torque, 0, sizeof torque); }
      else { up++; double g = dist(t, wp, d); double went = prev - g; progress += went; if (g < 1) { wp++; g = dist(t, wp, d); } prev = g;
        if (slide_tick(&sl, m, d, id, loaded) > SKATING) R->skated += fmax(0, went);
        for (int i = 0; i < 2; i++) { if (loaded[i]) { if (lifted[i] >= 10) R->steps++; lifted[i] = 0; } else lifted[i]++; }      /* off the floor for 20 ms or more, then on it */
}
    }
  }
  R->progress = progress; R->uptime = up / (double)ticks; R->reached = wp - 1; R->effort = energy / fmax(1, up); R->slide = sl.all_sum / fmax(1, sl.all_load); R->steps /= fmax(1, up) / HZ;
  R->lag = b.ear.lag;
  R->score = R->uptime * fmin(1, fmax(0, (progress - R->skated) / (2.5 * ticks / HZ)));
}

/* ---- many trials on many threads ---- */
typedef struct { const mjModel *m; int n, sub, ticks, maxfalls; const Trial *t; const int *ti; const double *p; const int *pi; Result *r; double *trace; int next; Ids id; } Job;
static void *work(void *a) {
  Job *j = a; mjModel *m = mj_copyModel(NULL, j->m); mjData *d = mj_makeData(m);
  for (int i; (i = __sync_fetch_and_add(&j->next, 1)) < j->n;) episode(m, d, &j->id, j->t + j->ti[i], j->p + (long)NP * j->pi[i], j->sub, j->ticks, j->maxfalls, j->r + i, j->trace ? j->trace + (long)i * (TICKS / 50) * 12 : NULL);
  mj_deleteData(d); mj_deleteModel(m); return NULL;
}
int fast_np(void) { return NP; }
void fast_p0(double *p) { memcpy(p, WALK_P0, sizeof WALK_P0); }
void *fast_load(const char *xml, int mode) {
  char err[500]; mjModel *m = mj_loadXML(xml, NULL, err, sizeof err);
  if (m && mode >= 2) m->opt.integrator = mode == 4 ? mjINT_EULER : mjINT_IMPLICITFAST;
  if (m && (mode == 1 || mode == 3)) m->opt.timestep = .002;
  return m;
}
/* maxfalls > 0 is for searching: it skips the physics of lying down and stops after that many falls.
   run n trials: trial number ti[i] with parameters number pi[i] */
void fast_run(const mjModel *m, int mode, int ticks, int maxfalls, int n, const Trial *t, const int *ti, const double *p, const int *pi, Result *r, double *trace, int threads) {
  Job j = {m, n, mode == 1 || mode == 3 ? 1 : 2, ticks, maxfalls, t, ti, p, pi, r, trace, 0};
  j.id.floor = mj_name2id(m, mjOBJ_GEOM, "floor"); j.id.torso = mj_name2id(m, mjOBJ_BODY, "torso");
  j.id.foot[0] = mj_name2id(m, mjOBJ_GEOM, "l_foot_geom"); j.id.foot[1] = mj_name2id(m, mjOBJ_GEOM, "r_foot_geom");
  j.id.mass = m->body_mass[j.id.torso]; j.id.fric = m->geom_friction[3 * j.id.floor];
  pthread_t th[64]; if (threads > 64) threads = 64;
  for (int i = 0; i < threads; i++) pthread_create(th + i, NULL, work, &j);
  for (int i = 0; i < threads; i++) pthread_join(th[i], NULL);
}
