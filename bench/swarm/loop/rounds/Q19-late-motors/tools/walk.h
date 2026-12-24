/* The walking body after its senses: steering and gait in one place. The fast loop and the real body compile this same file. */
#include <math.h>
#include <string.h>

#define NG 48                   /* numbers of the reference gait (WALK_P) */
#define KN 5                    /* knots of the torque-over-phase tables */
enum { TURN = NG, EASE, EASE_TURN, OFF0, SETTLE, BRAKE, SPEEDUP,     /* steering */
       LEAN, SWYAW, STYAW, LEAD,                                     /* turning */
       TAB, SLOPE = TAB + 6 * KN,                                    /* torque tables; change of each gait number at full turn */
       LATER = SLOPE + NG,                                           /* change of each gait number, and of EASE, per 10 ms of measured delay above 10 */
       AGE = LATER + NG + 1, TAU, AHEAD, FORCE, KSW, KST = KSW + 6, BP = KST + 6, BR, MEASURE,           /* the predictor */
       ESCAPE, NP };                                                 /* seconds to walk straight after a full turn that got nowhere */

#define DT .002
typedef struct { double x, y, z, vx, vy, roll, pitch, yaw, wx, wy, wz, q[12], dq[12], goal[2]; int c[2]; } State;

/* What the body believes about its own delays. The ankle of a lifted foot is a plant it knows: its speed changes in step with the
   torque. Each guess (age of the senses, time constant of the motors) says which command made which change; the best fit wins. */
#define AGES 9
#define TAUS 9
#define RING 32
typedef struct { double m[TAUS][RING][4], xx[AGES][TAUS], xy[AGES][TAUS], yy[AGES][TAUS], v[4], tau, age, lag; int c[2]; long n, t; } Ear;
static const double TAUGRID[TAUS] = {.01, 1.5, 3, 4.5, 6, 7.5, 9, 12, 16};     /* ms */
static const int ANKLE[4] = {4, 5, 10, 11};
#define TICK_MS 2.

typedef struct {
  Ear ear; double um[RING][12], ulast[12]; long clock;
  long straight; int escapes;
  double p[NP], w[NG], heading, lx, ly, ax, ay, ease, turn, gx, gy, nearest, turned, vf, lf, xtd, ytd;
  long ticks, tp; int sw, first, walking;
} Walk;

static const double WALK_P0[NP] = {132.701,0.0672,0.1073,0.8685,0.1854,1.1288,0.3357,0.4478,0.0841,0,-0.0265,5.5919,0.6602,4.2889,1.3884,
  0.361,9.1785,0.3448,15.4926,0.2,3.8163,0.05,150,2,0.572,0,0.5519,0.3725,0.2,0.8008,3.9708,1,0.0551,0,0.126,-0.0802,15.8279,0.864,
  0,0,0,0,0,0,0,0,0,0, .8,.2,.4,.5,400,.5,.1};

static double lim(double v, double a) { return v > a ? a : v < -a ? -a : v; }
static double wrap(double a) { a = fmod(a + M_PI, 2 * M_PI); return (a < 0 ? a + 2 * M_PI : a) - M_PI; }
static double r5(double v) { return rint(v * 1e5) / 1e5; }
static double knot(const double *t, double ph) { double a = ph * (KN - 1); int i = (int)a; if (i > KN - 2) i = KN - 2; a -= i; return t[i] * (1 - a) + t[i + 1] * a; }

