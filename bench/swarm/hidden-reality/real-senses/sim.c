// One walking trial of the 29-motor G1 in C: MuJoCo, the walking network, and everything that can differ between two worlds.
// Two entry points: trial() plays a closed-loop walk and logs what the robot senses; replay() restarts the simulator
// from logged moments and returns how far its prediction is from what was sensed next.
// The policy code follows bench/swarm/loop/rounds/Q06-g1-tune-the-net/tools/fastg1.c.
#include <math.h>
#include <string.h>
#include <mujoco/mujoco.h>

enum { NB = 29, NOBS = 105, DEC = 10, MAXGOALS = 4, MAXDELAY = 32, NLOG = 103, NRES = 67 };

int loco_mlp(const float *w, const int *dims, int layers, const float *x, float *y);

typedef struct {
    int qa[NB], va[NB], aa[NB], torso, foot[2];
    double lo[NB], hi[NB], tmax[NB], rated[NB];
    const double *base_mass, *base_inertia, *base_ipos, *base_friction, *base_solref, *base_damping, *base_frictionloss;
} Robot;

typedef struct {
    const float *w;
    int dims[5], pad_;
    double q0[NB], scale[NB], kp[NB], kd[NB];
} Net;

// What a world is made of. The learner's simulator has the first block only; the second stays at zero there.
typedef struct {
    double strength[NB], delay, payload, pay_x, pay_y, grip, stick, damping;
    double lag, heat, soft, backlash, droop, slope_x, slope_y, late_senses, encoder[NB];
} World;

typedef struct {
    int ticks, quiet, seg, ngoals, push_at, seed;
    double goals[MAXGOALS][3], push[2], q[NB], noise;
} Trial;

typedef struct { double score, sensed_score, effort; int t, fell; } Result;

static double rnd(double x, double p) { return rint(x * p) / p; }
static double clampd(double x, double lo, double hi) { return x < lo ? lo : x > hi ? hi : x; }

typedef struct { unsigned long long s; } Rng;
static double uni(Rng *r) {
    unsigned long long z = (r->s += 0x9E3779B97F4A7C15ull);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull, z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return ((z ^ (z >> 31)) >> 11) * 0x1.0p-53;
}
static double gauss(Rng *r) { return sqrt(-2 * log(uni(r) + 1e-300)) * cos(2 * M_PI * uni(r)); }

typedef struct { double quat[4], vel[3], ang[3], z, fn[2], q[NB], dq[NB]; } Obs;
typedef struct { const Net *net; int k, primed; double prev[NB], tgt[NB], phase; } Runner;

static void build(mjModel *m, const Robot *rb, const World *w) {
    int b = rb->torso;
    memcpy(m->body_mass, rb->base_mass, sizeof(double) * m->nbody);
    memcpy(m->body_inertia, rb->base_inertia, sizeof(double) * 3 * m->nbody);
    memcpy(m->body_ipos, rb->base_ipos, sizeof(double) * 3 * m->nbody);
    double m0 = rb->base_mass[b], m1 = m0 + w->payload;
    m->body_mass[b] = m1;
    m->body_ipos[3 * b] = (m0 * rb->base_ipos[3 * b] + w->payload * w->pay_x) / m1;
    m->body_ipos[3 * b + 1] = (m0 * rb->base_ipos[3 * b + 1] + w->payload * w->pay_y) / m1;
    for (int i = 0; i < 3; i++) m->body_inertia[3 * b + i] *= 1 + w->payload / 12;
    for (int i = 0; i < m->ngeom; i++) {
        m->geom_friction[3 * i] = rb->base_friction[3 * i] * w->grip;
        m->geom_solref[2 * i] = rb->base_solref[2 * i] + w->soft;
    }
    for (int i = 0; i < m->nv; i++) m->dof_damping[i] = rb->base_damping[i], m->dof_frictionloss[i] = rb->base_frictionloss[i];
    for (int i = 0; i < 12; i++) m->dof_damping[rb->va[i]] += w->damping, m->dof_frictionloss[rb->va[i]] += w->stick;
    double c = cos(w->slope_x) * cos(w->slope_y);
    m->opt.gravity[0] = -9.81 * sin(w->slope_x), m->opt.gravity[1] = -9.81 * sin(w->slope_y), m->opt.gravity[2] = -9.81 * c;
}

