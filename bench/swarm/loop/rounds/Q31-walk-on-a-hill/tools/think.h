/* The walker that plans: Q03's controller.py in C, tick for tick, with its numbers in one table so that a search can move them.
   The fast loop and the real body compile this same file. */
#include <complex.h>
#undef I
#include "wbc.h"
#include "foresee.h"
#include "hear.h"
#define DT .002
#define RAD (M_PI / 180)
typedef double complex cplx;
#define XY(a, b) CMPLX(a, b)

/* name, value of the walker as grown, size of a first search step */
#define NUMBERS(X) \
  X(VMAX, 2.2, .1) X(T0, .28, .008) X(WID, .20, .012) X(ZREF, .80, .008) X(CX, .03, .006) X(LEAN, 0, .015) X(VWEAK, 1.95, .1) \
  X(COP_K, 2, .2) X(COP_BACK, .08, .005) X(COP_FRONT, .09, .005) X(COP_SIDE, .035, .003) \
  X(TR_KP, 160, 16) X(TR_KD, 24, 2.4) X(YAW_KP, 100, 10) X(YAW_KD, 18, 2) X(Z_KP, 150, 15) X(Z_KD, 22, 2.2) \
  X(SW_KP, 500, 50) X(SW_KD, 40, 4) X(SWZ_KP, 600, 60) X(SWZ_KD, 45, 4.5) X(LIFT, .075, .007) X(BOW, .025, .005) X(BOW_TURN, .08, .015) X(DROP, .012, .003) \
  X(FT_KP, 700, 70) X(FT_KD, 45, 4.5) X(FYAW_KP, 500, 50) X(FYAW_KD, 40, 4) \
  X(W_TRUNK, 20, 3) X(W_TRUNK_EM, 8, 1) X(W_Z, 100, 15) X(W_SW, 1, .15) X(W_SW_EM, 1.5, .2) X(W_COP, 30, 5) X(W_SWROT, .2, .04) X(W_SWZ0, 5, 1) X(W_SWZ1, 15, 2.5) \
  X(W_FOOT, 300, 50) X(FOOT_KD, 20, 3) X(W_YAW, 3, .5) X(REG_Q, 2e-5, 6e-6) X(REG_F, 2e-3, 6e-4) \
  X(TOE, .14, .004) X(HEEL, .07, .004) X(HALF, .048, .002) X(MU, .6, .05) \
  X(ST_BASE, 1.15, .06) X(ST_ANGLE, .6, .08) X(ST_LEAST, .45, .05) X(TURN_MAX, .7, .06) X(TURN_LAT, 1.1, .12) X(TURN_K, 2.5, .25) X(TURN_ACC, 2, .25) X(V_ACC, .8, .12) \
  X(STEP_FIX, .3, .04) X(STEP_FILT, .12, .015) X(LAT_MIN, .13, .008) X(QUICK_LONG, .8, .1) X(QUICK_WIDE, .6, .08) X(LONG, .66, .03) X(WIDE, .32, .02) \
  X(SINK_K, .6, .08) X(SINK_FROM, .60, .03) X(SINK_MAX, .06, .008) X(REACH, .785, .003) X(REACH_MAX, .80, .02) \
  X(EM_FROM, .10, .012) X(EM_OVER, .06, .008) X(SLOW_V, .15, .03) X(SLOW_TURN, .7, .08) X(KNEE_AT, .08, .012) X(TOUCH, .93, .015) \
  X(SLIP_AT, .25, .04) X(SLIP_UP, 0, 3) X(SLIP_DOWN, .02, .01) X(ICE_MU, .2, .03) X(ICE_V, .55, .06) X(ICE_T, 1, .04) X(ICE_WID, 1, .08) \
  X(AGE, 0, .3) X(TAU, 0, .8) X(AHEAD, 1, .12) X(FORCE, 0, .1) X(MEASURE, 0, 0) X(CATCH, 0, .3) \
  X(ANCHOR, 0, .02) X(FEEL_SOLE, 0, .01) X(FEEL_STEP, 0, .08) X(UP, 0, .1) X(TILT, 0, .1) X(NORMAL, 0, .1) X(PLANE, 0, .1) X(SLOW_UP, 0, .15) X(SLOW_DOWN, 0, .15) X(SLOW_SIDE, 0, .15) X(SEEK, .32, .04) X(STUB, 0, .01) X(FLY, 0, .008) X(FLY_FROM, 1.2, .15) X(BOUNCE, 1, .1) X(STAMP, 0, 0) X(CARE, 1, .03)
enum {
#define X(n, v, s) n,
  NUMBERS(X)
#undef X
  NP };
static const double THINK0[NP] = {
#define X(n, v, s) v,
  NUMBERS(X)
#undef X
};
static const double THINK_STEP[NP] = {
#define X(n, v, s) s,
  NUMBERS(X)
#undef X
};
static const char *const THINK_NAME[NP] = {
#define X(n, v, s) #n,
  NUMBERS(X)
#undef X
};

