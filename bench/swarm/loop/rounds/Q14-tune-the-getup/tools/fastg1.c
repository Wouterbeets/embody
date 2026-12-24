// One g1-floor episode in C: MuJoCo, the champion's controller and the track's score in a single loop.
// It mirrors kit/g1floor/world.py and champion/{controller,loco_policy,robot_core}.py step by step,
// including their rounding, so that a full episode here can be checked against the kit.
#include <math.h>
#include <string.h>
#include <mujoco/mujoco.h>

enum { N = 43, NB = 29, NOBS = 105, DEC = 10, MAXGOALS = 8 };

int loco_mlp(const float *w, const int *dims, int layers, const float *x, float *y);

typedef struct {
    int qa[N], va[N], aa[N], swap[N], torso, foot[2], pad_;
    double lo[N], hi[N], tmax[N], rated[N], sign[N];
    double cos_min, z_fall, z_crouch, limit_pad;
    const double *base_mass, *base_inertia, *base_friction;     // the unmodified model
} Robot;

typedef struct {
    const float *w;
    int dims[5], pad_;
    double q0[NB], scale[NB], kp[N], kd[N];
} Net;

// When the walking network takes over, and how the get-up pushes. Champion: early 0, push 0, hold 0.
typedef struct {
    int early;                              // 0: only a calm stand; 1: always early; 2: early while the loaded feet slide; 3: early unless it was stuck;
                                            // 4: `wait` ticks after it first stood without calm; 5: once it stood and then tips by `drop`
    int catch_ticks, push_at, stuck_max, wait, pad_;    // speed carry-over after an early handover; start of the stiffness ramp; mode 3's limit
    double up_z, up_cos, slip_on, push, push_max, drop;
} Rules;

typedef struct {
    int ticks, floor_ticks, seg_ticks, ngoals;
    int push_at, start_down, stop_at_handover, hold;     // hold: stop once walking has owned the body this many ticks (0: never)
    double goals[MAXGOALS][3], push[2], strength[N], payload, friction;
    const double *qpos, *qvel, *warm;
} Episode;

typedef struct {
    double score_sum, effort_sum, goal_score[MAXGOALS], late_err[MAXGOALS][3], late_sq[MAXGOALS][3];   // late: after a command's first second
    int t, falls, stood_at, up_ticks, down_at_end, down_ticks, handover, late_n[MAXGOALS], falls_floor, stand_end, early_n;
} Result;

typedef struct { const Net *net; int k, primed; double prev[NB], tgt[NB], phase; } Runner;

static double rnd(double x, double p) { return rint(x * p) / p; }
static double clampd(double x, double lo, double hi) { return x < lo ? lo : x > hi ? hi : x; }
static void reset(Runner *r) { r->k = r->primed = 0; r->phase = 0; }

typedef struct { double quat[4], vel[3], ang[3], z, up, fn[2], q[N], dq[N], foot[2][2]; } Obs;

static void foot_forces(const mjModel *m, const mjData *d, const Robot *rb, double fn[2]) {
    mjtNum w[6];
    fn[0] = fn[1] = 0;
    for (int i = 0; i < d->ncon; i++) {
        int a = m->geom_bodyid[d->contact[i].geom[0]], b = m->geom_bodyid[d->contact[i].geom[1]];
        for (int k = 0; k < 2; k++)
            if (a == rb->foot[k] || b == rb->foot[k]) {
                mj_contactForce(m, d, i, w);
                if (w[0] > 0) fn[k] += w[0];
            }
    }
}

static void observe(const mjModel *m, const mjData *d, const Robot *rb, Obs *o) {
    const double *q = d->qpos;
    for (int i = 0; i < 4; i++) o->quat[i] = rnd(q[3 + i], 1e4);
    for (int i = 0; i < 3; i++) o->vel[i] = rnd(d->qvel[i], 1e3), o->ang[i] = rnd(d->qvel[3 + i], 1e3);
    o->z = rnd(q[2], 1e4);
    o->up = rnd(1 - 2 * (q[4] * q[4] + q[5] * q[5]), 1e4);
    foot_forces(m, d, rb, o->fn);
    for (int k = 0; k < 2; k++) {
        o->fn[k] = rnd(o->fn[k], 10);
        for (int i = 0; i < 2; i++) o->foot[k][i] = rnd(d->xpos[3 * rb->foot[k] + i], 1e4);
    }
    for (int i = 0; i < N; i++) o->q[i] = rnd(q[rb->qa[i]], 1e4), o->dq[i] = rnd(d->qvel[rb->va[i]], 1e3);
}

static void mirror_obs(const Robot *rb, const Obs *a, Obs *b) {
    *b = *a;
    b->quat[1] = -a->quat[1], b->quat[3] = -a->quat[3], b->vel[1] = -a->vel[1];
    b->ang[0] = -a->ang[0], b->ang[2] = -a->ang[2];
    b->fn[0] = a->fn[1], b->fn[1] = a->fn[0];
    for (int i = 0; i < N; i++) b->q[i] = rb->sign[i] * a->q[rb->swap[i]], b->dq[i] = rb->sign[i] * a->dq[rb->swap[i]];
}

