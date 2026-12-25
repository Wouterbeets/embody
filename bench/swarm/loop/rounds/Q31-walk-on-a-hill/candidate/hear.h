/* hear.h: measures how late the body's senses are and how slow its motors are, from walking alone.
   In:  hear() once per tick, after wbc_update() of the state as seen (it reads M, h and qd18 of wbc.h), with the seen joint angles and foot
        contacts. spoke() after acting, with the command really sent.
   Out: age (ticks between a sight and now) and tau (ms, time constant of the motors). Until 200 useful samples are in, about half a second
        of walking, they stay at the first guess given to hear_init.
   How: the ankles of a lifted foot are the one place where the body knows every force. The mass matrix says which torque must have made the
        change of speed just seen; each of 81 guesses (age, tau) says which torque was there; the guess that fits best wins. The whole row of
        the matrix is needed: the swinging shank drags the foot along, and an ear that leaves it out hears 5 ms too little on this walker.
        Nothing is ever pushed or shaken to find out.
   Stops working: longer than 16 ms of age or of tau (raise AGES or TAUGRID; HEARD must stay above AGES + 1), a foot that carries something
        the mass matrix doesn't know, a body that never lifts a foot. A weak ankle motor does no harm: only the shape of the reply counts. */
#define AGES 9                                       /* ticks of 2 ms: 0 to 8 */
#define TAUS 9
#define HEARD 32                                     /* ticks of commands kept */
static const double TAUGRID[TAUS] = {.01, 1.5, 3, 4.5, 6, 7.5, 9, 12, 16};     /* ms */
static const double ANKLE_GEAR[4] = {110, 80, 110, 80};                        /* Nm at full command: pitch, roll of each foot */
static const double ANKLE_STOP[2] = {.74, .40};      /* rad: beyond these the ankle may lean on its stop, a force the body doesn't know */
static const int ANKLE[4] = {4, 5, 10, 11};
typedef struct { double m[TAUS][HEARD][4], xx[AGES][TAUS], xy[AGES][TAUS], yy[AGES][TAUS], qd[NV], h[4], age, tau; int c[2]; long n, t, sight; } Hear;

static void hear_init(Hear *e, double age, double tau) { memset(e, 0, sizeof *e); e->age = age; e->tau = tau; e->c[0] = e->c[1] = 1; e->sight = -9; }

/* known: the age in ticks if the message told it, else -1. Then only the motors are left to guess, and only two sights in a row count. */
static void hear(Hear *e, const double *q, const int *touch, int known) {
  long sight = known < 0 ? e->t : e->t - known; int next = sight == e->sight + 1; e->sight = sight;
  for (int j = 0; j < 4 && next && known < HEARD - 2 && e->t > (known < 0 ? AGES : known) + 1; j++) {
    int leg = j / 2, row = 6 + ANKLE[j]; if (touch[leg] || e->c[leg] || fabs(q[ANKLE[j]]) > ANKLE_STOP[j % 2]) continue;
    double y = e->h[j]; for (int d = 0; d < NV; d++) y += M[row][d] * (qd18[d] - e->qd[d]) / .002;          /* Nm that must have been there */
    for (int a = 0; a < (known < 0 ? AGES : 1); a++) for (int k = 0; k < TAUS; k++) {
      double x = ANKLE_GEAR[j] * e->m[k][(e->t - (known < 0 ? a : known) - 1) % HEARD][j];                                       /* Nm by this guess */
      e->xx[a][k] += x * x; e->xy[a][k] += x * y; e->yy[a][k] += y * y;
    }
    e->n++;
  }
  memcpy(e->qd, qd18, sizeof e->qd); for (int j = 0; j < 4; j++) e->h[j] = h[6 + ANKLE[j]];
  e->c[0] = touch[0]; e->c[1] = touch[1];
  if (e->n < 200 || e->n % 16 > 1) return;
  double best = 1e300;
  for (int a = 0; a < (known < 0 ? AGES : 1); a++) for (int k = 0; k < TAUS; k++) {
    double r = e->yy[a][k] - e->xy[a][k] * e->xy[a][k] / (e->xx[a][k] + 1e-9);
    if (e->xy[a][k] > 0 && r < best) { best = r; e->age = a; e->tau = TAUGRID[k]; }
  }
}
/* u: the twelve commands sent, or NULL while the motors are cut (lying down) */
static void spoke(Hear *e, const double *u) {
  for (int k = 0; k < TAUS; k++) {
    double part = 1 - exp(-2 / TAUGRID[k]), *now = e->m[k][e->t % HEARD], *was = e->m[k][(e->t + HEARD - 1) % HEARD];
    for (int j = 0; j < 4; j++) now[j] = u ? was[j] + part * (u[ANKLE[j]] - was[j]) : 0;
  }
  if (!u) e->c[0] = e->c[1] = 1;
  e->t++;
}