typedef struct { double x, y, z, vx, vy, vz, roll, pitch, yaw, wx, wy, wz, q[12], dq[12], goal[2]; int c[2], age; } State;          /* age: ticks since this was seen, counted from the number that every message carries; -1 if there is none */
enum { INIT, STAND, WALK };
typedef struct { double from[3], yaw, ph, T; } Swing;          /* a foot in the air: where and how it left the ground, how far along it is (0 to 1), and how long it takes */
typedef struct {
  double p[NP];
  /* kept through falls */
  double off[2], bx, kg[2], kn[2], weak, mt, over, slip, ice, chase, gx, gy, hill[2], care, high, stub, rode, spot[2][4]; int jc;          /* rode: height by adding up the climbing speed. spot: last and present footprint: x, y, height, samples */
  /* forgotten after a fall */
  double hist[25][2], ir, ip; int nh, mode, st, steps, tgset;
  double ts, zo, em, slow, low, zup, ph, vd, r, fe[3], z0, psi, Tn, gap, vh[14][2]; Swing air[2]; int flying;          /* flying: the standing foot has left the ground too */
  cplx tg; int nv, zoset;
  double u[12]; Said said; Hear ear;
} Think;

static double clip(double x, double a, double b) { return x < a ? a : x > b ? b : x; }
static double wrap(double a) { a = fmod(a + M_PI, 2 * M_PI); return (a < 0 ? a + 2 * M_PI : a) - M_PI; }
static cplx turn(double a) { return XY(cos(a), sin(a)); }

static void think_reset(Think *b) {
  b->nh = 0; b->mode = INIT; b->st = 0; b->steps = 0; b->tgset = 0; b->ts = 0; b->zoset = 0;
  b->em = b->slow = b->low = b->zup = b->ph = b->vd = b->r = 0; b->fe[0] = b->fe[1] = b->fe[2] = 0; b->nv = 0; b->flying = 0;
}
static void think_init(Think *b, const double *p) {
  memset(b, 0, sizeof *b); memcpy(b->p, p, sizeof b->p); b->bx = .04; b->care = 1; b->kg[0] = b->kg[1] = b->kn[0] = b->kn[1] = 1; b->mt = 31; wbc_forget(); think_reset(b); hear_init(&b->ear, p[AGE], p[TAU]);
}
/* lying down. Every fall makes it walk a little slower from then on: whatever the trouble is, it is still there */
static void think_rest(Think *b) { if (b->mode == WALK) b->care = fmax(.5, b->care * b->p[CARE]); think_reset(b); memset(b->u, 0, sizeof b->u); memset(b->said.m, 0, sizeof b->said.m); memset(b->said.last, 0, sizeof b->said.last); b->said.t++; spoke(&b->ear, NULL); }

/* a tilt that jumps while the gyro stays calm is the sensor's fault, not the body's */
static void think_tilt(Think *b, State *s) {
  double r = s->roll, p = s->pitch, ri = s->wx + tan(p) * (s->wy * sin(r) + s->wz * cos(r)), pi_ = s->wy * cos(r) - s->wz * sin(r);
  if (!b->nh) { b->ir = r; b->ip = p; b->hist[0][0] = b->hist[0][1] = 0; b->nh = 1; }
  b->ir += ri * DT; b->ip += pi_ * DT;
  b->hist[b->nh][0] = r - b->ir; b->hist[b->nh][1] = p - b->ip; b->nh++;
  if (b->nh > 24) {
    memmove(b->hist, b->hist + 1, sizeof b->hist[0] * 24); b->nh = 24;
    double d[2];
    for (int k = 0; k < 2; k++) { double a = 0, c = 0; for (int i = 0; i < 8; i++) { a += b->hist[i][k]; c += b->hist[16 + i][k]; } d[k] = c / 8 - a / 8; }
    if (fabs(d[0]) > .02 || fabs(d[1]) > .02) { if (++b->jc >= 6) { b->off[0] += d[0]; b->off[1] += d[1]; b->jc = 0; b->nh = 0; } }      /* wait until the jump is centred */
    else b->jc = 0;
  }
  s->roll -= b->off[0]; s->pitch -= b->off[1];
}