static void policy(Runner *r, const Robot *rb, const Obs *o, const double cmd[3], double out[N]) {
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
        v[k++] = 0;                                             // stance height command, never used here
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
    for (int i = NB; i < N; i++) out[i] = 0;
    if (r->k % DEC == 0)
        for (int i = 0; i < NB; i++) r->prev[i] = (out[i] - n->q0[i]) / n->scale[i];
}

static void safe_target(const Robot *rb, const Net *n, double gp, double gd, const Obs *o, double q[N]) {
    for (int i = 0; i < N; i++) {
        double kp = gp * n->kp[i], kd = gd * n->kd[i], p = fmin(rb->limit_pad, .1 * (rb->hi[i] - rb->lo[i]));
        q[i] = clampd(q[i], rb->lo[i] + p, rb->hi[i] - p);
        if (i < NB) {                                           // fade driving torque out near rated speed
            double v = o->dq[i], r = fabs(v) / rb->rated[i];
            if (r > .83 && kp > 1e-6) {
                double cap = rb->tmax[i] * (r < .94 ? (.94 - r) / (.94 - .83) : -.05), s = v > 0 ? 1 : -1;
                if (s * (kp * (q[i] - o->q[i]) - kd * v) > cap) q[i] = o->q[i] + (s * cap + kd * v) / kp;
            }
        }
        q[i] = clampd(rnd(q[i], 1e5), rb->lo[i], rb->hi[i]);
    }
}

