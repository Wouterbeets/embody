/* The walking body after its senses: steering and gait in one place. The fast loop and the real body compile this same file. */
#include <math.h>
#include <string.h>

#define NG 48                   /* numbers of the reference gait (WALK_P) */
#define KN 5                    /* knots of the torque-over-phase tables */
enum { TURN = NG, EASE, EASE_TURN, OFF0, SETTLE, BRAKE, SPEEDUP,     /* steering */
       LEAN, SWYAW, STYAW, LEAD,                                     /* turning */
       TAB, SLOPE = TAB + 6 * KN, NP = SLOPE + NG };                 /* torque tables; change of each gait number at full turn */

#define DT .002
typedef struct { double x, y, z, vx, vy, roll, pitch, yaw, wx, wy, wz, q[12], dq[12], goal[2]; int c[2]; double sticky[2], lean[2]; int late[2]; } State;   /* late: ticks by which a leg's motors lag */
typedef struct {
  double p[NP], w[NG], heading, lx, ly, ax, ay, ease, turn, vf, lf, xtd, ytd;
  long ticks, tp; int sw, first, walking;
  double sent[16][12], was[4][12]; int fresh;         /* past commands and joint speeds, newest first */
} Walk;

static const double WALK_P0[NP] = {132.701,0.0672,0.1073,0.8685,0.1854,1.1288,0.3357,0.4478,0.0841,0,-0.0265,5.5919,0.6602,4.2889,1.3884,
  0.361,9.1785,0.3448,15.4926,0.2,3.8163,0.05,150,2,0.572,0,0.5519,0.3725,0.2,0.8008,3.9708,1,0.0551,0,0.126,-0.0802,15.8279,0.864,
  0,0,0,0,0,0,0,0,0,0, .8,.2,.4,.5,400,.5,.1};

#define TAIL_SLOW 0            /* m/s slower for each rad of lean against a wind from behind */
#define WIND_SLOW 0             /* and against any wind */
#define PUSH_STAND 0.8         /* the same for a leg that stands, as a share */
#define BODY_AHEAD 1           /* share of the delay by which the trunk's tilt is carried on too */
#define KEEP_ACC 1           /* share of the present acceleration that is expected to last */
#include "sticky.h"               /* STANDS[NG], SWINGS[NG]: changes of the gait numbers while a sticky knee stands or swings; and friction numbers */

static double lim(double v, double a) { return v > a ? a : v < -a ? -a : v; }
static double wrap(double a) { a = fmod(a + M_PI, 2 * M_PI); return (a < 0 ? a + 2 * M_PI : a) - M_PI; }
static double r5(double v) { return rint(v * 1e5) / 1e5; }
static double knot(const double *t, double ph) { double a = ph * (KN - 1); int i = (int)a; if (i > KN - 2) i = KN - 2; a -= i; return t[i] * (1 - a) + t[i + 1] * a; }

static void walk_start(Walk *b, const State *s) {
  b->heading = s->yaw; b->ticks = b->tp = 0; b->lx = s->x; b->ly = s->y; b->ax = b->ay = 0; b->ease = b->p[EASE]; b->turn = 0;
  b->vf = b->lf = b->xtd = b->ytd = 0; b->sw = 1; b->walking = 0; b->fresh = 0;
}

/* Where a leg with late motors will be when a command given now begins to act: its present motion, changed by the commands still
   on their way. PUSH is the joints' acceleration per full command, measured on a swinging leg (hip and knee pull at each other). */
static void look_ahead(const Walk *b, State *s) {
  for (int k = 0; k < 2; k++) {
    int d = s->late[k], o = 6 * k; if (d <= 0 || d > 9 || b->fresh < d + 4) continue;
    double *q = s->q + o, *dq = s->dq + o, acc[6], old[6] = {0}, by = s->c[k] ? PUSH_STAND : 1;
    static const double PUSH[6] = {600, 468, 401, 825, 604, 800};
    for (int j = 0; j < 6; j++) { acc[j] = lim((dq[j] - b->was[2][o + j]) / (3 * DT), 400) * KEEP_ACC; for (int i = 0; i < 3; i++) old[j] += b->sent[d + i][o + j] / 3; }
    for (int m = d - 1; m >= 0; m--) {
      double e[6]; for (int j = 0; j < 6; j++) e[j] = b->sent[m][o + j] - old[j];
      for (int j = 0; j < 6; j++) {
        double a = acc[j] + by * (PUSH[j] * e[j] - (j == 2 ? 309 * e[3] : j == 3 ? 341 * e[2] : 0));
        dq[j] += a * DT; q[j] += dq[j] * DT;
      }
    }
  }
}

static void walk_act(Walk *b, const State *now, double *u) {
  State ahead = *now; const State *s = &ahead;
  look_ahead(b, &ahead);
  if (b->walking) { double t = BODY_AHEAD * DT * now->late[1 - b->sw]; ahead.roll += t * now->wx; ahead.pitch += t * now->wy; }
  const double *P = b->p; double *W = b->w;
  b->ticks++;
  /* steering: turn the walking frame towards the goal, slower while the goal is far off to one side */
  double off = wrap(atan2(s->goal[1] - s->y, s->goal[0] - s->x) - b->heading);
  double step = b->ticks > P[SETTLE] ? lim(off, P[TURN] * DT) : 0;
  double ease = P[EASE] + TAIL_SLOW * fmax(0, -s->lean[1]) + WIND_SLOW * hypot(s->lean[0], s->lean[1]) - STICKY_SLOW * fmax(s->sticky[0], s->sticky[1]) + fmin(P[EASE_TURN], fmax(0, fabs(off) - P[OFF0]));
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
  for (int i = 0; i < NG; i++) W[i] = P[i] + P[SLOPE + i] * at;
  if (b->walking) for (int i = 0; i < NG; i++) W[i] += s->sticky[b->sw] * SWINGS[i] + s->sticky[1 - b->sw] * STANDS[i];
  roll += P[LEAN] * tn;
  /* in a steady wind, upright is where wind and gravity together point; only the soles stay level with the floor */
  double level_roll = roll, level_pitch = pitch;
  roll -= s->lean[0]; pitch -= s->lean[1];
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
    double ka = -(level_pitch + q[so+2] + q[so+3]), kar = -(level_roll + q[so+1]);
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
  /* a sticky knee: push along with its motion, or, while it rests, the way it is wanted to go */
  for (int k = 0; k < 2; k++) if (s->sticky[k] > 0) {
    int j = 6 * k + 3, swings = b->walking && b->sw == k; double v = dq[j], go = fabs(v) > REST_SPEED ? (v > 0 ? 1 : -1) : lim(u[j] / REST_PUSH, 1) * (swings ? 1 : STAND_PUSH);
    u[j] += s->sticky[k] * FRICTION * go * (swings ? 1 : STAND_MOVE);
  }
  for (int i = 0; i < 12; i++) u[i] = rint(lim(u[i], 1) * 1e4) / 1e4;
  memmove(b->sent[1], b->sent[0], sizeof b->sent - sizeof b->sent[0]); memcpy(b->sent[0], u, sizeof b->sent[0]);
  memmove(b->was[1], b->was[0], sizeof b->was - sizeof b->was[0]); memcpy(b->was[0], now->dq, sizeof b->was[0]);
  b->fresh++;
}
