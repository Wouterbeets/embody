/* The walking body after its senses: steering and gait in one place. The fast loop and the real body compile this same file. */
#include <math.h>
#include <string.h>

#define NG 48                   /* numbers of the reference gait (WALK_P) */
#define KN 5                    /* knots of the torque-over-phase tables */
enum { TURN = NG, EASE, EASE_TURN, OFF0, SETTLE, BRAKE, SPEEDUP,     /* steering */
       LEAN, SWYAW, STYAW, LEAD,                                     /* turning */
       TAB, SLOPE = TAB + 6 * KN, NP = SLOPE + NG };                 /* torque tables; change of each gait number at full turn */

#define DT .002
#define HN 9                    /* ticks of history the knee check looks at */
enum { X_EASE, X_FLIP, X_BEND, X_HOLD, X_BOOST, X_TURN, X_PLACE, X_WB, X_OFF, X_EASE_T, X_LAT, X_LEAN, NFX };     /* changes while a knee is nearly dead (fix.h) */
typedef struct { double x, y, z, vz, vx, vy, roll, pitch, yaw, wx, wy, wz, q[12], dq[12], goal[2]; int c[2]; } State;
typedef struct {
  double p[NP], w[NG], fx[NFX], gain[2], sxx[2], sxy[2], hu[2][HN], hs[HN][16];
  long hn, since; int bad[2], took[2], hc[HN];
  double  heading, lx, ly, ax, ay, ease, turn, vf, lf, xtd, ytd;
  long ticks, tp; int sw, first, walking;
} Walk;

static const double WALK_P0[NP] = {132.701,0.0672,0.1073,0.8685,0.1854,1.1288,0.3357,0.4478,0.0841,0,-0.0265,5.5919,0.6602,4.2889,1.3884,
  0.361,9.1785,0.3448,15.4926,0.2,3.8163,0.05,150,2,0.572,0,0.5519,0.3725,0.2,0.8008,3.9708,1,0.0551,0,0.126,-0.0802,15.8279,0.864,
  0,0,0,0,0,0,0,0,0,0, .8,.2,.4,.5,400,.5,.1};

static double lim(double v, double a) { return v > a ? a : v < -a ? -a : v; }
static double wrap(double a) { a = fmod(a + M_PI, 2 * M_PI); return (a < 0 ? a + 2 * M_PI : a) - M_PI; }
static double r5(double v) { return rint(v * 1e5) / 1e5; }
static double knot(const double *t, double ph) { double a = ph * (KN - 1); int i = (int)a; if (i > KN - 2) i = KN - 2; a -= i; return t[i] * (1 - a) + t[i + 1] * a; }

static void walk_start(Walk *b, const State *s) {
  b->heading = s->yaw; b->ticks = b->tp = 0; b->lx = s->x; b->ly = s->y; b->ax = b->ay = 0; b->ease = b->p[EASE]; b->turn = 0;
  b->since = b->hn; b->vf = b->lf = b->xtd = b->ytd = 0; b->sw = 1; b->walking = 0;
}

/* Is a knee nearly dead? While a foot is in the air, the torque its shin and foot must have felt follows from how they moved.
   gain[leg] is the part of the commanded knee torque that arrived: 1 healthy, .5 weak_knee, .15 nearly dead. Kept through falls. */
