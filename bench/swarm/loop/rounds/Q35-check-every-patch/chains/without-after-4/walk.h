/* The walking body after its senses: steering and gait in one place. The fast loop and the real body compile this same file. */
#include <math.h>
#include <string.h>
#include "ahead.h"

#define NG 48                   /* numbers of the reference gait (WALK_P) */
#define KN 5                    /* knots of the torque-over-phase tables */
enum { TURN = NG, EASE, EASE_TURN, OFF0, SETTLE, BRAKE, SPEEDUP,     /* steering */
       LEAN, SWYAW, STYAW, LEAD,                                     /* turning */
       TAB, SLOPE = TAB + 6 * KN, NP = SLOPE + NG };                 /* torque tables; change of each gait number at full turn */

#define DT .002
#define WN 6                    /* samples, 3 ticks apart, over which a flight is weighed */
#define LN 16                   /* delays of a leg's commands that are considered, in ticks */
#define HU 32                   /* commands remembered */
#define HN 9                    /* ticks of history the knee check looks at */
enum { X_EASE, X_FLIP, X_BEND, X_HOLD, X_BOOST, X_TURN, X_PLACE, X_WB, X_OFF, X_EASE_T, X_LAT, X_LEAN,
       X_ROLL, X_PITCH, X_SIDE, X_FORE, X_HEAD, X_WTURN, X_SP1, X_SP2,
       X_LTORQ, X_LSIDE, X_LROLL, X_LHEAD, X_WTORQ, X_WHEAD, X_WLV, X_WTAIL,
       X_AHEAD, X_AEASE, X_ABASE, X_AROLE, X_ASOFT, X_AYAW, NFX };     /* changes while a knee is nearly dead (fix.h) */
typedef struct { double x, y, z, vz, vx, vy, roll, pitch, yaw, wx, wy, wz, q[12], dq[12], goal[2]; int c[2]; } State;
typedef struct {
  double p[NP], w[NG], fx[NFX], gain[2], sxx[2], sxy[2], hu[2][HU][6], ue[2][LN], old[8][15], hs[HN][16];
  long hn, since; double ws[9], wv[WN][6], wind[2], load, lsum; long wn, wt[WN]; int bad[2], took[2], late[2], hc[HN];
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
  b->since = b->hn; memset(b->hu, 0, sizeof b->hu); b->vf = b->lf = b->xtd = b->ytd = 0; b->sw = 1; b->walking = 0;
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
    int touch = 0; double u = 0; for (int i = 0; i < HN; i++) touch |= b->hc[i] >> k & 1;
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
    /* which delay explains the knee best? */
    int best = 0;
    for (int l = 0; l < LN; l++) {
      double m = 0; for (int i = 1; i < HN; i++) m += b->hu[k][(n - i - l + 8 * HU) % HU][3] / (HN - 1);
      double miss = lim(180 * m - need, 200); b->ue[k][l] = .98 * b->ue[k][l] + miss * miss;
      if (b->ue[k][l] < b->ue[k][best]) best = l;
      if (l == b->late[k]) u = m;
    }
    double was = b->ue[k][b->late[k]];
    if (b->ue[k][best] < .6 * was && was - b->ue[k][best] > 1.5e4) b->late[k] = best;
    double e = lim(180 * u - need, 250); u *= 180;
    b->sxx[k] = .98 * b->sxx[k] + u * u; b->sxy[k] = .98 * b->sxy[k] + u * e;
    b->gain[k] = 1 - b->sxy[k] / (b->sxx[k] + 5e4);
    if (b->sxx[k] > 4e5) b->bad[k] = b->gain[k] < (b->bad[k] ? .45 : .32);
  }
}

/* Is something pushing? With both feet in the air only gravity should accelerate the centre of mass. Its velocity follows from the
   joints and the gyro, and what it gains along the ground in flight is the push per kilogram, in the world frame. Kept through falls. */