static void sense(const mjModel *m, const mjData *d, const Robot *rb, const World *w, double noise, Rng *r, Obs *o) {
    mjtNum f[6];
    const double *q = d->qpos;
    double n = 0;
    o->fn[0] = o->fn[1] = 0;
    for (int i = 0; i < d->ncon; i++) {
        int a = m->geom_bodyid[d->contact[i].geom[0]], b = m->geom_bodyid[d->contact[i].geom[1]];
        for (int k = 0; k < 2; k++)
            if (a == rb->foot[k] || b == rb->foot[k]) {
                mj_contactForce(m, d, i, f);
                if (f[0] > 0) o->fn[k] += f[0];
            }
    }
    for (int i = 0; i < 4; i++) o->quat[i] = q[3 + i] + noise * .003 * gauss(r), n += o->quat[i] * o->quat[i];
    for (int i = 0; i < 4; i++) o->quat[i] = rnd(o->quat[i] / sqrt(n), 1e4);
    for (int i = 0; i < 3; i++) o->vel[i] = rnd(d->qvel[i] + noise * .03 * gauss(r), 1e3);
    for (int i = 0; i < 3; i++) o->ang[i] = rnd(d->qvel[3 + i] + noise * .03 * gauss(r), 1e3);
    o->z = rnd(q[2] + noise * .003 * gauss(r), 1e4);
    for (int k = 0; k < 2; k++) o->fn[k] = rnd(o->fn[k], 10);
    for (int i = 0; i < NB; i++) {
        o->q[i] = rnd(q[rb->qa[i]] + w->encoder[i] + noise * .001 * gauss(r), 1e4);
        o->dq[i] = rnd(d->qvel[rb->va[i]] + noise * .05 * gauss(r), 1e3);
    }
}

// What a G1 can really know. It has joint encoders, a gyro, an attitude and an accelerometer, and no sense of its speed, height or
// foot load. So: the lower foot is taken to stand still on the floor, which gives speed and height through the legs, and the accelerometer
// fills in between. Wrong encoders, sliding feet and a sloping floor make this estimate wrong, as they would on the robot.
typedef struct { double vel[3], acc_bias[3], gyro_bias[3], tilt_bias[2], level[4]; int primed; } Estimator;

static void turn(const double q[4], const double v[3], double out[3]) { mju_rotVecQuat(out, v, q); }

static void start_estimator(Estimator *s, const World *w, double noise, Rng *r) {
    memset(s, 0, sizeof *s);
    for (int i = 0; i < 3; i++) s->acc_bias[i] = noise * .1 * gauss(r), s->gyro_bias[i] = noise * .01 * gauss(r);
    for (int i = 0; i < 2; i++) s->tilt_bias[i] = noise * .005 * gauss(r);
    double up[3] = {sin(w->slope_x), sin(w->slope_y), cos(w->slope_x) * cos(w->slope_y)};     // attitude is measured against gravity, not the floor
    mju_normalize3(up);
    double q[4] = {1 + up[2], up[1] + s->tilt_bias[0], -up[0] + s->tilt_bias[1], 0};          // turns `up` onto the vertical
    mju_normalize4(q);
    memcpy(s->level, q, sizeof q);
}

// o comes from sense(); its true speed, height, foot load and attitude are replaced. k is a second mjData used for leg kinematics only.
static void estimate(const mjModel *m, const mjData *d, mjData *k, const Robot *rb, double noise, Rng *r, Estimator *s, Obs *o) {
    double q[4], a[3], acc[3];
    mju_mulQuat(q, s->level, o->quat);
    for (int i = 0; i < 4; i++) o->quat[i] = rnd(q[i], 1e4);
    for (int i = 0; i < 3; i++) o->ang[i] = rnd(o->ang[i] + s->gyro_bias[i], 1e3), a[i] = d->qacc[i];
    turn(s->level, a, acc);
    for (int i = 0; i < 3; i++) acc[i] += s->acc_bias[i] + noise * .3 * gauss(r);
    mju_zero(k->qpos, m->nq), mju_zero(k->qvel, m->nv);
    for (int i = 0; i < 4; i++) k->qpos[3 + i] = o->quat[i];
    for (int i = 0; i < 3; i++) k->qvel[3 + i] = o->ang[i];
    for (int i = 0; i < NB; i++) k->qpos[rb->qa[i]] = o->q[i], k->qvel[rb->va[i]] = o->dq[i];
    mj_kinematics(m, k), mj_comPos(m, k), mj_comVel(m, k);
    double h[2] = {1e9, 1e9}, v[2][3];
    for (int f = 0; f < 2; f++) {
        int g = -1, b = rb->foot[f];
        for (int i = m->body_geomadr[b]; i < m->body_geomadr[b] + m->body_geomnum[b]; i++)
            if (m->geom_contype[i] && k->geom_xpos[3 * i + 2] - m->geom_size[3 * i] < h[f]) h[f] = k->geom_xpos[3 * i + 2] - m->geom_size[3 * i], g = i;
        double six[6], arm[3], extra[3];
        mj_objectVelocity(m, k, mjOBJ_XBODY, b, six, 0);
        mju_sub3(arm, k->geom_xpos + 3 * g, k->xpos + 3 * b);
        mju_cross(extra, six, arm);
        for (int i = 0; i < 3; i++) v[f][i] = -(six[3 + i] + extra[i]);
    }
    double low = fmin(h[0], h[1]), w0 = exp(-(h[0] - low) / .005), w1 = exp(-(h[1] - low) / .005);
    for (int i = 0; i < 3; i++) {
        double legs = (w0 * v[0][i] + w1 * v[1][i]) / (w0 + w1);
        if (!s->primed) s->vel[i] = legs;
        s->vel[i] += .002 * acc[i];
        s->vel[i] += .05 * (legs - s->vel[i]);
        o->vel[i] = rnd(s->vel[i], 1e3);
    }
    s->primed = 1;
    o->z = rnd(-low, 1e4);
    for (int f = 0; f < 2; f++) o->fn[f] = h[f] - low < .01 ? 100 : 0;          // a guess at contact; the network only asks whether there is any
}