/* Before acting: compare what was just seen with what every guess expected. */
static void ear_hear(Ear *e, const State *s) {
  static const double gear[4] = {110, 80, 110, 80};
  for (int j = 0; j < 4 && e->t > AGES + 1; j++) {
    int leg = j / 2; if (s->c[leg] || e->c[leg] || fabs(s->q[ANKLE[j]]) > (j % 2 ? .40 : .74)) continue;     /* loaded, or against its stop */
    double y = s->dq[ANKLE[j]] - e->v[j] + DT * 21 * e->v[j];                    /* 21 = damping over inertia of a bare foot and its motor */
    for (int a = 0; a < AGES; a++) for (int k = 0; k < TAUS; k++) {
      double x = DT * gear[j] * e->m[k][(e->t - a - 1) % RING][j];
      e->xx[a][k] += x * x; e->xy[a][k] += x * y; e->yy[a][k] += y * y;
    }
    e->n++;
  }
  for (int j = 0; j < 4; j++) e->v[j] = s->dq[ANKLE[j]];
  e->c[0] = s->c[0]; e->c[1] = s->c[1];
  if (e->n >= 200 && e->n % 16 < 2) {
    double best = 1e300; int ba = 0, bk = 0;
    for (int a = 0; a < AGES; a++) for (int k = 0; k < TAUS; k++) {
      double r = e->yy[a][k] - e->xy[a][k] * e->xy[a][k] / (e->xx[a][k] + 1e-9);
      if (e->xy[a][k] > 0 && r < best) { best = r; ba = a; bk = k; }
    }
    e->age = ba; e->tau = TAUGRID[bk];
  }
  e->lag += .01 * (e->age * TICK_MS + e->tau - e->lag);
}
/* After acting: what every guess says the motors now do. off: the motors are cut. */
static void ear_speak(Ear *e, const double *u, int off) {
  for (int k = 0; k < TAUS; k++) {
    double h = 1 - exp(-TICK_MS / TAUGRID[k]), *now = e->m[k][e->t % RING], *was = e->m[k][(e->t + RING - 1) % RING];
    for (int j = 0; j < 4; j++) now[j] = off ? 0 : was[j] + h * (u[ANKLE[j]] - was[j]);
  }
  e->t++;
}
static void walk_init(Walk *b, const double *p) { memset(b, 0, sizeof *b); memcpy(b->p, p, sizeof b->p); b->ear.age = 2.5; b->ear.tau = 5; b->ear.lag = 10; }

/* Where everything will be when the next command lands: from the last sight, forward through the commands that are already under way. */
static void foresee(const Walk *b, State *s, double age, double tau) {
  static const double gear[6] = {90, 140, 180, 180, 110, 80};
  static const double inv[6][6] = {{6.5, -.4, 0, 0, 0, .3}, {-.4, .8, 0, 0, 0, -.2}, {0, 0, 1, -1.35, -.15, 0}, {0, 0, -1.35, 4.1, -.25, 0},
                                   {0, 0, -.15, -.25, 11.4, 0}, {.3, -.2, 0, 0, 0, 12.1}};      /* 1/(kg m2): a free leg, knee bent by about 1 rad */
  const double *P = b->p; double h = 1 - exp(-TICK_MS / fmax(.01, tau)), m[12], total = age + fmax(0, P[AHEAD]) * tau / TICK_MS;
  int back = (int)ceil(age), st = 1 - b->sw; double lead = back - age;                 /* a part of a tick counts in part */
  if (total > 20) total = 20;
  memcpy(m, b->um[(b->clock + RING - 1) % RING], sizeof m);
  for (double done = 0; done < total - 1e-9;) {
    double dt = fmin(1, total - done); int i = (int)floor(done + lead);
    const double *f = m;
    if (i < back) f = b->um[(b->clock + 2 * RING - back + i) % RING];
    else for (int j = 0; j < 12; j++) m[j] += dt * h * (b->ulast[j] - m[j]);
    double pull[12] = {0};
    for (int j = 0; j < 12; j++) for (int i = 0; i < 6; i++) pull[j] += inv[j % 6][i] * (gear[i] * f[j / 6 * 6 + i] - 1.8 * s->dq[j / 6 * 6 + i]);
    for (int j = 0; j < 12; j++) {
      s->dq[j] += dt * DT * pull[j] * P[(b->walking && j / 6 == b->sw ? KSW : KST) + j % 6];
      s->q[j] += dt * DT * s->dq[j];
    }
    s->wy -= dt * DT * P[BP] * f[6 * st + 2]; s->wx -= dt * DT * P[BR] * f[6 * st + 1];
    s->pitch += dt * DT * s->wy; s->roll += dt * DT * s->wx; s->yaw = wrap(s->yaw + dt * DT * s->wz);
    s->x += dt * DT * s->vx; s->y += dt * DT * s->vy; s->z += 0;
    done += dt;
  }
}

