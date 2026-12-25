/* bench/robo's world, kit/robo12rough's ground, faults, delays and score, and the walking body in one process. Numbers follow the Python world draw by
   draw, so a trial here can be laid beside the same trial in the kit, new telemetry formats included.
   mode 0: the real physics (Runge-Kutta, 2 x 1 ms). Cheaper ones for coarse search only: 1 Runge-Kutta 1 x 2 ms,
   2 implicitfast 2 x 1 ms, 3 implicitfast 1 x 2 ms. 4 and more: the quick contact below, which knows only soles: 4 Runge-Kutta 2 x 1 ms, 5 Runge-Kutta 1 x 2 ms,
   6 implicitfast 2 x 1 ms, 7 implicitfast 1 x 2 ms. */
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <time.h>
#include <mujoco/mujoco.h>
#include "think.h"

#define HZ 500
#define TICKS 20000
#define PACE 3.5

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
  int64_t seed; int family, nev, ev_t[6], ev_kind[6];
  double motor;                                            /* time constant of the motors in ms */
  double ev[6][8];              /* knee: leg gain; shove: fx fy; payload: mult; ice: fric; imu: roll pitch; firmware: version; bag: mass, centre 3, inertia 3; dry: joint, Nm */
  double route[401][2];
  const mjModel *model;         /* with this trial's floor; NULL for the level plane */
  const double *z; int nx, ny; double low[2];              /* heights of that floor, one row per y */
  signed char age[TICKS];       /* ticks between a sight and the tick that hears of it */
} Trial;
typedef struct { double score, progress, uptime, falls, reached, effort, slide, skated, steps, slowest; double fall_t[4]; } Result;    /* steps: touchdowns per upright second; slowest: the slowest tick of the body, ms */
enum { KNEE, SHOVE, PAYLOAD, ICE, IMU, FIRMWARE, BAG, DRY };
#define CELL .08
static double ground(const Trial *t, double x, double y) {
  if (!t->z) return 0;
  double i = fmin(fmax((x - t->low[0]) / CELL, 0), t->nx - 1.001), j = fmin(fmax((y - t->low[1]) / CELL, 0), t->ny - 1.001);
  int a = (int)i, b = (int)j; i -= a; j -= b; const double *p = t->z + (long)b * t->nx + a, *q = p + t->nx;
  return (p[0] * (1 - i) + p[1] * i) * (1 - j) + (q[0] * (1 - i) + q[1] * i) * j;
}

static double capped(double v, double a) { return v > a ? a : v < -a ? -a : v; }
static double r5(double v) { return rint(v * 1e5) / 1e5; }
static double seen(double v, int degrees) { return degrees ? rint(v * (180 / M_PI) * 1e3) / 1e3 * RAD : r5(v); }      /* the third format sends degrees with three digits */

static void euler(const double *q, double *r, double *p, double *y) {
  *r = atan2(2 * (q[0] * q[1] + q[2] * q[3]), 1 - 2 * (q[1] * q[1] + q[2] * q[2]));
  *p = asin(fmax(-1, fmin(1, 2 * (q[0] * q[2] - q[3] * q[1]))));
  *y = atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] * q[2] + q[3] * q[3]));
}
static double stand(const Trial *t, const mjModel *m, mjData *d, Rng *n, double x, double y, double yaw) {
  static const double q0[12] = {0,0,-0.12,0.24,-0.12,0,0,0,-0.12,0.24,-0.12,0};
  mj_resetData(m, d);
  d->qpos[0] = x; d->qpos[1] = y; d->qpos[2] = .915; d->qpos[3] = cos(yaw / 2); d->qpos[4] = d->qpos[5] = 0; d->qpos[6] = sin(yaw / 2);
  for (int i = 0; i < 12; i++) d->qpos[7+i] = q0[i] + gauss(n, .008);
  mj_forward(m, d);
  if (!t->z) return 0;
  double c = cos(yaw), s = sin(yaw), top = -1e9;              /* no foot may start inside the floor */
  for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) { static const double A[4] = {-.1, 0, .1, .2}, B[4] = {-.17, -.1, .1, .17}; top = fmax(top, ground(t, x + c * A[i] - s * B[j], y + s * A[i] + c * B[j])); }
  d->qpos[2] += top; mj_forward(m, d); return top;
}

