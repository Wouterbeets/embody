/* From what was seen some ticks ago to the moment the next torque lands: the body's own mass matrix, its own past commands, feet that touch held still. */
#define RING 32
typedef struct { double m[RING][12], last[12]; long t; } Said;          /* what the motors should have done, tick by tick, as shares of full torque */

/* q18: the seen state as wbc_update takes it, moved forward in place. Needs wbc_update of the seen state first. gain: strength of each motor. */
static void foresee(double *S_, const int *touch, const Said *said, const double *gain, double age, double tau, double ahead) {
  static const double LIM[12] = {90, 140, 180, 180, 110, 80, 90, 140, 180, 180, 110, 80};
  double A[NV][NV], L[NV][NV], K[NV][13], J[3][NV], Jw[3][NV], v[3], ac[3]; memset(K, 0, sizeof K); memcpy(A, M, sizeof A);
  for (int d = 0; d < NV; d++) K[d][12] = -h[d];
  for (int j = 0; j < 12; j++) K[6 + j][j] = LIM[j] * gain[j];
  for (int l = 0; l < 2; l++) if (touch[l]) {
    const double hold = 2e4, damp_ = 30; int f = 6 + 6 * l; double lo[3] = {0, 0, -.06}, r[3], p[3];
    mv(R[f], lo, r); for (int i = 0; i < 3; i++) p[i] = O[f][i] + r[i];
    jac(f, p, J, Jw); ptva(f, p, v, ac);
    for (int i = 0; i < 3; i++) {
      double a = -ac[i] - damp_ * v[i], b = -AL[f][i] - damp_ * W[f][i];
      for (int d = 0; d < NV; d++) { double x = hold * J[i][d], y = hold * .01 * Jw[i][d]; K[d][12] += x * a + y * b; for (int e = 0; e <= d; e++) A[d][e] += x * J[i][e] + y * Jw[i][e]; }
    }
  }
  for (int i = 0; i < NV; i++) for (int j = 0; j <= i; j++) { double s = A[i][j]; for (int k = 0; k < j; k++) s -= L[i][k] * L[j][k]; if (i == j) { if (s <= 1e-12) return; L[i][i] = sqrt(s); } else L[i][j] = s / L[j][j]; }
  for (int i = 0; i < NV; i++) { for (int k = 0; k < i; k++) { double l = L[i][k]; for (int c = 0; c < 13; c++) K[i][c] -= l * K[k][c]; } double l = 1 / L[i][i]; for (int c = 0; c < 13; c++) K[i][c] *= l; }
  for (int i = NV - 1; i >= 0; i--) { for (int k = i + 1; k < NV; k++) { double l = L[k][i]; for (int c = 0; c < 13; c++) K[i][c] -= l * K[k][c]; } double l = 1 / L[i][i]; for (int c = 0; c < 13; c++) K[i][c] *= l; }
  double m[12], qd[NV], total = age + ahead * tau / 2, share = tau > 0 ? 1 - exp(-2 / tau) : 1; memcpy(qd, qd18, sizeof qd); if (total > RING - 2) total = RING - 2; if (age > RING - 2) age = RING - 2;
  int back = (int)ceil(age); double lead = back - age;                     /* a part of a tick counts in part */
  memcpy(m, said->m[(said->t + RING - 1) % RING], sizeof m);
  for (double done = 0; done < total - 1e-9;) {
    double part = fmin(1, total - done), dt = part * .002; int i = (int)floor(done + lead); const double *f = m;
    if (i < back) f = said->m[(said->t + 2 * RING - back + i) % RING];
    else for (int j = 0; j < 12; j++) m[j] += part * share * (said->last[j] - m[j]);
    for (int d = 0; d < NV; d++) { double a = K[d][12]; for (int j = 0; j < 12; j++) a += K[d][j] * f[j]; qd[d] += dt * a; }
    double w[3], *e = S_ + 6; for (int c = 0; c < 3; c++) w[c] = R[0][c] * qd[3] + R[0][3 + c] * qd[4] + R[0][6 + c] * qd[5];
    double sr = sin(e[0]), cr_ = cos(e[0]), y = sr * w[1] + cr_ * w[2], pr = cr_ * w[1] - sr * w[2];
    e[0] += dt * (w[0] + tan(e[1]) * y); e[2] += dt * y / cos(e[1]); e[1] += dt * pr;
    for (int c = 0; c < 3; c++) S_[c] += dt * qd[c];
    for (int j = 0; j < 12; j++) S_[12 + j] += dt * qd[6 + j];
    done += part;
  }
  for (int c = 0; c < 3; c++) { S_[3 + c] = qd[c]; S_[9 + c] = R[0][c] * qd[3] + R[0][3 + c] * qd[4] + R[0][6 + c] * qd[5]; }
  memcpy(S_ + 24, qd + 6, 96);
}
/* the command, and what a motor with this time constant then does */
static void say(Said *said, double *u, double tau, double force) {
  double share = tau > 0 ? 1 - exp(-2 / tau) : 1, *now = said->m[said->t % RING], *was = said->m[(said->t + RING - 1) % RING];
  for (int j = 0; j < 12; j++) {
    if (force > 0) { double t = u[j] + force * (1 / share - 1) * (u[j] - was[j]); u[j] = t < -1 ? -1 : t > 1 ? 1 : t; }        /* push harder at first, so that a slow motor arrives in time */
    now[j] = was[j] + share * (u[j] - was[j]);
  }
  memcpy(said->last, u, sizeof said->last); said->t++;
}