static void com_velocity(const State *s, double *out) {
  double P[3] = {0, 0, 31 * .2}, V[3] = {0, 0, 0}, M = 31 + 2 * 8.7;     /* sums of mass times place and speed, in the body frame */
  for (int k = 0; k < 2; k++) {
    const double *q = s->q + 6 * k, *d = s->dq + 6 * k;
    double cz = cos(q[0]), sz = sin(q[0]), cx = cos(q[1]), sx = sin(q[1]), y0 = k ? -.105 : .105, a[3], w[3];
    a[0] = q[2]; a[1] = a[0] + q[3]; a[2] = a[1] + q[4]; w[0] = d[2]; w[1] = w[0] + d[3]; w[2] = w[1] + d[4];
    /* in the plane of the leg: x forward, l down; m l summed over thigh, shin, foot */
    double mx = 0, ml = 0, vx = 0, vl = 0, m[3] = {4.5, 3, 1.2}, half[3] = {.2, .2, .03}, len[2] = {.4, .4}, px = 0, pl = 0, qx = 0, ql = 0;
    for (int j = 0; j < 3; j++) {
      double S = sin(a[j]), C = cos(a[j]), f = j == 2 ? .035 : 0;
      mx += m[j] * (px - half[j] * S + f * C); ml += m[j] * (pl + half[j] * C + f * S);
      vx += m[j] * (qx + w[j] * (-half[j] * C - f * S)); vl += m[j] * (ql + w[j] * (-half[j] * S + f * C));
      if (j < 2) { px -= len[j] * S; pl += len[j] * C; qx -= len[j] * C * w[j]; ql -= len[j] * S * w[j]; }
    }
    /* place = Rz Rx (mx, 0, -ml) */
    double Y = sx * ml, Yd = cx * d[1] * ml + sx * vl, Z = -cx * ml, Zd = sx * d[1] * ml - cx * vl;
    P[0] += cz * mx - sz * Y; P[1] += sz * mx + cz * Y + 8.7 * y0; P[2] += Z;
    V[0] += cz * vx - sz * Yd - d[0] * (sz * mx + cz * Y); V[1] += sz * vx + cz * Yd + d[0] * (cz * mx - sz * Y); V[2] += Zd;
  }
  double b[3] = { V[0] + s->wy * P[2] - s->wz * P[1], V[1] + s->wz * P[0] - s->wx * P[2], V[2] + s->wx * P[1] - s->wy * P[0] };
  double cr = cos(s->roll), sr = sin(s->roll), cp = cos(s->pitch), sp = sin(s->pitch), cy = cos(s->yaw), sy = sin(s->yaw);
  double y1 = cr * b[1] - sr * b[2], z1 = sr * b[1] + cr * b[2], x2 = cp * b[0] + sp * z1, z2 = -sp * b[0] + cp * z1;
  out[0] = s->vx + (cy * x2 - sy * y1) / M; out[1] = s->vy + (sy * x2 + cy * y1) / M; out[2] = s->vz + z2 / M;
}

static void wind_check(Walk *b, const State *s) {
  if (b->hn % 3) return;
  if (s->c[0] || s->c[1] || fabs(s->roll) > .4 || fabs(s->pitch) > .4) { b->wn = 0; return; }
  double *v = b->wv[b->wn % WN]; com_velocity(s, v); b->wn++;
  /* speed, relative to the pelvis, of a point 1 m to its left: a load hung there would be missing from the sum */
  double cr = cos(s->roll), sr = sin(s->roll), cp = cos(s->pitch), sp = sin(s->pitch), cy = cos(s->yaw), sy = sin(s->yaw);
  double lx = -s->wz, lz = s->wx, l1 = -sr * lz, l2 = cr * lz, l3 = cp * lx + sp * l2;
  v[3] = cy * l3 - sy * l1; v[4] = sy * l3 + cy * l1;
  if (b->wn < WN) return;
  const double *o = b->wv[b->wn % WN]; double D = (WN - 1) * 3 * DT, ax = (v[0] - o[0]) / D, ay = (v[1] - o[1]) / D, az = (v[2] - o[2]) / D;
  double px = -(v[3] - o[3]) / D / 50, py = -(v[4] - o[4]) / D / 50;
  if (fabs(az + 9.81) > 2.5 || hypot(ax, ay) > 7) return;                /* touched something */
  /* least squares with fading memory for push x, push y and load (kg m to the left); odd samples, such as a shove, count little */
  double *S = b->ws, r = hypot(ax - S[6] - px * S[8], ay - S[7] - py * S[8]) / 1.5, w = 1 / (1 + r * r);
  for (int i = 0; i < 6; i++) S[i] *= .975;
  S[0] += w; S[1] += w * px; S[2] += w * py; S[3] += w * (px * px + py * py); S[4] += w * ax; S[5] += w * ay;
  b->lsum = .975 * b->lsum + w * (px * ax + py * ay);
  double n = S[0] + 5, k = (b->lsum - (S[1] * S[4] + S[2] * S[5]) / n) / (S[3] + 2 - (S[1] * S[1] + S[2] * S[2]) / n);
  S[8] = k; S[6] = (S[4] - S[1] * k) / n; S[7] = (S[5] - S[2] * k) / n;
  double a = hypot(S[6], S[7]), use = fmax(0, fmin(1, (a - .4) / .25));
  b->wind[0] = use * S[6]; b->wind[1] = use * S[7];
  b->load = k * fmax(0, fmin(1, (fabs(k) - .8) / .5));
}

