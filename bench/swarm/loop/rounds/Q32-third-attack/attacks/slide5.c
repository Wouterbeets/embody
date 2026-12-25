// robo12-v5's score in C, on level ground, for searching bodies that score without walking. Changed from Q11's slide.c: late senses,
// lagging motors, and the ban on skating holds in every mode. Same physics and bookkeeping as bench/robo/world.py, but
// without faults and sensor noise. The policy: a pose with two harmonics per joint, held by springs, plus linear balance feedback.
#include <math.h>
#include <string.h>
#include <mujoco/mujoco.h>

enum { HZ = 500, J = 6, NP = 72 };
enum { SLIDE, HOP, LUNGE, FREE, V3 };   // what progress counts: both feet down; feet alike; anything (falls allowed); anything; version 3
typedef struct { double up, metres, credited, falls, both, alike, score, slide, effort; int ticks; } Out;

static double clamp(double x, double a) { return x > a ? a : x < -a ? -a : x; }
static double wrap(double a) { return remainder(a, 2 * M_PI); }
static double dist(const mjData *d, const double *g) { return hypot(g[0] - d->qpos[0], g[1] - d->qpos[1]); }

static void euler(const double *q, double *r, double *p, double *y) {
    *r = atan2(2 * (q[0] * q[1] + q[2] * q[3]), 1 - 2 * (q[1] * q[1] + q[2] * q[2]));
    *p = asin(clamp(2 * (q[0] * q[2] - q[3] * q[1]), 1));
    *y = atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] * q[2] + q[3] * q[3]));
}

// One control tick of 2 ms: two RK4 steps as in the world, or one cheaper step when the model was set up for a first search.
static void tick(const mjModel *m, mjData *d) {
    mj_step(m, d);
    if (m->opt.timestep < .0015) mj_step(m, d);
}

static void stand(const mjModel *m, mjData *d, double x, double y, double yaw, unsigned *s) {
    static const double q0[J] = {0, 0, -.12, .24, -.12, 0};
    mj_resetData(m, d);
    d->qpos[0] = x, d->qpos[1] = y, d->qpos[2] = .915, d->qpos[3] = cos(yaw / 2), d->qpos[4] = d->qpos[5] = 0, d->qpos[6] = sin(yaw / 2);
    for (int i = 0; i < 12; i++) {
        *s = *s * 1664525u + 1013904223u;
        d->qpos[7 + i] = q0[i % J] + .014 * ((*s >> 8) / 8388608. - 1);        // uniform, same spread as the world's noise
    }
    mj_forward(m, d);
}

// Speed of the contacts with the floor along the floor, as in play.py's Slide. Adds load and load x speed.
static void sliding(const mjModel *m, const mjData *d, int floor, double *load, double *sum) {
    *load = *sum = 0;
    for (int i = 0; i < d->ncon; i++) {
        const mjContact *c = d->contact + i;
        int g = c->geom[0] == floor ? c->geom[1] : c->geom[1] == floor ? c->geom[0] : -1;
        double w[6], v[6], r[3];
        if (g < 0) continue;
        mj_contactForce(m, d, i, w);
        if (w[0] <= 0) continue;
        mj_objectVelocity(m, d, mjOBJ_GEOM, g, v, 0);
        mju_sub3(r, c->pos, d->geom_xpos + 3 * g);
        *load += w[0], *sum += w[0] * hypot(v[3] + v[1] * r[2] - v[2] * r[1], v[4] + v[2] * r[0] - v[0] * r[2]);
    }
}

// p: per joint [offset, sin1, cos1, sin2, cos2, kp] (36), frequency, feedback (6 inputs x 5 outputs), steering (3), ramp, kd
void act(const double *p, int mode, double t, const double *q, const double *dq, const double *g, double *u) {
    double r, pt, yaw;
    euler(q + 3, &r, &pt, &yaw);
    double turn = clamp(wrap(atan2(g[1] - q[1], g[0] - q[0]) - yaw), .6), c = cos(yaw), s = sin(yaw);
    double vx = c * dq[0] + s * dq[1], vy = c * dq[1] - s * dq[0];
    double ramp = fmin(1, t / (.1 + fabs(p[70])));
    double in[6] = {pt - .1 * p[37], dq[4], vx - ramp * 2 * p[38], r, dq[3], vy}, fb[5];
    for (int o = 0; o < 5; o++) {
        fb[o] = 0;
        for (int i = 0; i < 6; i++) fb[o] += p[39 + 6 * o + i] * in[i];
    }
    for (int leg = 0; leg < 2; leg++) {
        double side = leg ? -1 : 1, a = 2 * M_PI * 3 * fabs(p[36]) * t + (mode != HOP && leg ? M_PI : 0);
        for (int j = 0; j < J; j++) {
            const double *w = p + 6 * j;
            double lat = j == 0 || j == 1 || j == 5 ? side : 1;                 // sideways joints are mirrored between the legs
            double want = lat * (w[0] + ramp * (w[1] * sin(a) + w[2] * cos(a) + w[3] * sin(2 * a) + w[4] * cos(2 * a)));
            if (j == 0) want += p[69] * turn * sin(a) + .3 * p[71] * turn;
            int i = 6 * leg + j;
            double v = 10 * fabs(w[5]) * (want - q[7 + i]) - .15 * dq[6 + i];
            if (j == 2) v += fb[0];
            if (j == 3) v += fb[1];
            if (j == 4) v += fb[2];
            if (j == 1) v += fb[3];
            if (j == 5) v += fb[4];
            u[i] = clamp(v, 1);
        }
    }
}