static void policy(Runner *r, const Robot *rb, const Obs *o, const double cmd[3], double out[NB]) {
    const Net *n = r->net;
    if (r->k % DEC == 0) {
        if (!r->primed) {
            for (int i = 0; i < NB; i++) r->prev[i] = clampd((o->q[i] - n->q0[i]) / n->scale[i], -8, 8);
            r->primed = 1;
        }
        int moving = fabs(cmd[0]) + fabs(cmd[1]) + fabs(cmd[2]) > .03, k = 0;
        if (moving) r->phase = fmod(r->phase + .02 * (1.45 + .35 * hypot(cmd[0], cmd[1])), 1.);
        double w = o->quat[0], x = o->quat[1], y = o->quat[2], z = o->quat[3], v[NOBS], a = 2 * M_PI * r->phase;
        double R[3][3] = {{1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)},
                          {2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)},
                          {2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)}};
        for (int i = 0; i < 3; i++) v[k++] = R[2][i];
        for (int i = 0; i < 3; i++) v[k++] = .25 * o->ang[i];
        for (int i = 0; i < 3; i++) v[k++] = R[0][i] * o->vel[0] + R[1][i] * o->vel[1] + R[2][i] * o->vel[2];
        v[k++] = o->z;
        for (int i = 0; i < 3; i++) v[k++] = moving ? cmd[i] : 0;
        v[k++] = 0;
        v[k++] = moving ? sin(a) : 0, v[k++] = moving ? cos(a) : 0;
        for (int i = 0; i < 2; i++) v[k++] = o->fn[i] > 5;
        for (int i = 0; i < NB; i++) v[k++] = o->q[i] - n->q0[i];
        for (int i = 0; i < NB; i++) v[k++] = .05 * o->dq[i];
        for (int i = 0; i < NB; i++) v[k++] = .25 * r->prev[i];
        float in[NOBS], act[NB];
        for (int i = 0; i < NOBS; i++) in[i] = (float)clampd(v[i], -20, 20);
        loco_mlp(n->w, n->dims, 4, in, act);
        for (int i = 0; i < NB; i++) r->tgt[i] = n->q0[i] + n->scale[i] * clampd(act[i], -10, 10);
    }
    r->k++;
    for (int i = 0; i < NB; i++) out[i] = clampd(r->tgt[i], rb->lo[i] - .1, rb->hi[i] + .1);
    if (r->k % DEC == 0)
        for (int i = 0; i < NB; i++) r->prev[i] = (out[i] - n->q0[i]) / n->scale[i];
}

static void safe_target(const Robot *rb, const Net *n, const Obs *o, double q[NB]) {
    for (int i = 0; i < NB; i++) {
        double p = fmin(.03, .1 * (rb->hi[i] - rb->lo[i]));
        q[i] = clampd(q[i], rb->lo[i] + p, rb->hi[i] - p);
        double v = o->dq[i], r = fabs(v) / rb->rated[i];
        if (r > .83 && n->kp[i] > 1e-6) {
            double cap = rb->tmax[i] * (r < .94 ? (.94 - r) / (.94 - .83) : -.05), s = v > 0 ? 1 : -1;
            if (s * (n->kp[i] * (q[i] - o->q[i]) - n->kd[i] * v) > cap) q[i] = o->q[i] + (s * cap + n->kd[i] * v) / n->kp[i];
        }
        q[i] = clampd(rnd(q[i], 1e5), rb->lo[i], rb->hi[i]);
    }
}