// The caller owns m and d. The model's masses and friction are set from the base arrays on every call.
void episode(mjModel *m, mjData *d, const Robot *rb, const Net *up, const Net *walk, const Rules *ru_, const Episode *e, Result *res) {
    memcpy(m->body_mass, rb->base_mass, sizeof(double) * m->nbody);
    memcpy(m->body_inertia, rb->base_inertia, sizeof(double) * 3 * m->nbody);
    memcpy(m->geom_friction, rb->base_friction, sizeof(double) * 3 * m->ngeom);
    m->body_mass[rb->torso] += e->payload;
    for (int i = 0; i < 3; i++) m->body_inertia[3 * rb->torso + i] *= 1 + e->payload / 12;
    for (int i = 0; i < m->ngeom; i++) m->geom_friction[3 * i] *= e->friction;

    mj_resetData(m, d);
    memcpy(d->qpos, e->qpos, sizeof(double) * m->nq);
    memcpy(d->qvel, e->qvel, sizeof(double) * m->nv);
    mj_forward(m, d);                                           // contacts for the first observation
    memcpy(d->qacc_warmstart, e->warm, sizeof(double) * m->nv);

    memset(res, 0, sizeof *res);
    res->stood_at = -1, res->handover = -1;
    Runner ru = {.net = up}, rw = {.net = walk};
    int down = e->start_down, good = 0, low = 0, flip = 0, was_up = !down, t = 0, stuck = 0, worst = 0, since = 1 << 30, fc = 0, primed = 0, owned = 0, stood = 0;
    double peak = 0;
    double slip = 0, last[2][2];
    static const double still[3] = {0, 0, 0};
    for (; t < e->ticks; ) {
        Obs o, om;
        double q[N], tau;
        observe(m, d, rb, &o);
        int seg = t >= e->floor_ticks ? (t - e->floor_ticks) / e->seg_ticks : -1;
        const double *goal = seg >= 0 && seg < e->ngoals ? e->goals[seg] : still;

        if (++fc % 10 == 0) {                   // speed of the loaded feet over the floor, averaged over about 0.3 s
            double v = -1;
            for (int k = 0; k < 2 && primed; k++)
                if (o.fn[k] > 80) v = fmax(v, hypot(o.foot[k][0] - last[k][0], o.foot[k][1] - last[k][1]) / .02);
            if (v >= 0) slip += .0667 * (fmin(v, 1.5) - slip);
            memcpy(last, o.foot, sizeof last), primed = 1;
        }
        double sum = o.fn[0] + o.fn[1];
        if (o.up < rb->cos_min || o.z < rb->z_fall || (o.z < rb->z_crouch && sum < 200)) {
            if (!down) reset(&ru), low = flip = worst = 0;
            stood = 0, peak = 0;
            down = 1, good = 0;
            low = o.z < .45 ? low + 1 : 0;
            stuck = o.z < .45 ? stuck + 1 : 0;
            if (stuck > worst) worst = stuck;
            if (low >= 1250) low = 0, flip = !flip, reset(&ru);
        } else if (down) {
            int calm = o.z > .66 && o.up > .92 && hypot(o.vel[0], o.vel[1]) < .5 && hypot(o.ang[0], o.ang[1]) < 1 && fmin(o.fn[0], o.fn[1]) > 5;
            good = calm ? good + 1 : 0;
            if (o.z > .6 && o.up > .85) stood++, peak = fmax(peak, o.up);
            else if (stood) stood++;
            int want = (ru_->early == 4 && stood > ru_->wait) || (ru_->early == 5 && stood && o.up < peak - ru_->drop) || ru_->early == 1 || (ru_->early == 2 && slip > ru_->slip_on) || (ru_->early == 3 && worst < ru_->stuck_max);
            int early = want && o.z > ru_->up_z && o.up > ru_->up_cos;
            if (good >= 100 || early) {
                down = 0, reset(&rw);
                since = early && good < 100 ? 0 : 1 << 30;
                res->early_n += early && good < 100;
                if (res->handover < 0) res->handover = t;
                if (e->stop_at_handover) break;
            }
        }
        const Net *n = down ? up : walk;
        double gain = 1;
        if (!down) {
            double cmd[3] = {goal[0], goal[1], goal[2]}, left = 1 - (since + 1.) / fmax(1, ru_->catch_ticks);
            if (since < 1 << 29) since++;
            if (left > 0) {                     // the goal plus what is left of the speed it got up with
                double w = o.quat[0], x = o.quat[1], y = o.quat[2], z = o.quat[3], *v = o.vel;
                double fx = (1 - 2 * (y * y + z * z)) * v[0] + 2 * (x * y + w * z) * v[1] + 2 * (x * z - w * y) * v[2];
                double fy = 2 * (x * y - w * z) * v[0] + (1 - 2 * (x * x + z * z)) * v[1] + 2 * (y * z + w * x) * v[2];
                cmd[0] = clampd(goal[0] + left * fx, -.6, 1.2), cmd[1] = clampd(goal[1] + left * fy, -.5, .5);
            }
            policy(&rw, rb, &o, cmd, q);
        }
        else if (!flip) policy(&ru, rb, &o, still, q);
        else {
            double qm[N];
            mirror_obs(rb, &o, &om);
            policy(&ru, rb, &om, still, qm);
            for (int i = 0; i < N; i++) q[i] = rb->sign[i] * qm[rb->swap[i]];
        }
        if (down) gain += fmin(ru_->push_max, ru_->push * fmax(0, stuck - ru_->push_at) * .002);
        double gd = sqrt(gain);
        res->down_ticks += down;
        safe_target(rb, n, gain, gd, &o, q);

        double effort = 0;
        for (int i = 0; i < N; i++) {
            double cap = i < NB ? 250 : 25, dcap = i < NB ? 40 : 5;
            tau = clampd(gain * n->kp[i], 0, cap) * (q[i] - d->qpos[rb->qa[i]]) - clampd(gd * n->kd[i], 0, dcap) * d->qvel[rb->va[i]];
            tau = clampd(tau, -rb->tmax[i], rb->tmax[i]) * e->strength[i];
            d->ctrl[rb->aa[i]] = tau;
            if (i < NB) effort += tau * tau / (rb->tmax[i] * rb->tmax[i]);
        }
        res->effort_sum += effort / NB;
        int pushing = e->push_at >= 0 && t >= e->push_at && t < e->push_at + 50;
        for (int i = 0; i < 2; i++) d->xfrc_applied[6 * rb->torso + i] = pushing ? e->push[i] : 0;
        mj_step(m, d);
        t++;

        const double *p = d->qpos;
        double qw = p[3], x = p[4], y = p[5], z = p[6], upr = 1 - 2 * (x * x + y * y);
        int standing = p[2] > .6 && upr > .85;
        if (standing) {
            res->up_ticks++;
            if (res->stood_at < 0) res->stood_at = t;
        }
        if (was_up && (p[2] < .45 || upr < .45)) res->falls++, res->falls_floor += t <= 3500, was_up = 0;
        else if (standing) was_up = 1;
        res->stand_end = standing;
        owned = down ? 0 : owned + 1;
        if (e->hold && standing && owned >= e->hold) break;
        if (t <= e->floor_ticks || !standing) continue;
        double yaw = atan2(2 * (qw * z + x * y), 1 - 2 * (y * y + z * z)), c = cos(yaw), s = sin(yaw);
        double ex = c * d->qvel[0] + s * d->qvel[1] - goal[0], ey = c * d->qvel[1] - s * d->qvel[0] - goal[1], ew = .5 * (d->qvel[5] - goal[2]);
        double r = exp(-(ex * ex + ey * ey + ew * ew) / .09);
        res->score_sum += r;
        if (seg < 0 || seg >= MAXGOALS) continue;
        res->goal_score[seg] += r;
        if ((t - e->floor_ticks) % e->seg_ticks > 500) {
            double err[3] = {ex, ey, 2 * ew};
            for (int i = 0; i < 3; i++) res->late_err[seg][i] += err[i], res->late_sq[seg][i] += err[i] * err[i];
            res->late_n[seg]++;
        }
    }
    res->t = t, res->down_at_end = down;
}
