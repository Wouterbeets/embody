/* The part alone, without a body or a world: cc -O2 -o /tmp/hear_check hear_check.c -lm && /tmp/hear_check
   Four ankles below a swinging shank, with a known delay, noisy senses and commands that react to what is seen and jump
   every 0.14 s as at the start of a swing. Every delay up to 20 ms must be
   measured to 1 ms (sum of both parts); a body that stands still must keep its first guess. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NV 18
static double M[NV][NV], h[NV], qd18[NV];             /* what wbc_update() gives in the real body */
#include "hear.h"

static double noise(double s) { double a = 0; for (int i = 0; i < 12; i++) a += rand() / (double)RAND_MAX; return s * (a - 6); }
static double run(int age, double tau, double *out) {
  static double seen[1500][NV]; const double own = .087, pull = .02, damping = 1.8;
  double v[NV] = {0}, m[4] = {0}, u[12] = {0}, q[12] = {0}, part = tau > 0 ? 1 - exp(-2 / tau) : 1; int lifted[2] = {0, 0};
  Hear e; hear_init(&e, 2.5, 5);
  for (int j = 0; j < 4; j++) { int r = 6 + ANKLE[j], knee = j < 2 ? 9 : 15; M[r][r] = own; M[r][knee] = pull; }
  for (int t = 0; t < 1500; t++) {
    for (int d = 0; d < NV; d++) seen[t][d] = v[d] + noise(.015);
    memcpy(qd18, seen[t > age ? t - age : 0], sizeof qd18); for (int d = 0; d < NV; d++) h[d] = damping * qd18[d];
    hear(&e, q, lifted);
    for (int j = 0; j < 4; j++) u[ANKLE[j]] = ((t + 17 * j) / 70 % 2 ? .06 : -.06) - .02 * qd18[6 + ANKLE[j]];
    spoke(&e, u);
    double was[2] = {v[9], v[15]}; v[9] = 6 * sin(.05 * t); v[15] = 6 * cos(.05 * t);
    for (int j = 0; j < 4; j++) {
      int r = 6 + ANKLE[j]; m[j] += part * (u[ANKLE[j]] - m[j]);
      v[r] += (.002 * (ANKLE_GEAR[j] * m[j] - damping * v[r]) - pull * (v[j < 2 ? 9 : 15] - was[j / 2])) / own;
    }
  }
  out[0] = e.age; out[1] = e.tau; return e.age * 2 + e.tau;
}
int main(void) {
  const double taus[] = {0, 2, 5, 8, 10}; int bad = 0; double o[2], worst = 0;
  for (int a = 0; a <= 5; a++) for (int k = 0; k < 5; k++) {
    double off = fabs(run(a, taus[k], o) - 2 * a - taus[k]); worst = fmax(worst, off);
    if (off > 1) { bad++; printf("age %d ticks, motors %.0f ms: heard %.0f and %.1f\n", a, taus[k], o[0], o[1]); }
  }
  Hear quiet; hear_init(&quiet, 2.5, 5); double z[12] = {0}; int floor_[2] = {1, 1};
  for (int t = 0; t < 1000; t++) { hear(&quiet, z, floor_); spoke(&quiet, z); }
  if (quiet.age != 2.5 || quiet.tau != 5) { bad++; puts("a body that stands still changed its guess"); }
  printf("%s: worst error %.2f ms over 30 delays\n", bad ? "FAILED" : "ok", worst);
  return bad > 0;
}