typedef struct { double tau[NB], temp[NB]; } Motors;

// The motor's own PD loop on a (late) target, then whatever this world does to the torque. Returns the mean squared load.
static double drive(mjData *d, const Robot *rb, const World *w, const double *kp, const double *kd, const double *target, Motors *s) {
    double load = 0;
    for (int i = 0; i < NB; i++) {
        double q = d->qpos[rb->qa[i]] + w->encoder[i], v = d->qvel[rb->va[i]], T = rb->tmax[i];
        double tau = clampd(clampd(kp[i], 0, 250) * (target[i] - q) - clampd(kd[i], 0, 40) * v, -T, T);
        load += tau * tau / (T * T);
        tau *= w->strength[i];
        if (w->droop > 0 && tau * v > 0) tau *= fmax(0, 1 - w->droop * fabs(v) / rb->rated[i]);
        if (w->backlash > 0) tau = fabs(tau) < w->backlash * T ? 0 : tau - (tau > 0 ? 1 : -1) * w->backlash * T;
        if (w->heat > 0) {                                      // a warm motor gives less
            s->temp[i] += .002 * (tau * tau / (T * T) - .05 * s->temp[i]);
            tau /= 1 + w->heat * s->temp[i];
        }
        s->tau[i] = w->lag > 0 ? s->tau[i] + (tau - s->tau[i]) * (1 - exp(-.002 / w->lag)) : tau;
        d->ctrl[rb->aa[i]] = s->tau[i];
    }
    return load / NB;
}

static void late(const double *hist, int have, int t, double delay, double out[NB]) {   // hist holds one target per tick
    double a = fmax(0, t - delay);
    int i = (int)a, j = i + 1 < have ? i + 1 : i;
    for (int k = 0; k < NB; k++) out[k] = hist[NB * i + k] + (a - i) * (hist[NB * j + k] - hist[NB * i + k]);
}

static double track(const double quat[4], const double v[3], double turn, const double goal[3]) {
    double w = quat[0], x = quat[1], y = quat[2], z = quat[3];
    double yaw = atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)), c = cos(yaw), s = sin(yaw);
    double ex = c * v[0] + s * v[1] - goal[0], ey = c * v[1] - s * v[0] - goal[1], ew = .5 * (turn - goal[2]);
    return exp(-(ex * ex + ey * ey + ew * ew) / .09);
}