typedef struct { int floor, torso, foot[2]; double mass, fric; } Ids;
static double dist(const Trial *t, int wp, const mjData *d) { return hypot(t->route[wp][0] - d->qpos[0], t->route[wp][1] - d->qpos[1]); }

/* play.py's Slide: speed of the floor contacts along the floor, weighted by load, mean of the last half second under load */
#define HALF_S (HZ / 2)
#define SKATING .8
typedef struct { double last[HALF_S][2], load, sum, all_load, all_sum, now; int n, at; } Slide;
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
    if (s->n == HALF_S) { s->load -= s->last[s->at][0]; s->sum -= s->last[s->at][1]; } else s->n++;
    s->last[s->at][0] = load; s->last[s->at][1] = total; s->at = (s->at + 1) % HALF_S; s->now = s->sum / s->load;
  }
  return s->now;
}
static void slide_restart(Slide *s) { s->n = s->at = 0; s->load = s->sum = s->now = 0; }

/* trace: per 50 ticks, x y z roll pitch yaw vx vy heading ease family-time-tick (12 numbers), or NULL */
static void episode(mjModel *m, mjData *d, const Ids *id, const Trial *t, const double *p, int sub, int ticks, int maxfalls, Result *R, double *trace) {
  Rng n; rng_seed(&n, (uint64_t)t->seed * 104729 + 11);
  m->body_mass[id->torso] = id->mass; m->geom_friction[3 * id->floor] = m->geom_friction[3 * id->foot[0]] = m->geom_friction[3 * id->foot[1]] = id->fric;
  Think b; think_init(&b, p); if (p[MEASURE] == 2) { b.p[AGE] = t->age[TICKS / 2]; b.p[TAU] = t->motor; }       /* 2: told the truth, for tests only */ int degrees = 0;
  State old[64]; int lying[64]; double torque[12] = {0}, share = t->motor > 0 ? 1 - exp(-2 / t->motor) : 1;
  double gain[12], bias[2] = {0, 0}, push[2] = {0, 0}, u[12], progress = 0, energy = 0; long up = 0, push_until = -1, down = -1;
  int wp = 1, ev = 0, loaded[2], lifted[2] = {0, 0}; memset(R, 0, sizeof *R);
  Slide sl; memset(&sl, 0, sizeof sl);
  for (int i = 0; i < 12; i++) gain[i] = 1;
  if (t->z) for (int i = 0; i < 12; i++) gauss(&n, .008);          /* the kit stands it up once before it builds the floor */
  double origin = stand(t, m, d, &n, 0, 0, 0);
  double prev = dist(t, wp, d);
  for (long k = 0; k < ticks; k++) {
    if (maxfalls && R->falls >= maxfalls) break;               /* search only: a hopeless trial ends, and what is left earns nothing */
    State s; double roll, pitch, yaw;
    euler(d->qpos + 3, &roll, &pitch, &yaw);
    s.roll = seen(roll + (bias[0] + gauss(&n, .004)), degrees); s.pitch = seen(pitch + (bias[1] + gauss(&n, .004)), degrees); s.yaw = seen(yaw + gauss(&n, .004), degrees);
    for (int i = 0; i < 12; i++) s.q[i] = seen(d->qpos[7+i] + gauss(&n, .003), degrees);
    for (int i = 0; i < 12; i++) s.dq[i] = seen(d->qvel[6+i] + gauss(&n, .015), degrees);
    s.x = r5(d->qpos[0] + gauss(&n, .002)); s.y = r5(d->qpos[1] + gauss(&n, .002)); s.z = r5(d->qpos[2] + gauss(&n, .002));
    s.vx = r5(d->qvel[0] + gauss(&n, .008)); s.vy = r5(d->qvel[1] + gauss(&n, .008)); s.vz = r5(d->qvel[2] + gauss(&n, .008));
    s.wx = seen(d->qvel[3] + gauss(&n, .015), degrees); s.wy = seen(d->qvel[4] + gauss(&n, .015), degrees); s.wz = seen(d->qvel[5] + gauss(&n, .015), degrees);
    s.c[0] = s.c[1] = 0; double touched = 1e9;
    for (int i = 0; i < d->ncon; i++) { int a = d->contact[i].geom[0], c = d->contact[i].geom[1], o = a == id->floor ? c : c == id->floor ? a : -1; if (o == id->foot[0]) s.c[0] = 1; else if (o == id->foot[1]) s.c[1] = 1; else continue; touched = fmin(touched, d->contact[i].pos[2]); }
    if (t->z) { if (touched < 1e8 && down < 0) origin = touched; s.z = r5(s.z - origin); }        /* heights are told from where a foot last touched the floor */
    s.goal[0] = t->route[wp][0]; s.goal[1] = t->route[wp][1];
    old[k % 64] = s; lying[k % 64] = down >= 0;
    long then = k > t->age[k] ? k - t->age[k] : 0; s = old[then % 64]; s.age = k - then;
    if (lying[then % 64]) { memset(u, 0, sizeof u); think_rest(&b); } else {
      struct timespec t0, t1; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t0); think_act(&b, &s, u); clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t1);
      R->slowest = fmax(R->slowest, (t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) * 1e-6);
    }
    if (trace && k % 50 == 0) { double *o = trace + k / 50 * 12; o[0] = d->qpos[0]; o[1] = d->qpos[1]; o[2] = d->qpos[2]; o[3] = roll; o[4] = pitch; o[5] = yaw; o[6] = d->qvel[0]; o[7] = d->qvel[1]; o[8] = b.hill[0]; o[9] = b.hill[1]; o[10] = down >= 0; o[11] = wp; }

    while (ev < t->nev && t->ev_t[ev] <= k) {
      int kind = t->ev_kind[ev]; const double *e = t->ev[ev++];
      if (kind == SHOVE) { push[0] = e[0]; push[1] = e[1]; push_until = k + 60; }
      else if (kind == KNEE) gain[(int)e[0] * 6 + 3] = e[1];
      else if (kind == PAYLOAD) m->body_mass[id->torso] = id->mass * fmax(1, e[0]);
      else if (kind == ICE) m->geom_friction[3 * id->floor] = m->geom_friction[3 * id->foot[0]] = m->geom_friction[3 * id->foot[1]] = fmin(id->fric, e[0]);       /* the larger of the two sides counts */
      else if (kind == FIRMWARE) degrees = e[0] == 3;
      else if (kind == IMU) { bias[0] = e[0]; bias[1] = e[1]; }
      else if (kind == BAG) { m->body_mass[id->torso] = e[0]; memcpy(m->body_ipos + 3 * id->torso, e + 1, 24); memcpy(m->body_inertia + 3 * id->torso, e + 4, 24); m->body_sameframe[id->torso] = 0; }
      else if (kind == DRY) m->dof_frictionloss[6 + (int)e[0]] = e[1];
    }
    for (int i = 0; i < 12; i++) torque[i] += share * (u[i] - torque[i]);
    double *f = d->xfrc_applied + 6 * id->torso;
    if (down >= 0) {
      if (k >= down) { euler(d->qpos + 3, &roll, &pitch, &yaw); origin = stand(t, m, d, &n, d->qpos[0], d->qpos[1], yaw); memset(torque, 0, sizeof torque); down = -1; prev = dist(t, wp, d); }
      else if (!maxfalls) { memset(d->ctrl, 0, 12 * sizeof(double)); f[0] = f[1] = f[2] = 0; for (int i = 0; i < sub; i++) mj_step(m, d); }
    } else {
      for (int i = 0; i < 12; i++) { d->ctrl[i] = capped(torque[i] * gain[i], 1); energy += torque[i] * torque[i] / 12; }
      int hit = k < push_until; f[0] = hit ? push[0] : 0; f[1] = hit ? push[1] : 0; f[2] = 0;
      for (int i = 0; i < sub; i++) mj_step(m, d);
      euler(d->qpos + 3, &roll, &pitch, &yaw);
      if (!(d->qpos[2] - ground(t, d->qpos[0], d->qpos[1]) >= .52) || !(fabs(roll) <= 1.05) || !(fabs(pitch) <= 1.05)) { if (R->falls < 4) R->fall_t[(int)R->falls] = k / (double)HZ; R->falls++; down = k + 2 * HZ; slide_restart(&sl); memset(torque, 0, sizeof torque); }
      else { up++; double g = dist(t, wp, d); double went = prev - g; progress += went; if (g < 1) { wp++; g = dist(t, wp, d); } prev = g;
        if (slide_tick(&sl, m, d, id, loaded) > SKATING) R->skated += fmax(0, went);
        for (int i = 0; i < 2; i++) { if (loaded[i]) { if (lifted[i] >= 10) R->steps++; lifted[i] = 0; } else lifted[i]++; }      /* off the floor for 20 ms or more, then on it */
}
    }
  }
  R->progress = progress; R->uptime = up / (double)ticks; R->reached = wp - 1; R->effort = energy / fmax(1, up); R->slide = sl.all_sum / fmax(1, sl.all_load); R->steps /= fmax(1, up) / HZ;
  R->score = R->uptime * fmin(1, fmax(0, (progress - R->skated) / (PACE * ticks / HZ)));
}