static cplx think_cop(const Think *b, cplx xi, cplx xr, cplx p0, cplx uf) {
  cplx d = (xi - xr) * b->p[COP_K] / uf;
  return p0 + uf * XY(clip(creal(d), -b->p[COP_BACK], b->weak > .5 && b->kn[b->st] < .72 ? .055 : b->p[COP_FRONT]), clip(cimag(d), -b->p[COP_SIDE], b->p[COP_SIDE]));
}
static void think_leave(Think *b, int leg, const double *f, double T) {
  Swing *w = b->air + leg; memcpy(w->from, f, sizeof w->from); w->yaw = atan2(f[9], f[6]); w->ph = 0; w->T = T;
}
/* the foot b->st has taken over; the other one leaves the ground now, unless it has flown for a while already */
static void think_lift(Think *b, double ft[2][18]) {
  double T = b->p[T0] * (1 + (b->p[ICE_T] - 1) * b->ice);
  if (!b->flying) think_leave(b, 1 - b->st, ft[1 - b->st], T);
  b->ts = 0; b->tgset = 0; b->ph = b->air[1 - b->st].ph; b->Tn = b->flying ? b->air[1 - b->st].T : T; b->nv = 0; b->flying = 0;
}
static void think_steer(Think *b, double e, double far) {
  const double *P_ = b->p;
  double weak = clip((.72 - fmin(b->kn[0], b->kn[1])) / .12, 0, 1);
  b->weak += (weak - b->weak) * DT / .3; weak = b->weak; b->zup = .03 * weak;
  double v = (P_[VMAX] + (P_[VWEAK] - P_[VMAX]) * weak) * clip(P_[ST_BASE] - P_[ST_ANGLE] * fabs(e), P_[ST_LEAST], 1) * (1 - P_[SLOW_V] * b->slow) * (1 + (P_[ICE_V] - 1) * b->ice);
  /* a waypoint that takes longer than CATCH seconds is being circled: walk no faster than the arc to it allows */
  if (P_[CATCH] > 0 && b->chase > P_[CATCH]) { double bend = 2 * (fabs(e) < M_PI / 2 ? fabs(sin(e)) : 1) / fmax(far, .3) + 1e-6; v = fmin(v, fmax(.5, .8 * fmin(P_[TURN_MAX] / bend, sqrt(P_[TURN_LAT] / bend)))); }
  double rise = b->hill[0] * cos(b->psi) + b->hill[1] * sin(b->psi), side = fabs(b->hill[1] * cos(b->psi) - b->hill[0] * sin(b->psi));
  v *= b->care * fmax(.3, 1 - P_[SLOW_UP] * fmax(0, rise) * 10 - P_[SLOW_DOWN] * fmax(0, -rise) * 10 - P_[SLOW_SIDE] * side * 10);
  double rm = fmin(P_[TURN_MAX], P_[TURN_LAT] / fmax(v, .5)), k = clip(b->steps / 6., 0, 1);
  double rd = clip(P_[TURN_K] * e, -rm, rm) * k * (1 - P_[SLOW_TURN] * b->slow);
  b->r += clip(rd - b->r, -P_[TURN_ACC] * DT, P_[TURN_ACC] * DT);
  b->vd += clip(v - b->vd, -(1 + b->ice) * P_[V_ACC] * DT, P_[V_ACC] * DT);
}
/* accelerations that bring a foot to tgt: 3 along the ground and up, 3 turning. land: this foot is the next to land */
static void think_swing(Think *b, const Swing *w, const double *f, cplx tgt, double rise, double ypsi, double sg, cplx uy, int land, double *A) {
  const double *P_ = b->p; double T = w->T, s = w->ph, rem = 1 - s, g[2] = {creal(tgt), cimag(tgt)}, a[3], th = M_PI * s, z, zv, za;
  cplx bow = -sg * XY(0, 1) * uy * (P_[BOW] + P_[BOW_TURN] * fmax(0, sg * b->r) + (land ? b->gap : 0)); double B2[2] = {creal(bow), cimag(bow)};
  double b0 = 16 * s * s * (1 - s) * (1 - s), b1 = 32 * s * (1 - s) * (1 - 2 * s) / T, b2 = 32 * (1 - 6 * s + 6 * s * s) / (T * T);
  double s0 = .5 - .5 * cos(th), s1 = .5 * M_PI / T * sin(th), s2 = rem > 0 ? .5 * (M_PI / T) * (M_PI / T) * cos(th) : 0;
  for (int i = 0; i < 2; i++) { double d = g[i] - w->from[i]; a[i] = d * s2 + B2[i] * b2 + P_[SW_KP] * (w->from[i] + d * s0 + B2[i] * b0 - f[i]) + P_[SW_KD] * (d * s1 + B2[i] * b1 - f[3+i]); }
  if (s < 1) {
    if (land) b->over = 0;
    double h_ = P_[LIFT];
    z = h_ * b0 - P_[DROP] * pow(s, 8); zv = (h_ * 32 * s * (1 - s) * (1 - 2 * s) - 8 * P_[DROP] * pow(s, 7)) / T; za = h_ * b2;
    z += w->from[2] * (1 - s) * (1 - s) * (1 - s) + rise * s0; zv += rise * s1; za += rise * s2;
  } else { b->over += DT; z = rise - P_[DROP] - P_[SEEK] * b->over; zv = -P_[SEEK]; za = 0; }
  if (land) z += b->stub;
  a[2] = clip(za + P_[SWZ_KP] * (z - f[2]) + P_[SWZ_KD] * (zv - f[5]), -150, 150);
  A[0] = a[0]; A[1] = a[1]; A[2] = a[2];
  double yf = atan2(f[9], f[6]);
  if (land) { cplx e = XY(f[0] - g[0], f[1] - g[1]) / turn(ypsi); b->fe[0] = creal(e); b->fe[1] = cimag(e); b->fe[2] = f[2] - z; }
  double dy = wrap(ypsi - w->yaw);
  double nx = -P_[TILT] * b->hill[0], ny = -P_[TILT] * b->hill[1], nz = 1 / sqrt(1 + nx * nx + ny * ny); nx *= nz; ny *= nz;          /* the sole lands as the ground lies */
  A[3] = P_[FT_KP] * (f[11] * nz - f[14] * ny) - P_[FT_KD] * f[15]; A[4] = P_[FT_KP] * (f[14] * nx - f[8] * nz) - P_[FT_KD] * f[16];
  A[5] = P_[FYAW_KP] * wrap(w->yaw + dy * s0 - yf) - P_[FYAW_KD] * (f[17] - dy * s1);
}
/* a weak knee shows as a body that rises less than its torques promised; a heavy load shows as two weak knees */
static void think_adapt(Think *b, double vz, const double *X, const double *q, double mass_) {
  if (b->mode != WALK) { b->nv = 0; return; }
  if (b->nv == 14) { memmove(b->vh, b->vh + 1, sizeof b->vh[0] * 13); b->nv = 13; }
  double pred = 0; for (int k = 0; k < 18; k++) pred += M[2][k] / mass_ * X[12 + k];
  b->vh[b->nv][0] = vz; b->vh[b->nv][1] = pred + h[2] / mass_ - 9.81; b->nv++;
  if (b->ts < .05 || b->nv < 14) return;
  int i = b->st; double tau = -X[3 + 6 * i];
  if (tau < 35 || q[3 + 6 * i] < .4) return;
  double m0 = (b->vh[0][0] + b->vh[1][0] + b->vh[2][0]) / 3, m1 = (b->vh[13][0] + b->vh[12][0] + b->vh[11][0]) / 3, sum = 0;
  for (int k = 1; k < 12; k++) sum += b->vh[k][1];
  double e = (m1 - m0) / (11 * DT) - sum / 11, g = e * mass_ * .4 * sin(q[3 + 6 * i] / 2) / fmax(tau, 60);
  double s = clip(b->kn[i] + .03 * clip(g, -.7, .7) * b->kn[i], .36, 1.1); b->kn[i] = s;
  double k = fmax(b->kn[0], b->kn[1]);
  if (k < .98 && fmin(b->kn[0], b->kn[1]) > .6 * k) b->mt = fmin(b->mt + .02 * (.98 - k) * mass_, 50);
  else if (k > 1.03 && b->mt > 31) b->mt = fmax(b->mt - .02 * (k - 1.03) * mass_, 31);
  b->kg[i] = 1 / s;
}