static void knee_check(Walk *b, const State *s) {
  long n = b->hn++; int h = n % HN; double *r = b->hs[h];
  r[0] = s->vz; r[1] = s->wy; r[2] = s->pitch;
  for (int k = 0; k < 2; k++) for (int j = 0; j < 3; j++) { r[3 + 3 * k + j] = s->q[6 * k + 2 + j]; r[9 + 3 * k + j] = s->dq[6 * k + 2 + j]; }
  b->hc[h] = s->c[0] | s->c[1] << 1;
  if (n < b->since + HN || n % 4) return;
  const double *o = b->hs[(n + 1) % HN], *m = b->hs[(n + HN - (HN - 1) / 2) % HN]; double D = (HN - 1) * DT;
  for (int k = 0; k < 2; k++) {
    int touch = 0; double u = 0; for (int i = 0; i < HN; i++) { touch |= b->hc[i] >> k & 1; if (i != h) u += b->hu[k][i] / (HN - 1); }
    if (touch) continue;
    const double *q = m + 3 + 3 * k, *d = m + 9 + 3 * k, *d1 = r + 9 + 3 * k, *d0 = o + 9 + 3 * k;
    double a[3], w[3], wd[3], g = 9.81 + (r[0] - o[0]) / D; a[0] = m[2]; w[0] = m[1]; wd[0] = (r[1] - o[1]) / D;
    for (int j = 0; j < 3; j++) { double z = j ? 0 : 1; a[j] = (z ? a[0] : a[j-1]) + q[j]; w[j] = (z ? w[0] : w[j-1]) + d[j]; wd[j] = (z ? wd[0] : wd[j-1]) + (d1[j] - d0[j]) / D; }
    double need = 3 * .0133 * wd[1], c0 = cos(a[0]), s0 = sin(a[0]), c1 = cos(a[1]), s1 = sin(a[1]);
    for (int i = 0; i < 2; i++) {
      double M = i ? 1.2 : 3, l = i ? .43 : .2;
      double ax = -.4 * (c0 * wd[0] - s0 * w[0] * w[0]) - l * (c1 * wd[1] - s1 * w[1] * w[1]);
      double az = .4 * (s0 * wd[0] + c0 * w[0] * w[0]) + l * (s1 * wd[1] + c1 * w[1] * w[1]) + g;
      need += M * (-l * c1 * ax + l * s1 * az);
    }
    need += 1.8 * d[1] + .08 * (d1[1] - d0[1]) / D;
    double e = lim(180 * u - need, 250); u *= 180;
    b->sxx[k] = .98 * b->sxx[k] + u * u; b->sxy[k] = .98 * b->sxy[k] + u * e;
    b->gain[k] = 1 - b->sxy[k] / (b->sxx[k] + 5e4);
    if (b->sxx[k] > 4e5) b->bad[k] = b->gain[k] < (b->bad[k] ? .45 : .32);
  }
}

static void walk_act(Walk *b, const State *s, double *u) {
  const double *P = b->p; double *W = b->w;
  b->ticks++;
  knee_check(b, s);
  int ill = b->bad[0] || b->bad[1]; const double *X = b->fx;
  /* steering: turn the walking frame towards the goal, slower while the goal is far off to one side */
  double off = wrap(atan2(s->goal[1] - s->y, s->goal[0] - s->x) - b->heading);
  double step = b->ticks > P[SETTLE] ? lim(off, P[TURN] * (ill ? X[X_TURN] : 1) * DT) : 0;
  double ease = P[EASE] + fmin(P[EASE_TURN], fmax(0, fabs(off) - P[OFF0]));
  if (ill) ease = P[EASE] + X[X_EASE] + X[X_EASE_T] * fmin(P[EASE_TURN], fmax(0, fabs(off) - P[OFF0]));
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
    int bs = b->bad[b->sw];
    if (ill) { phid += X[bs ? X_OFF : X_WB] + X[X_PLACE] * (fv - W[3]); psid += X[X_LAT] * side; }
    double hp = -phid - pitch, hr = psid - roll, kn = ph < W[7] + (bs ? X[X_FLIP] : 0) ? W[5] + (bs ? X[X_BEND] : 0) : W[6] + (bs ? X[X_HOLD] : 0);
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
    if ((b->tp > W[24] * T && s->c[b->sw]) || b->tp > 1.6 * T) { b->took[b->sw] = b->tp; b->xtd = x; b->ytd = y; b->sw = st; b->tp = 0; }
  }
  for (int k = 0; k < 2; k++) if (b->bad[k]) u[6*k+3] *= X[X_BOOST];
  for (int i = 0; i < 12; i++) u[i] = rint(lim(u[i], 1) * 1e4) / 1e4;
  for (int k = 0; k < 2; k++) b->hu[k][(b->hn - 1) % HN] = u[6*k+3];
}