// targets: caller's scratch, ticks x NB. log: ticks x NLOG or NULL. A fall ends the trial and the rest scores nothing.
void trial(mjModel *m, mjData *d, mjData *legs, const Robot *rb, const World *w, const Net *net, const Trial *e, double *targets, double *log, Result *res) {
    static const double still[3] = {0, 0, 0};
    Rng rng = {.s = (unsigned long long)e->seed * 7919 + 13};
    Runner run = {.net = net};
    Motors mot;
    memset(&mot, 0, sizeof mot);
    memset(res, 0, sizeof *res);
    Estimator est;
    start_estimator(&est, w, e->noise, &rng);
    build(m, rb, w);
    mj_resetData(m, d);
    d->qpos[2] = .79;
    for (int i = 0; i < NB; i++) d->qpos[rb->qa[i]] = e->q[i];
    mj_forward(m, d);
    double low = 1e9;                                           // put the lower foot on the floor
    for (int i = 0; i < m->ngeom; i++)
        if ((m->geom_bodyid[i] == rb->foot[0] || m->geom_bodyid[i] == rb->foot[1]) && m->geom_contype[i])
            low = fmin(low, d->geom_xpos[3 * i + 2] - m->geom_size[3 * i]);
    d->qpos[2] -= low - .001;
    mj_forward(m, d);
    Obs past[16];                                               // late senses: the body hears of itself some ticks ago
    int t = 0, behind = (int)clampd(rint(w->late_senses), 0, 15);
    for (; t < e->ticks; t++) {
        sense(m, d, rb, w, e->noise, &rng, &past[t % 16]);
        estimate(m, d, legs, rb, e->noise, &rng, &est, &past[t % 16]);
        Obs o = past[(t > behind ? t - behind : 0) % 16];
        int seg = t >= e->quiet ? (t - e->quiet) / e->seg : -1;
        const double *goal = seg >= 0 && seg < e->ngoals ? e->goals[seg] : still;
        double *q = targets + NB * t, now[NB];
        policy(&run, rb, &o, goal, q);
        safe_target(rb, net, &o, q);
        if (log) {
            double *l = log + NLOG * t;
            memcpy(l, o.quat, 32), memcpy(l + 4, o.vel, 24), memcpy(l + 7, o.ang, 24), l[10] = o.z, l[11] = o.fn[0], l[12] = o.fn[1];
            memcpy(l + 13, o.q, sizeof o.q), memcpy(l + 13 + NB, o.dq, sizeof o.dq), memcpy(l + 13 + 2 * NB, q, sizeof o.q), memcpy(l + 100, goal, 24);
        }
        if (t >= e->quiet) res->sensed_score += track(o.quat, o.vel, o.ang[2], goal);
        late(targets, t + 1, t, w->delay, now);
        res->effort += drive(d, rb, w, net->kp, net->kd, now, &mot);
        int pushing = e->push_at >= 0 && t >= e->push_at && t < e->push_at + 50;
        for (int i = 0; i < 2; i++) d->xfrc_applied[6 * rb->torso + i] = pushing ? e->push[i] : 0;
        mj_step(m, d);
        const double *p = d->qpos;
        double up = 1 - 2 * (p[4] * p[4] + p[5] * p[5]);
        if (!(p[2] > .5 && up > .7)) { res->fell = 1; t++; break; }
        if (t >= e->quiet) res->score += track(p + 3, d->qvel, d->qvel[5], goal);
    }
    res->t = t, res->effort /= t;
    res->score /= e->ticks - e->quiet, res->sensed_score /= e->ticks - e->quiet;
}

// Restart from the sensed state at each start tick, feed the logged targets for `h` ticks, and compare. Residuals are in units
// that the caller gives (scale[5]: joint angle, joint speed, tilt, turn rate, body speed).
void replay(mjModel *m, mjData *d, const Robot *rb, const World *w, const double *kp, const double *kd, const double *log, int ticks,
            const int *starts, int n, int h, const double *scale, double *out) {
    double hist[NB * (MAXDELAY + 1)], now[NB];
    build(m, rb, w);
    for (int s = 0; s < n; s++) {
        int t0 = starts[s];
        const double *l = log + NLOG * t0;
        Motors mot;
        memset(&mot, 0, sizeof mot);
        mj_resetData(m, d);
        d->qpos[2] = l[10];
        for (int i = 0; i < 4; i++) d->qpos[3 + i] = l[i];
        for (int i = 0; i < 3; i++) d->qvel[i] = l[4 + i], d->qvel[3 + i] = l[7 + i];
        for (int i = 0; i < NB; i++) d->qpos[rb->qa[i]] = l[13 + i], d->qvel[rb->va[i]] = l[13 + NB + i];
        for (int t = t0; t < t0 + h; t++) {
            for (int k = 0; k <= MAXDELAY; k++) {
                int a = t - MAXDELAY + k;
                memcpy(hist + NB * k, log + NLOG * (a > 0 ? a : 0) + 13 + 2 * NB, sizeof(double) * NB);
            }
            late(hist, MAXDELAY + 1, MAXDELAY, fmin(w->delay, MAXDELAY), now);
            drive(d, rb, w, kp, kd, now, &mot);
            mj_step(m, d);
        }
        const double *e = log + NLOG * (t0 + h), *q = d->qpos;
        double *r = out + NRES * s;
        for (int i = 0; i < NB; i++) r[i] = (d->qpos[rb->qa[i]] - e[13 + i]) / scale[0], r[NB + i] = (d->qvel[rb->va[i]] - e[13 + NB + i]) / scale[1];
        r[58] = (2 * (q[4] * q[6] - q[3] * q[5]) - 2 * (e[1] * e[3] - e[0] * e[2])) / scale[2];
        r[59] = (2 * (q[5] * q[6] + q[3] * q[4]) - 2 * (e[2] * e[3] + e[0] * e[1])) / scale[2];
        for (int i = 0; i < 3; i++) r[60 + i] = (d->qvel[3 + i] - e[7 + i]) / scale[3];
        for (int i = 63; i < NRES; i++) r[i] = 0;                // speed and height are estimates, not measurements: not evidence
        for (int i = 0; i < NRES; i++) if (!isfinite(r[i])) r[i] = 1e3;
    }
}