static void walk_start(Walk *b, const State *s) {
  b->heading = s->yaw; b->ticks = b->tp = 0; b->lx = s->x; b->ly = s->y; b->ax = b->ay = 0; b->ease = b->p[EASE]; b->turn = 0;
  b->vf = b->lf = b->xtd = b->ytd = 0; b->sw = 1; b->walking = 0;
}

static void walk_rest(Walk *b) {                     /* lying down: nothing to say, nothing to learn */
  double u[12] = {0}; ear_speak(&b->ear, u, 1); b->ear.c[0] = b->ear.c[1] = 1;
  memset(b->um[b->clock % RING], 0, sizeof b->um[0]); memset(b->ulast, 0, sizeof b->ulast); b->clock++;
}

static void walk_act(Walk *b, const State *seen, double *u) {
  const double *P = b->p; double *W = b->w; State copy = *seen; const State *s = &copy;
  ear_hear(&b->ear, seen);
  double age = P[MEASURE] > .5 ? b->ear.age : P[AGE], tau = P[MEASURE] > .5 ? b->ear.tau : P[TAU], later = (b->ear.lag - 10) / 10;
  if (age > 8) age = 8;
  int predict = age > 0 || tau > 0;
  if (predict) foresee(b, &copy, fmax(0, age), fmax(0, tau));
  b->ticks++;
  /* steering: turn the walking frame towards the goal, slower while the goal is far off to one side */
  double off = wrap(atan2(s->goal[1] - s->y, s->goal[0] - s->x) - b->heading);
  double step = b->ticks > P[SETTLE] ? lim(off, P[TURN] * DT) : 0, left = hypot(s->goal[0] - s->x, s->goal[1] - s->y);
  /* a waypoint missed by a little can be circled for ever: after a full turn that came no nearer, walk straight for a while */
  if (s->goal[0] != b->gx || s->goal[1] != b->gy || left < b->nearest - .1) { b->gx = s->goal[0]; b->gy = s->goal[1]; b->nearest = left; b->turned = 0; }
  if (b->straight > 0) { b->straight--; step = 0; }
  b->turned += step;
  if (P[ESCAPE] > 0 && fabs(b->turned) > 2 * M_PI) { b->straight = P[ESCAPE] / DT; b->turned = 0; b->nearest = left; b->escapes++; }
  double ease = P[EASE] + P[LATER + NG] * later + fmin(P[EASE_TURN], fmax(0, fabs(off) - P[OFF0]));
  b->ease += fmax(-P[SPEEDUP] * DT, fmin(P[BRAKE] * DT, ease - b->ease));
  b->heading += step;
  double c = cos(b->heading), d = sin(b->heading), dx = s->x - b->lx, dy = s->y - b->ly;
  b->lx = s->x; b->ly = s->y;
  b->ax += c * dx + d * dy; b->ay += c * dy - d * dx;
  double x = r5(b->ax), y = r5(b->ay), vx = r5(c * s->vx + d * s->vy + b->ease), vy = r5(c * s->vy - d * s->vx);
  double yaw = r5(wrap(s->yaw - b->heading)), wz = r5(s->wz - step / DT);
  double z = s->z, roll = s->roll, pitch = s->pitch, wx = s->wx, wy = s->wy;
  const double *q = s->q, *dq = s->dq;
  /* how hard it is turning, -1 to 1, smoothed */
  b->turn += .01 * ((P[TURN] > 0 ? step / (P[TURN] * DT) : 0) - b->turn);
  double tn = b->turn, at = fabs(tn);
  for (int i = 0; i < NG; i++) W[i] = P[i] + P[SLOPE + i] * at + P[LATER + i] * later;
  roll += P[LEAN] * tn;
  /* gait */
  double cy = cos(yaw), sy = sin(yaw), fv0 = cy * vx + sy * vy, lv0 = -sy * vx + cy * vy;
  b->vf += (fv0 - W[34] * wy - b->vf) * W[32]; b->lf += (lv0 + W[34] * wx - b->lf) * W[32];
  double fv = b->vf, lv = b->lf;
  if (!b->walking) {
    static const double qd[12] = {0,0,-0.26,0.54,-0.25,0,0,0,-0.26,0.54,-0.25,0};
    for (int i = 0; i < 12; i++) u[i] = 8 * (qd[i] - q[i]) - 0.1 * dq[i];
    for (int k = 0; k < 2; k++) { int o = 6 * k; u[o+2] += 1.35 * pitch; u[o+1] += 3.2 * roll - 0.1 * wx; u[o+4] += 13.9 * pitch + 0.54 * wy + 5 * vx; u[o+5] += -0.56 * roll + 0.77 * wx - 0.72 * vy; }
    if (b->ticks >= W[22]) { b->walking = 1; b->tp = 0; b->sw = b->first ? 0 : 1; b->xtd = x; b->ytd = y; }
  } else {
    b->tp++;
    int st = 1 - b->sw, so = 6 * b->sw, to = 6 * st; double side = b->sw == 0 ? 1 : -1, T = W[0], ph = fmin(1, b->tp / T);
    double phid = W[1] + W[4] * (x - b->xtd) + W[2] * (fv - W[3]), psid = side * W[8] + W[26] * (y - b->ytd) + W[9] * lv;
    double hp = -phid - pitch, hr = psid - roll, kn = ph < W[7] ? W[5] : W[6];
    double ka = -(pitch + q[so+2] + q[so+3]), kar = -(roll + q[so+1]);
    u[so+0] = W[16] * (P[SWYAW] * tn - q[so+0]) - W[17] * dq[so+0];
    u[so+1] = W[16] * (hr - q[so+1]) - W[17] * dq[so+1];
    u[so+2] = W[16] * (hp - q[so+2]) - W[17] * dq[so+2];
    u[so+3] = W[16] * (kn - q[so+3]) - W[17] * dq[so+3];
    u[so+4] = W[20] * (ka - q[so+4]) - W[21] * dq[so+4];
    u[so+5] = W[20] * (kar - q[so+5]) - W[21] * dq[so+5];
    u[to+2] = W[11] * (pitch - W[10]) + W[12] * wy - W[27] * u[so+2];
    u[to+1] = W[13] * roll + W[14] * wx - W[27] * u[so+1];
    u[to+0] = W[23] * (yaw - P[LEAD] * tn) + W[28] * wz + P[STYAW] * tn;
    u[to+3] = W[18] * (W[15] - q[to+3]) - W[19] * dq[to+3] + W[35] + W[36] * (z - W[37]);
    u[to+4] = W[29] * (fv - W[3]) + W[30] * pitch - W[21] * dq[to+4];
    u[to+5] = W[31] * roll - W[21] * dq[to+5];
    for (int j = 0; j < 3; j++) { u[to+2+j] += knot(P + TAB + j * KN, ph); u[so+2+j] += knot(P + TAB + (3 + j) * KN, ph); }
    if ((b->tp > W[24] * T && s->c[b->sw]) || b->tp > 1.6 * T) { b->xtd = x; b->ytd = y; b->sw = st; b->tp = 0; }
  }
  double h = tau > 0 ? 1 - exp(-TICK_MS / tau) : 1, *now = b->um[b->clock % RING], *was = b->um[(b->clock + RING - 1) % RING];
  for (int i = 0; i < 12; i++) {
    if (predict) u[i] = lim(u[i], 1) + P[FORCE] * (1 / h - 1) * (lim(u[i], 1) - was[i]);        /* push harder at first, so that a slow motor arrives in time */
    u[i] = rint(lim(u[i], 1) * 1e4) / 1e4;
    now[i] = was[i] + h * (u[i] - was[i]);
  }
  memcpy(b->ulast, u, sizeof b->ulast); b->clock++;
  ear_speak(&b->ear, u, 0);
}