/* ---- a quick contact for searching: the sole against the field at twelve points, instead of a solver call for every triangle ---- */
static double field(const mjModel *m, int id, double x, double y, double *nx, double *ny) {
  int nr = m->hfield_nrow[id], nc = m->hfield_ncol[id]; const mjtNum *size = m->hfield_size + 4 * id; const float *p = m->hfield_data + m->hfield_adr[id];
  double dx = 2 * size[0] / (nc - 1), dy = 2 * size[1] / (nr - 1), i = fmin(fmax((x + size[0]) / dx, 0), nc - 1.001), j = fmin(fmax((y + size[1]) / dy, 0), nr - 1.001);
  int a = (int)i, b = (int)j; i -= a; j -= b; p += (long)b * nc + a; double h0 = p[0], h1 = p[1], h2 = p[nc], h3 = p[nc + 1];
  *nx = -size[2] * ((h1 - h0) * (1 - j) + (h3 - h2) * j) / dx; *ny = -size[2] * ((h2 - h0) * (1 - i) + (h3 - h1) * i) / dy;
  return size[2] * ((h0 * (1 - i) + h1 * i) * (1 - j) + (h2 * (1 - i) + h3 * i) * j);
}
static int quick(const mjModel *m, mjData *d, mjPreContact *con, int g1, int g2, mjtNum margin) {
  const mjtNum *o = d->geom_xpos + 3 * g1, *c = d->geom_xpos + 3 * g2, *R_ = d->geom_xmat + 9 * g2, *s = m->geom_size + 3 * g2; int n = 0; double corner[4];
  static const double U[12] = {-1, 1, -1, 1, -.33, .33, -.33, .33, -1, -.33, .33, 1}, V[12] = {-1, -1, 1, 1, -1, -1, 1, 1, 0, 0, 0, 0};
  double side = R_[8] > 0 ? -1 : 1;
  for (int k = 0; k < 12; k++) {
    double l[3] = {U[k] * s[0], V[k] * s[1], side * s[2]}, p[3], a, b;
    for (int i = 0; i < 3; i++) p[i] = c[i] + R_[3*i] * l[0] + R_[3*i+1] * l[1] + R_[3*i+2] * l[2];
    double h = o[2] + field(m, m->geom_dataid[g1], p[0] - o[0], p[1] - o[1], &a, &b), nz = 1 / sqrt(1 + a * a + b * b), far = (p[2] - h) * nz;
    if (k < 4) corner[k] = far;
    else { double u = (U[k] + 1) / 2, v = (V[k] + 1) / 2; if (far > (corner[0] * (1 - u) + corner[1] * u) * (1 - v) + (corner[2] * (1 - u) + corner[3] * u) * v - .001) continue; }      /* the ground bulges here */
    if (far > margin) continue;
    con[n].dist = far; double N[3] = {a * nz, b * nz, nz};
    for (int i = 0; i < 3; i++) { con[n].pos[i] = p[i] - N[i] * far / 2; con[n].normal[i] = N[i]; con[n].tangent[i] = 0; }
    n++;
  }
  return n;
}
static int nothing(const mjModel *m, mjData *d, mjPreContact *con, int g1, int g2, mjtNum margin) { return 0; }