/* where a sole is and how it lies, from the pose alone: position 3, normal 3 */
static void think_sole(const double *S_, int leg, double *out) {
  double a[9], b[9], c[9], t[9], Q[9], p[3] = {S_[0], S_[1], S_[2]}, r[3]; const double *q = S_ + 12 + 6 * leg;
  rot(2, S_[8], a); rot(1, S_[7], b); rot(0, S_[6], c); mm(a, b, t); mm(t, c, Q);
  for (int j = 1; j < 7; j++) {
    double off[3] = {0, j == 1 ? (leg ? -.105 : .105) : 0, j == 1 ? -hipdrop : j == 4 || j == 5 ? -.4 : 0};
    mv(Q, off, r); for (int i = 0; i < 3; i++) p[i] += r[i];
    rot(axt[j], q[j - 1], a); mm(Q, a, t); memcpy(Q, t, sizeof Q);
  }
  for (int i = 0; i < 3; i++) { out[i] = p[i] - .06 * Q[3 * i + 2]; out[3 + i] = Q[3 * i + 2]; }
}
/* the slope under the robot, as rise per metre along x and y: a loaded sole lies on the ground, and a new footprint tells the height gained by a step */
static void think_feel(Think *b, const double *S_, const int *touch, const double *feet) {
  const double *f = feet + 18 * b->st; double *now = b->spot[1], *was = b->spot[0];
  b->rode += DT * S_[5];
  if (b->mode != WALK) { now[3] = was[3] = 0; return; }
  if (!touch[b->st] || b->flying || b->ts < .05 || b->ph > .85 || f[14] < .7) return;
  for (int k = 0; k < 2; k++) b->hill[k] += b->p[FEEL_SOLE] * (clip(-f[8 + 3 * k] / f[14], -.3, .3) - b->hill[k]);
  double seen[3] = {f[0], f[1], b->rode - S_[2]}; now[3]++;
  for (int k = 0; k < 3; k++) now[k] += (seen[k] - now[k]) / now[3];
  if (now[3] == 30 && was[3] > 0) {
    double dx = now[0] - was[0], dy = now[1] - was[1], d2 = dx * dx + dy * dy, miss = clip((now[2] - was[2] - b->hill[0] * dx - b->hill[1] * dy) / fmax(d2, .04), -.3, .3);
    b->hill[0] += b->p[FEEL_STEP] * miss * dx; b->hill[1] += b->p[FEEL_STEP] * miss * dy;
  }
}