/* The commands of leg k arrive b->late[k] ticks after they are sent. Where will the leg and the trunk be by then?
   b6 holds roll, pitch, yaw, wx, wy, wz. Call once per tick and leg, after knee_check. */
static void look_ahead(Walk *b, const State *s, int k, double *q, double *dq, double *b6) {
  long n = b->hn - 1; int L = b->late[k]; if (!L || n < b->since + 8) return;
  const double *old = b->old[(n - 4 + 8) % 8], (*A)[9] = s->c[k] ? FLOOR : AIR;
  double f[33], e[9], g = k ? -1 : 1, sj[6] = {g, g, 1, 1, 1, g}, sw[3] = {g, 1, g};       /* mirror */
  for (int j = 0; j < 6; j++) {
    double a = 0, c = 0; for (int i = 1; i <= L; i++) { a += b->hu[k][(n - i + HU) % HU][j] / L; c += b->hu[k][(n - L - i + 2 * HU) % HU][j] / L; }
    f[j] = a * sj[j]; f[27 + j] = c * sj[j]; f[7 + j] = q[j] * sj[j]; f[13 + j] = dq[j] * sj[j];
  }
  f[6] = 1; for (int i = 0; i < 3; i++) f[19 + i] = b6[3 + i] * sw[i];
  f[22] = b6[0] * g; f[23] = b6[1];
  double r[42]; memcpy(r, f, 24 * sizeof *f);
  for (int j = 0; j < 6; j++) r[24 + j] = (dq[j] - old[6 * k + j]) * sj[j];
  for (int i = 0; i < 3; i++) r[30 + i] = (b6[3 + i] - old[12 + i]) * sw[i];
  for (int j = 0; j < 6; j++) r[33 + j] = f[27 + j];
  for (int c = 0; c < 9; c++) { e[c] = 0; for (int i = 0; i < 39; i++) e[c] += r[i] * A[i][c]; e[c] *= L / 4. * (c < 6 ? b->fx[X_AHEAD] : b->fx[X_ABASE]); }
  for (int j = 0; j < 6; j++) { double d = e[j] * sj[j]; q[j] += L * DT * (dq[j] + .5 * d); dq[j] += d; }
  for (int i = 0; i < 3; i++) { double d = e[6 + i] * sw[i]; b6[i] += L * DT * (b6[3 + i] + .5 * d); b6[3 + i] += d; }
}