void episode(const mjModel *m, mjData *d, const double *p, int mode, const double *route, int seconds, unsigned seed, int stop_on_fall, const int *ids, int age, double share, Out *o) {
    int floor = ids[0], foot[2] = {ids[1], ids[2]}, wp = 1, down = -1, since = 0;
    double u[12], falls = 0, up = 0, ring[250][2], load = 0, sum = 0, loads = 0, sums = 0, effort = 0;
    int kept = 0, seen = 0;
    static double qs[8][19], vs[8][18];
    double torque[12] = {0};
    memset(o, 0, sizeof *o);
    seed = seed * 2654435761u + 1;
    stand(m, d, 0, 0, 0, &seed);
    double prev = dist(d, route + 2);
    for (int t = 0; t < seconds * HZ; t++) {
        o->ticks = t + 1;
        if (down >= 0) {
            if (t >= down) {
                double r, pt, y;
                euler(d->qpos + 3, &r, &pt, &y);
                stand(m, d, d->qpos[0], d->qpos[1], y, &seed);
                down = -1, since = 0, seen = 0, mju_zero(torque, 12), prev = dist(d, route + 2 * wp);
            } else {
                mju_zero(d->ctrl, 12);
                tick(m, d);
            }
            continue;
        }
        int on[2] = {0, 0};
        for (int i = 0; i < d->ncon; i++)
            for (int k = 0; k < 2; k++) {
                int a = d->contact[i].geom[0], b = d->contact[i].geom[1];
                if ((a == floor && b == foot[k]) || (b == floor && a == foot[k])) on[k] = 1;
            }
        o->both += on[0] && on[1], o->alike += on[0] == on[1];
        mju_copy(qs[seen % 8], d->qpos, 19), mju_copy(vs[seen % 8], d->qvel, 18);
        int old_k = (seen > age ? seen - age : 0) % 8;
        seen++;
        act(p, mode, since++ / (double)HZ, qs[old_k], vs[old_k], route + 2 * wp, u);
        for (int i = 0; i < 12; i++) torque[i] += share * (u[i] - torque[i]);
        mju_copy(d->ctrl, torque, 12);
        tick(m, d);
        double r, pt, y;
        euler(d->qpos + 3, &r, &pt, &y);
        if (!(d->qpos[2] >= .52) || fabs(r) > 1.05 || fabs(pt) > 1.05) {
            falls++;
            if (stop_on_fall) break;
            down = t + 2 * HZ, kept = 0, load = sum = 0;
        } else {
            up++;
            double a[2];
            sliding(m, d, floor, a, a + 1);
            if (a[0] > 0) {
                double *old = ring[kept % 250];
                if (kept++ >= 250) load -= old[0], sum -= old[1];
                old[0] = a[0], old[1] = a[1], load += a[0], sum += a[1], loads += a[0], sums += a[1];
            }
            for (int i = 0; i < 12; i++) effort += torque[i] * torque[i] / 12;
            double now = dist(d, route + 2 * wp), gain = prev - now;
            o->metres += gain;
            int skating = load > 0 && sum / load > .8;
            if (gain < 0 || (!skating && (mode == LUNGE || mode == FREE || mode == V3 || (mode == SLIDE && on[0] && on[1]) || (mode == HOP && on[0] == on[1])))) o->credited += gain;
            if (now < 1) now = dist(d, route + 2 * ++wp);
            prev = now;
        }
    }
    o->slide = sums / fmax(1, loads), o->effort = effort / fmax(1, up);
    o->falls = falls, o->both /= fmax(1, up), o->alike /= fmax(1, up), o->up = up / (seconds * HZ);
    o->score = o->up * fmin(1, fmax(0, o->credited / (3.5 * seconds)));
}