/* a loaded sole that moves means ice: ask the floor for less, walk slower; b->ice fades, so the pace creeps back until it slips again */
static void think_slip(Think *b, const int *touch, const double *feet) {
  if (b->mode == WALK && touch[b->st] && !b->flying && b->ts > .06 && b->ph < .8) {
    const double *f = feet + 18 * b->st; b->slip += .1 * (hypot(f[3], f[4]) - b->slip);
    b->ice = clip(b->ice + DT * b->p[SLIP_UP] * fmax(0, b->slip - b->p[SLIP_AT]), 0, 1);
  } else b->slip *= .9;
  b->ice = fmax(0, b->ice - DT * b->p[SLIP_DOWN]);
}

static void think_choose(Think *b, const State *seen, double *u) {
  static const double LIM[12] = {90, 140, 180, 180, 110, 80, 90, 140, 180, 180, 110, 80};
  const double *P_ = b->p; State copy = *seen, *s_ = &copy; double S_[36], O_[46], F[48] = {0}, X[35], ft[2][18];
  think_tilt(b, s_);
  memcpy(S_, &s_->x, 12 * sizeof(double)); memcpy(S_ + 12, s_->q, 96); memcpy(S_ + 24, s_->dq, 96);
  double trunk[7] = {b->mt, 0, .20, 1.1, 1.0, .35, .06};
  if (P_[ANCHOR] > 0) { double o[6]; think_sole(S_, b->st, o); double high = S_[2] - o[2]; b->high = b->mode == INIT ? high : b->high + DT * S_[5]; if (b->mode != WALK || (s_->c[b->st] && !b->flying && b->ts > .05 && b->ph < .85)) b->high += P_[ANCHOR] * (high - b->high); S_[2] = s_->z = b->high; }          /* heights count from the standing sole */
  wbc_update(S_, trunk, O_);
  think_feel(b, S_, s_->c, O_ + 10);
  think_slip(b, s_->c, O_ + 10);
  int known = P_[MEASURE] == 1 && P_[STAMP] > 0 ? s_->age : -1;
  hear(&b->ear, s_->q, s_->c, known);
  if (P_[MEASURE] == 1) { b->p[AGE] = known >= 0 ? known : b->ear.age; b->p[TAU] = b->ear.tau; }          /* 1: predict over the measured delay, not over a guess */
  double T_ = P_[T0] * (1 + (P_[ICE_T] - 1) * b->ice), WID_ = P_[WID] * (1 + (P_[ICE_WID] - 1) * b->ice);
  if (P_[AGE] > 0 || P_[TAU] > 0) {
    double gain[12]; for (int j = 0; j < 12; j++) gain[j] = 1;
    gain[3] = 1 / b->kg[0]; gain[9] = 1 / b->kg[1];
    foresee(S_, s_->c, &b->said, gain, fmax(0, P_[AGE]), fmax(0, P_[TAU]), fmax(0, P_[AHEAD]));
    memcpy(&s_->x, S_, 12 * sizeof(double)); memcpy(s_->q, S_ + 12, 96); memcpy(s_->dq, S_ + 24, 96);
    wbc_update(S_, trunk, O_);
  }
  const double *com = O_, *cv = O_ + 3, *H = O_ + 6, *q = s_->q, *dq = s_->dq; double Mt = O_[9], yaw = s_->yaw;
  memcpy(ft, O_ + 10, sizeof ft);
  if (b->mode == INIT) { b->mode = STAND; b->ts = 0; b->z0 = s_->z; b->psi = yaw; b->st = 0; }
  b->ts += DT;
  if (s_->goal[0] != b->gx || s_->goal[1] != b->gy) { b->gx = s_->goal[0]; b->gy = s_->goal[1]; b->chase = 0; }
  if (b->mode == WALK) b->chase += DT, think_steer(b, wrap(atan2(s_->goal[1] - s_->y, s_->goal[0] - s_->x) - b->psi), hypot(s_->goal[0] - s_->x, s_->goal[1] - s_->y));
  else b->r = 0;
  b->psi += b->r * DT;
  int st = b->st, sw; double *g = b->hill, under = b->mode == WALK ? P_[PLANE] * (g[0] * (com[0] - ft[st][0]) + g[1] * (com[1] - ft[st][1])) : 0, zc = fmax(.3, com[2] - under), om = sqrt(9.81 / zc), T = T_, E = exp(om * T), vx, vy, zr = 0, ps = b->psi, sg = st == 0 ? 1 : -1;
  const double *s = ft[st];
  if (b->mode == STAND) { vx = cv[0]; vy = cv[1]; }
  else {                                             /* momentum about the stance sole */
    double mx = Mt * cv[0], my = Mt * cv[1], mz = Mt * cv[2], hx = H[0] - (s[1] * mz - s[2] * my), hy = H[1] - (s[2] * mx - s[0] * mz);
    vx = hy / (Mt * zc); vy = -hx / (Mt * zc);
  }
  cplx xi = XY(com[0] + vx / om, com[1] + vy / om), J1 = XY(0, 1), p = 0, err = 0;
  if (b->mode == STAND) {
    cplx d0 = turn(ps), mid = XY((ft[0][0] + ft[1][0]) / 2, (ft[0][1] + ft[1][1]) / 2), sp = XY(s[0], s[1]) + d0 * P_[CX], tgt = mid + d0 * P_[CX];
    double t1 = .35;
    if (b->ts > t1) tgt += (sp - J1 * sg * d0 * WID_ / (E + 1) - tgt) * clip((b->ts - t1) / .25, 0, 1);
    p = xi + (xi - tgt) * 1.5;
    cplx d = (p - mid) / d0; p = mid + d0 * XY(clip(creal(d), -.05, .11), clip(cimag(d), -.14, .14));
    double c = clip(b->ts / .5, 0, 1); c = c * c * (3 - 2 * c); zr = b->z0 + (P_[ZREF] - b->z0) * c;
    F[0] = F[1] = 1; F[9] = -1; F[27] = .13; F[28] = -.065; F[29] = .045;
    err = xi - tgt;
    if ((b->ts > t1 + .25 && fabs(cimag((xi - tgt) / d0)) < .02) || b->ts > 1.2) { b->mode = WALK; think_lift(b, ft); }
  }
  if (b->mode == WALK) {
    st = b->st; sw = 1 - st; s = ft[st]; sg = st == 0 ? 1 : -1; zr = P_[ZREF] + b->zup - b->low;
    cplx uf = turn(atan2(s[9], s[6])); double um = ps + b->r * (T / 2 - b->ts); cplx d0 = turn(um), rot = turn(b->r * T); double bl = WID_ / (E + 1);
    cplx b0 = d0 * (b->vd * T / (E - rot) - J1 * sg * bl); double cxl[2];
    for (int k = 0; k < 2; k++) cxl[k] = P_[CX] + (b->kn[k] < .72 ? .035 * b->weak : 0);
    cplx p0 = XY(s[0], s[1]) + uf * cxl[st]; double tc = fmin(b->ts, T);
    b->ph = fmin(b->ph + DT / b->Tn, 1); b->air[sw].ph = b->ph; if (b->flying) b->air[st].ph = fmin(b->air[st].ph + DT / b->air[st].T, 1);
    double rem = (1 - b->ph) * b->Tn, Tf = P_[FLY] * clip((b->vd - P_[FLY_FROM]) / .8, 0, 1) * (b->steps > 2); cplx x = xi;
    if (Tf > .005) {
      /* running: the last Tf seconds of a step have no foot on the ground, so the standing foot must carry more than the weight, and its push is
         stronger by as much. k and E: the mix of place and speed that grows by E from landing to landing whatever the foot does, as the capture point does in walking */
      double Ts = T - Tf, w = sqrt(9.81 * T / Ts / zc), c = cosh(w * Ts), h_ = sinh(w * Ts), a11 = c + Tf * w * h_, a12 = h_ / w + Tf * c, half = (a11 + c) / 2;
      E = half + sqrt(half * half - 1); double k = a12 / (E - c);
      if (b->flying) { double lx = H[0] - Mt * (com[1] * cv[2] - com[2] * cv[1]), ly = H[1] - Mt * (com[2] * cv[0] - com[0] * cv[2]); vx = cv[0] + ly / (Mt * zc); vy = cv[1] - lx / (Mt * zc); }
      bl = WID_ / (E + 1); b0 = d0 * (b->vd * T / (E - rot) - J1 * sg * bl);
      cplx at = XY(com[0], com[1]), v = XY(vx, vy); double push = b->flying ? 0 : fmax(0, rem - Tf), n_ = push > 0 ? 6 : 0; p = p0;
      for (int i = 0; i <= n_; i++) {
        double left = push * (n_ - i) / fmax(1, n_), cl = cosh(w * left), sl = sinh(w * left), fl = fmin(rem, Tf);
        cplx ar = at - p0, a_ = p0 + ar * cl + v * sl / w, v_ = ar * w * sl + v * cl, miss = a_ + v_ * (fl + k) - p0 - b0 * E;          /* at the landing, if the pressure stays where it is */
        if (i == 0) err = miss * pow(E, -(left + fl) / T);
        if (i == n_) { x = a_ + v_ * (fl + k); break; }
        cplx pp = think_cop(b, miss * pow(E, -(left + fl) / T), 0, p0, uf); if (i == 0) p = pp;
        double dt = push / n_, cd = cosh(w * dt), sd = sinh(w * dt); ar = at - pp; at = pp + ar * cd + v * sd / w; v = ar * w * sd + v * cd;
      }
      if (!b->flying && rem < Tf && b->ts > .08) { think_leave(b, st, ft[st], T + Tf); b->flying = 1; }
    } else {
    cplx xr = p0 + b0 * exp(om * tc); err = xi - xr; p = think_cop(b, xi, xr, p0, uf);                             /* roll the balance forward to touchdown */
    if (rem > 0) { double h_ = rem / 6, eh = exp(om * h_); for (int i = 0; i < 6; i++) { cplx pp = think_cop(b, x, p0 + b0 * exp(om * (tc + i * h_)), p0, uf); x = pp + (x - pp) * eh; } } }
    cplx b1 = d0 * rot * (b->vd * T / (E - rot) + J1 * sg * bl), tgt = x - b1; double ypsi = um + b->r * T; cplx uy = turn(ypsi);
    tgt -= uy * (cxl[sw] + b->bx);
    if (b->ts <= .05 && .05 < b->ts + DT && b->steps > 1) b->bx = clip(b->bx - P_[STEP_FIX] * creal(err / d0), -.03, .12);
    tgt = b->tg = b->tgset ? b->tg + (tgt - b->tg) * P_[STEP_FILT] : tgt; b->tgset = 1;
    /* keep the feet apart and within reach */
    cplx foot = XY(s[0], s[1]), d = (tgt - foot) / d0; double dr = creal(d), lat = -sg * cimag(d);
    lat = clip(lat, P_[LAT_MIN] - .12 * clip((dr - .28) / .15, 0, 1), .58);
    double lat0 = -sg * cimag((XY(b->air[sw].from[0], b->air[sw].from[1]) - foot) / d0);
    b->gap = clip(.165 - .5 * (lat + lat0), 0, .12);
    double own = Tf > .005 && b->steps > 3 ? T + Tf : T;          /* a runner's foot is in the air for longer than a step takes */
    b->Tn = clip(own * (1 - P_[QUICK_LONG] * fmax(0, dr - P_[LONG]) - P_[QUICK_WIDE] * fmax(0, lat - P_[WIDE])), .80 * own, own) * (1 - (b->kn[st] < .72 ? .13 * b->weak : 0));
    b->low += (clip(P_[SINK_K] * (dr - P_[SINK_FROM]), 0, P_[SINK_MAX]) - b->low) * DT / .04;
    double hipx = creal((XY(s_->x + s_->vx * rem, s_->y + s_->vy * rem) - foot) / d0), rise = P_[UP] * (g[0] * creal(tgt - foot) + g[1] * cimag(tgt - foot)), zh = fmin(s_->z - under, zr) + P_[PLANE] * rise * .5 - rise - .135;
    double rmax = hipx + sqrt(fmax(P_[REACH] * P_[REACH] - zh * zh, .04));
    tgt = foot + XY(clip(dr, -.6, clip(rmax, .45, P_[REACH_MAX])), -sg * lat) * d0;
    rise = P_[UP] * (g[0] * creal(tgt - foot) + g[1] * cimag(tgt - foot));
#ifdef LOOK        /* one line per tick for tools/pace.py */
    double most = 0; int which = 0; for (int j = 0; j < 12; j++) if (fabs(b->u[j]) > most) { most = fabs(b->u[j]); which = j; }
    fprintf(stderr, "%d %d %.3f %.2f %.3f %.3f %.3f %.3f %.3f %.3f %.3f %.2f %d %.3f %.3f %.3f\n", b->steps, st, b->ts, b->ph, b->vd, vx * cos(ps) + vy * sin(ps), dr, clip(rmax, .45, P_[REACH_MAX]), creal((XY(ft[sw][0], ft[sw][1]) - foot) / d0), ft[sw][2], creal(err / d0), most, which, s_->z, hipx, b->em);
#endif
    b->stub += DT / .03 * ((s_->c[sw] && b->ph > .2 && b->ph < .6 ? P_[STUB] : b->ph < .7 ? b->stub : 0) - b->stub);          /* a toe that hits something on its way goes over it */
    b->air[sw].T = b->Tn;
    think_swing(b, b->air + sw, ft[sw], tgt, rise, ypsi, sg, uy, 1, F + 10);
    if (b->flying) {
      cplx next = tgt + d0 * rot * (b->vd * T + J1 * sg * WID_);
      think_swing(b, b->air + st, ft[st], next, P_[UP] * (g[0] * creal(next - foot) + g[1] * cimag(next - foot)), ypsi, -sg, uy, 0, F + 41); F[40] = st + 1;
    }
    F[st] = !b->flying; F[sw] = 0; F[9] = sw; F[27] = P_[TOE]; F[28] = -P_[HEEL]; F[29] = P_[HALF];
    if ((s_->c[sw] && (b->ph > P_[TOUCH] || (b->ph > .6 && hypot(b->fe[0], b->fe[1]) < .22))) || b->ts > T + .15) { if (b->spot[1][3] >= 30) memcpy(b->spot[0], b->spot[1], sizeof b->spot[0]); else b->spot[0][3] = 0; b->spot[1][3] = 0; b->st = sw; b->steps++; if (P_[ANCHOR] > 0) { double up = g[0] * (ft[sw][0] - s[0]) + g[1] * (ft[sw][1] - s[1]); b->high -= up; ft[st][2] -= up; ft[sw][2] -= up; for (int k = 0; k < 2; k++) b->air[k].from[2] -= up; }          /* the new sole is taken to stand where the slope says, until it lies flat and can be measured */ think_lift(b, ft); }
  }
  double em = b->mode == WALK && b->ts > .02 ? clip((cabs(err) - P_[EM_FROM]) / P_[EM_OVER], 0, 1) : 0;
  b->em = fmax(em, b->em - DT / .15); b->slow = fmax(b->em, b->slow - DT / 1.2);
  /* trunk */
  double cy = cos(yaw), sy = sin(yaw), cr = cos(s_->roll), sr = sin(s_->roll), cp = cos(s_->pitch), sp_ = sin(s_->pitch);
  double a1 = s_->wy * sr + s_->wz * cr, wyy = s_->wy * cr - s_->wz * sr, wxx = cp * s_->wx + sp_ * a1, wzz = -sp_ * s_->wx + cp * a1;
  double ar = -P_[TR_KP] * s_->roll - P_[TR_KD] * wxx, ap = P_[TR_KP] * (P_[LEAN] - s_->pitch) - P_[TR_KD] * wyy;
  F[2] = cy * ar - sy * ap; F[3] = sy * ar + cy * ap; F[4] = P_[YAW_KP] * wrap(b->psi - yaw) + P_[YAW_KD] * (b->r - wzz);
  double dz = com[2] - s_->z; if (!b->zoset) { b->zo = dz; b->zoset = 1; } b->zo += (dz - b->zo) * DT / .3;
  double bz = 0, bv = 0, ba = 0;
  if (b->mode == WALK) {
    double Tf = P_[BOUNCE] * P_[FLY] * clip((b->vd - P_[FLY_FROM]) / .8, 0, 1) * (b->steps > 2), Ts = T - Tf, t = fmin(b->ts, Ts);          /* land falling, leave rising */
    ba = 9.81 * Tf / Ts; bv = ba * t - 9.81 * Tf / 2; bz = ba * t * t / 2 - 9.81 * Tf / 2 * t;
  }
  F[5] = clip(ba + P_[Z_KP] * (zr + bz + under + b->zo - com[2]) - P_[Z_KD] * (cv[2] - bv - (b->mode == WALK ? P_[PLANE] * (g[0] * cv[0] + g[1] * cv[1]) : 0)), -6, 8 + ba);
  F[38] = P_[NORMAL] * g[0]; F[39] = P_[NORMAL] * g[1];
  for (int l = 0; l < 2; l++) { double qk = q[3 + 6*l], dk = dq[3 + 6*l], a = dk < 0 ? dk * dk / (2 * fmax(qk - .05, .03)) : 0; F[31 + 2*l] = a > 50 ? a : qk < P_[KNEE_AT] ? 400 * (P_[KNEE_AT] - qk) - 40 * dk : -1e4; }
  F[6] = creal(p); F[7] = cimag(p); F[8] = P_[MU] + (P_[ICE_MU] - P_[MU]) * b->ice; F[16] = b->kg[0]; F[17] = b->kg[1];
  F[18] = P_[W_TRUNK] - P_[W_TRUNK_EM] * b->em; F[19] = b->flying ? 0 : P_[W_Z]; F[20] = P_[W_SW] + P_[W_SW_EM] * b->em; F[21] = P_[W_COP]; F[22] = P_[W_SWROT];
  F[32] = b->ph < .55 ? P_[W_SWZ0] : P_[W_SWZ1]; F[25] = P_[W_FOOT]; F[26] = P_[FOOT_KD]; F[30] = P_[W_YAW]; F[36] = P_[REG_Q]; F[37] = P_[REG_F];
  if (wbc_solve(F, X) < 0) { memcpy(u, b->u, sizeof b->u); return; }                /* no answer: go on with the last command */
  think_adapt(b, cv[2], X, q, Mt);
#ifdef LOOK
  if (b->mode == WALK) { double cf = cos(ps), sf = sin(ps); fprintf(stderr, "F %d %.3f %.3f %.3f %.0f %.3f %.3f %.3f %.3f %.3f %.3f\n", b->steps, b->ts, (F[6]-ft[b->st][0])*cf+(F[7]-ft[b->st][1])*sf, (X[33]-ft[b->st][0])*cf+(X[34]-ft[b->st][1])*sf, X[30]+X[31], F[5], X[14]*0+com[2], cv[0]*cf+cv[1]*sf, s_->pitch, (com[0]-ft[b->st][0])*cf+(com[1]-ft[b->st][1])*sf, atan2(-ft[b->st][8]*cf-ft[b->st][11]*sf, 1)); }
#endif
  for (int j = 0; j < 12; j++) u[j] = b->u[j] = clip(X[j] / LIM[j] * (j == 3 ? b->kg[0] : j == 9 ? b->kg[1] : 1), -1, 1);
}
static void think_act(Think *b, const State *seen, double *u) {
  think_choose(b, seen, u); say(&b->said, u, fmax(0, b->p[TAU]), b->p[FORCE]); spoke(&b->ear, u);
}