/* ---- many trials on many threads ---- */
typedef struct { const mjModel *m; int n, sub, ticks, maxfalls; const Trial *t; const int *ti; const double *p; const int *pi; Result *r; double *trace; int next; Ids id; } Job;
static void *work(void *a) {
  Job *j = a; mjModel *m = NULL; mjData *d = NULL; int had = -1;
  for (int i; (i = __sync_fetch_and_add(&j->next, 1)) < j->n;) {
    const Trial *t = j->t + j->ti[i];
    if (had != j->ti[i]) {                                    /* every trial has a floor of its own, and troubles change the model */
      const mjModel *from = t->model ? t->model : j->m;
      if (m) mj_deleteModel(m);
      m = mj_copyModel(NULL, from);
      m->opt.integrator = j->m->opt.integrator; m->opt.timestep = j->m->opt.timestep;
      if (d) mj_deleteData(d);
      d = mj_makeData(m); had = j->ti[i];
    }
    const mjModel *from = t->model ? t->model : j->m; int b = j->id.torso;
    memcpy(m->body_ipos + 3 * b, from->body_ipos + 3 * b, 3 * sizeof(mjtNum)); memcpy(m->body_inertia + 3 * b, from->body_inertia + 3 * b, 3 * sizeof(mjtNum)); m->body_sameframe[b] = from->body_sameframe[b];
    memcpy(m->dof_frictionloss, from->dof_frictionloss, m->nv * sizeof(mjtNum));
    episode(m, d, &j->id, t, j->p + (long)NP * j->pi[i], j->sub, j->ticks, j->maxfalls, j->r + i, j->trace ? j->trace + (long)i * (TICKS / 50) * 12 : NULL);
  }
  if (d) mj_deleteData(d);
  if (m) mj_deleteModel(m);
  return NULL;
}
int fast_np(void) { return NP; }
void fast_p0(double *p, double *step) { memcpy(p, THINK0, sizeof THINK0); memcpy(step, THINK_STEP, sizeof THINK_STEP); }
const char *fast_name(int i) { return THINK_NAME[i]; }
void *fast_load(const char *xml, int mode) {
  char err[500]; mjModel *m = mj_loadXML(xml, NULL, err, sizeof err);
  if (m && mode % 4 >= 2) m->opt.integrator = mjINT_IMPLICITFAST;
  if (m && mode % 2) m->opt.timestep = .002;
  return m;
}
/* maxfalls > 0 is for searching: it skips the physics of lying down and stops after that many falls.
   run n trials: trial number ti[i] with parameters number pi[i] */