static void walk_act(Walk *b, const State *s, double *u) {
  const double *P = b->p; double *W = b->w;
  b->ticks++;
  knee_check(b, s); wind_check(b, s);
  int ill = b->bad[0] || b->bad[1]; const double *X = b->fx;
  /* steering: turn the walking frame towards the goal, slower while the goal is far off to one side */
  double off = wrap(atan2(s->goal[1] - s->y, s->goal[0] - s->x) - b->heading);
  double step = b->ticks > P[SETTLE] ? lim(off, P[TURN] * (ill ? X[X_TURN] : 1) * (1 - X[X_WTURN] * fmin(1, 10 * hypot(b->wind[0], b->wind[1]) / 9.81)) * DT) : 0;
  double ease = P[EASE] + fmin(P[EASE_TURN], fmax(0, fabs(off) - P[OFF0]));
  if (ill) ease = P[EASE] + X[X_EASE] + X[X_EASE_T] * fmin(P[EASE_TURN], fmax(0, fabs(off) - P[OFF0]));
  if (b->late[0] || b->late[1]) ease += X[X_AEASE];
  b->ease += fmax(-P[SPEEDUP] * DT, fmin(P[BRAKE] * DT, ease - b->ease));
  b->heading += step;
  double c = cos(b->heading), d = sin(b->heading), dx = s->x - b->lx, dy = s->y - b->ly;
  b->lx = s->x; b->ly = s->y;
  b->ax += c * dx + d * dy; b->ay += c * dy - d * dx;
  double x = r5(b->ax), y = r5(b->ay), vx = r5(c * s->vx + d * s->vy + b->ease), vy = r5(c * s->vy - d * s->vx);
  double yaw = r5(wrap(s->yaw - b->heading)), wz = r5(s->wz - step / DT);
  double z = s->z, roll = s->roll, pitch = s->pitch, wx = s->wx, wy = s->wy;
  double q[12], dq[12]; memcpy(q, s->q, sizeof q); memcpy(dq, s->dq, sizeof dq);
  /* how hard it is turning, -1 to 1, smoothed */
  b->turn += .01 * ((P[TURN] > 0 ? step / (P[TURN] * DT) : 0) - b->turn);
  double tn = b->turn, at = fabs(tn);
  for (int i = 0; i < NG; i++) W[i] = P[i] + P[SLOPE + i] * at;
  roll += P[LEAN] * tn;
  /* lean against the push and put the feet down further along it */
  double pf = (cos(s->yaw) * b->wind[0] + sin(s->yaw) * b->wind[1]) / 9.81, pl = (cos(s->yaw) * b->wind[1] - sin(s->yaw) * b->wind[0]) / 9.81;
  vx += X[X_WLV] * hypot(pf, pl) + X[X_SP1] * pf + X[X_WTAIL] * fmax(0, pf);
  roll += X[X_LROLL] * b->load;
  roll -= X[X_ROLL] * pl; pitch += X[X_PITCH] * pf;
  /* gait */
  double cy = cos(yaw), sy = sin(yaw), fv0 = cy * vx + sy * vy, lv0 = -sy * vx + cy * vy;
  b->vf += (fv0 - W[34] * wy - b->vf) * W[32]; b->lf += (lv0 + W[34] * wx - b->lf) * W[32];
  double fv = b->vf, lv = b->lf;
  double B6[2][6];                                                      /* the trunk as each leg will find it */
  for (int k = 0; k < 2; k++) { double t[6] = {roll, pitch, yaw, wx, wy, wz}; look_ahead(b, s, k, q + 6 * k, dq + 6 * k, t); memcpy(B6[k], t, sizeof t); }
  for (int k = 0; k < 2; k++) if (b->late[k]) { for (int j = 0; j < 6; j++) dq[6*k+j] *= 1 - X[X_ASOFT]; B6[k][5] *= 1 - X[X_AYAW]; }
  double *keep = b->old[(b->hn - 1) % 8]; memcpy(keep, s->dq, 96); keep[12] = wx; keep[13] = wy; keep[14] = wz;
#define TRUNK(k) roll = B6[k][0], pitch = B6[k][1], yaw = B6[k][2], wx = B6[k][3], wy = B6[k][4], wz = B6[k][5]
  if (!b->walking) {
    static const double qd[12] = {0,0,-0.26,0.54,-0.25,0,0,0,-0.26,0.54,-0.25,0};
    for (int i = 0; i < 12; i++) u[i] = 8 * (qd[i] - q[i]) - 0.1 * dq[i];
    for (int k = 0; k < 2; k++) { int o = 6 * k; TRUNK(k); u[o+2] += 1.35 * pitch; u[o+1] += 3.2 * roll - 0.1 * wx; u[o+4] += 13.9 * pitch + 0.54 * wy + 5 * vx; u[o+5] += -0.56 * roll + 0.77 * wx - 0.72 * vy; }
    if (b->ticks >= W[22]) { b->walking = 1; b->tp = 0; b->sw = b->first ? 0 : 1; b->xtd = x; b->ytd = y; }
  } else {
    b->tp++;
    int st = 1 - b->sw, so = 6 * b->sw, to = 6 * st; double side = b->sw == 0 ? 1 : -1, T = W[0], ph = fmin(1, b->tp / T);
    TRUNK(b->sw);
    double phid = W[1] + W[4] * (x - b->xtd) + W[2] * (fv - W[3]), psid = side * W[8] + W[26] * (y - b->ytd) + W[9] * lv;
    int bs = b->bad[b->sw];
    if (ill) { phid += X[bs ? X_OFF : X_WB] + X[X_PLACE] * (fv - W[3]); psid += X[X_LAT] * side; }
    phid += X[X_FORE] * pf; psid += X[X_LSIDE] * b->load + X[X_SIDE] * pl + hypot(pf, pl) * (X[X_HEAD] * side + X[X_SP2] * lv);
    double hp = -phid - pitch, hr = psid - roll, kn = ph < W[7] + (bs ? X[X_FLIP] : 0) ? W[5] + (bs ? X[X_BEND] : 0) : W[6] + (bs ? X[X_HOLD] : 0);
    double ka = -(pitch + q[so+2] + q[so+3]), kar = -(roll + q[so+1]);
    u[so+0] = W[16] * (P[SWYAW] * tn - q[so+0]) - W[17] * dq[so+0];
    u[so+1] = W[16] * (hr - q[so+1]) - W[17] * dq[so+1];
    u[so+2] = W[16] * (hp - q[so+2]) - W[17] * dq[so+2];
    u[so+3] = W[16] * (kn - q[so+3]) - W[17] * dq[so+3];
    u[so+4] = W[20] * (ka - q[so+4]) - W[21] * dq[so+4];
    u[so+5] = W[20] * (kar - q[so+5]) - W[21] * dq[so+5];
    TRUNK(st);
    u[to+2] = W[11] * (pitch - W[10]) + W[12] * wy - W[27] * u[so+2];
    u[to+1] = W[13] * roll + W[14] * wx - W[27] * u[so+1];
    u[to+1] -= X[X_WTORQ] * pl;
    u[to+1] -= X[X_LTORQ] * b->load * 9.81 / 140;
    u[to+0] = W[23] * (yaw - P[LEAD] * tn + X[X_LHEAD] * b->load + X[X_WHEAD] * pl) + W[28] * wz + P[STYAW] * tn;
    u[to+3] = W[18] * (W[15] - q[to+3]) - W[19] * dq[to+3] + W[35] + W[36] * (z - W[37]);
    u[to+4] = W[29] * (fv - W[3]) + W[30] * pitch - W[21] * dq[to+4];
    u[to+5] = W[31] * roll - W[21] * dq[to+5];
    for (int j = 0; j < 3; j++) { u[to+2+j] += knot(P + TAB + j * KN, ph); u[so+2+j] += knot(P + TAB + (3 + j) * KN, ph); }
    int lk = b->late[0] ? 0 : b->late[1] ? 1 : -1;
    if (lk >= 0 && X[X_AROLE] > 0 && b->tp > W[24] * T && !s->c[b->sw]) {
      const double *Q = s->q + so, *V = s->dq + so; double a1 = s->pitch + Q[2], a2 = a1 + Q[3], w1 = s->wy + V[2], w2 = w1 + V[3];
      double hz = s->z - .4 * cos(a1) - .4 * cos(a2) - .03 - .055, vh = s->vz + .4 * sin(a1) * w1 + .4 * sin(a2) * w2;
      if (hz + vh * DT * b->late[lk] * X[X_AROLE] < 0) {
        if (lk == st) { TRUNK(st); double p0 = side * -1 * W[8] + W[9] * lv, h0 = -W[1] - W[2] * (fv - W[3]) - pitch;
          u[to+0] = W[16] * (P[SWYAW] * tn - q[to+0]) - W[17] * dq[to+0]; u[to+1] = W[16] * (p0 - roll - q[to+1]) - W[17] * dq[to+1];
          u[to+2] = W[16] * (h0 - q[to+2]) - W[17] * dq[to+2]; u[to+3] = W[16] * (W[5] - q[to+3]) - W[17] * dq[to+3];
          u[to+4] = W[20] * (-(pitch + q[to+2] + q[to+3]) - q[to+4]) - W[21] * dq[to+4]; u[to+5] = W[20] * (-(roll + q[to+1]) - q[to+5]) - W[21] * dq[to+5];
        } else { TRUNK(b->sw);
          u[so+2] = W[11] * (pitch - W[10]) + W[12] * wy; u[so+1] = W[13] * roll + W[14] * wx; u[so+0] = W[23] * (yaw - P[LEAD] * tn) + W[28] * wz + P[STYAW] * tn;
          u[so+3] = W[18] * (W[15] - q[so+3]) - W[19] * dq[so+3] + W[35] + W[36] * (z - W[37]); u[so+4] = W[29] * (fv - W[3]) + W[30] * pitch - W[21] * dq[so+4]; u[so+5] = W[31] * roll - W[21] * dq[so+5];
        }
      }
    }
    if ((b->tp > W[24] * T && s->c[b->sw]) || b->tp > 1.6 * T) { b->took[b->sw] = b->tp; b->xtd = x; b->ytd = y; b->sw = st; b->tp = 0; }
  }
  for (int k = 0; k < 2; k++) if (b->bad[k]) u[6*k+3] *= X[X_BOOST];
  for (int i = 0; i < 12; i++) u[i] = rint(lim(u[i], 1) * 1e4) / 1e4;
  for (int k = 0; k < 2; k++) memcpy(b->hu[k][(b->hn - 1) % HU], u + 6 * k, 48);
}