void fast_run(const mjModel *m, int mode, int ticks, int maxfalls, int n, const Trial *t, const int *ti, const double *p, const int *pi, Result *r, double *trace, int threads) {
  Job j = {m, n, mode % 2 ? 1 : 2, ticks, maxfalls, t, ti, p, pi, r, trace, 0};
  j.id.floor = mj_name2id(m, mjOBJ_GEOM, "floor"); j.id.torso = mj_name2id(m, mjOBJ_BODY, "torso");
  j.id.foot[0] = mj_name2id(m, mjOBJ_GEOM, "l_foot_geom"); j.id.foot[1] = mj_name2id(m, mjOBJ_GEOM, "r_foot_geom");
  j.id.mass = m->body_mass[j.id.torso]; j.id.fric = m->geom_friction[3 * j.id.floor];
  mjfCollision kept[mjNGEOMTYPES]; memcpy(kept, mjCOLLISIONFUNC[mjGEOM_HFIELD], sizeof kept);
  if (mode >= 4) for (int g = 0; g < mjNGEOMTYPES; g++) mjCOLLISIONFUNC[mjGEOM_HFIELD][g] = g == mjGEOM_BOX ? quick : nothing;
  pthread_t th[64]; if (threads > 64) threads = 64;
  for (int i = 0; i < threads; i++) pthread_create(th + i, NULL, work, &j);
  for (int i = 0; i < threads; i++) pthread_join(th[i], NULL);
  memcpy(mjCOLLISIONFUNC[mjGEOM_HFIELD], kept, sizeof kept);
}
