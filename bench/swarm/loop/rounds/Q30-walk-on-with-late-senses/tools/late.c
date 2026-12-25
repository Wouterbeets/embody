// One episode of the second G1 floor in C: MuJoCo, the late and noisy senses of kit/g1floor2/world.py, the Q17 controller and the track's score.
// It follows both Python files step by step, rounding included, so that an episode here can be checked against the kit (late.py check).
// Not covered: a delay that jitters. An episode can also start from a state that an earlier one saved.
#include <math.h>
#include <string.h>
#include <mujoco/mujoco.h>

enum { N = 43, NB = 29, NOBS = 105, MAXGOALS = 10, RING = 16, NOISE = 48, FLIGHT = 20 };

int loco_mlp(const float *w, const int *dims, int layers, const float *x, float *y);

typedef struct {
    int qa[N], va[N], aa[N], swap[NB], torso, foot[2];
    double lo[N], hi[N], jlo[NB], jhi[NB], tmax[N], sign[NB];      // jlo, jhi: the limits the body is told
    const double *base_mass, *base_inertia, *base_friction;
} Robot;

typedef struct {
    const float *w;
    int dims[5], pad_;
    double q0[NB], scale[NB], kp[N], kd[N];
} Net;

typedef struct {        // the controller's P, plus the new choices about getting up
    double up_z, up_c, feet, again_z, again_c, lost_z, lost_c, fade, k_waist, tau_max, inertia, k_ankle, ankle_max, k_roll, roll_max, kv, slips, cap, cap_by, cap_min,
        hurry, hurry_s, wait, ahead, relax_at, relax_s, relax_kp;
} Params;

typedef struct {
    int ticks, ngoals, push_at, late, spots, arms_at;       // spots: the goals are spots; arms_at: when someone else takes the arms (-1: never)
    int full, from, save_at;                                      // the whole trial's length; tick to start from, with the saved state; tick at which to save it (0: neither)
    int goal_at[MAXGOALS];
    double goals[MAXGOALS][3], push[2], strength[N], payload, friction, keep, tilt_bias[2], size[NOISE];
    const double *qpos, *qvel, *warm, *noise;       // noise: (ticks + 1) x NOISE standard normal draws
} Episode;

typedef struct {
    double score, effort, sway;
    int falls, stood_at, up_ticks, switches, at_6, at_end, falls_early;
} Result;

typedef struct { double quat[4], vel[3], ang[3], z, up, fn[2], q[N], dq[N], foot[2][2]; } Obs;

typedef struct {
    int walk, mirrored, n, k, primed, failed, has_feet, switches, moving;
    double low, stuck, slip, worst, ref[2], feet[2][2], goal[3], t_goal, jump, eff[3], flight[FLIGHT], stood, tried, limp, t0, phase, prev[NB], boost;
    double q[N], kp[N], kd[N], tau[N];
} Ctl;

typedef struct {        // everything an episode remembers besides the simulator's own state
    Ctl c;
    Obs ring[RING];
    double x[NOISE], arms_from[14], spot[3];
    int was_up, seg, loaded, holding, arms_t;
} State;

typedef struct { double qpos[64], qvel[64], warm[64]; State s; } Saved;

static const double ARMS_OUT[14] = {-.55, .2, 0, .35, 0, 0, 0, -.55, -.2, 0, .35, 0, 0, 0}, ARM_KP = 60, ARM_KD = 3, ARMS_S = .7;

static double rnd(double x, double p) { return rint(x * p) / p; }
static double clip(double x, double a, double b) { return x < a ? a : x > b ? b : x; }

static void restart(Ctl *c, double t) { c->k = 0, c->primed = 0, c->phase = 0, c->t0 = t; }

static void to_body(const double *u, const double *v, double *o) {
    double w = u[0], x = u[1], y = u[2], z = u[3];
    o[0] = (1 - 2 * (y * y + z * z)) * v[0] + 2 * (x * y + w * z) * v[1] + 2 * (x * z - w * y) * v[2];
    o[1] = 2 * (x * y - w * z) * v[0] + (1 - 2 * (x * x + z * z)) * v[1] + 2 * (y * z + w * x) * v[2];
    o[2] = 2 * (x * z + w * y) * v[0] + 2 * (y * z - w * x) * v[1] + (1 - 2 * (x * x + y * y)) * v[2];
}

static void mirror(const Robot *rb, double *v) {
    double a[NB];
    for (int i = 0; i < NB; i++) a[i] = rb->sign[i] * v[rb->swap[i]];
    memcpy(v, a, sizeof a);
}

static void gains(Ctl *c, const Net *n) {
    double f = c->boost = c->walk ? 1 : clip(1 + .5 * (c->low - .6), 1, 1.5);
    for (int i = 0; i < N; i++) c->kp[i] = n->kp[i] * f, c->kd[i] = n->kd[i] * sqrt(f);
}

static void gentle(const Ctl *c, const Params *p, double *g) {
    g[0] = fmin(g[0], fmax(p->cap_min, p->cap - p->cap_by * (c->worst - .2)));
    for (int i = 0; i < 2; i++) {
        double x = c->ref[i], d = g[i] - x, step = .02 * (x * d < 0 ? 2.5 : i ? 1. : 1.1);
        g[i] = x + clip(d, -step, step);
    }
}

static void decide(Ctl *c, const Params *p, const Robot *rb, const Net *n, const Obs *o, const double *given, double t, int late, int held) {
    double q[NB], dq[NB], w[3], vel[3], fl = o->fn[0], fr = o->fn[1], cmd[3] = {0, 0, 0}, sc[2] = {0, 0};
    double a = o->quat[0], x = o->quat[1], y = o->quat[2], z = o->quat[3], up[3] = {2 * (x * z - a * y), 2 * (y * z + a * x), 1 - 2 * (x * x + y * y)};
    memcpy(q, o->q, sizeof q), memcpy(dq, o->dq, sizeof dq), memcpy(w, o->ang, sizeof w);
    to_body(o->quat, o->vel, vel);
    double ahead = p->ahead * .002 * late;
    if (ahead > 0 && !c->walk) {
        double u[3] = {up[0], up[1], up[2]};
        for (int i = 0; i < NB; i++) q[i] += ahead * dq[i];
        up[0] = u[0] + ahead * (u[1] * w[2] - u[2] * w[1]), up[1] = u[1] + ahead * (u[2] * w[0] - u[0] * w[2]), up[2] = u[2] + ahead * (u[0] * w[1] - u[1] * w[0]);
    }
    int flip = c->mirrored && !c->walk;
    if (flip) mirror(rb, q), mirror(rb, dq), up[1] = -up[1], vel[1] = -vel[1], w[0] = -w[0], w[2] = -w[2], fl = o->fn[1], fr = o->fn[0];
    if (!c->primed) {
        for (int i = 0; i < NB; i++) c->prev[i] = clip((q[i] - n->q0[i]) / n->scale[i], -8, 8);
        c->primed = 1;
    }
    if (c->walk) {
        double left = fmax(0, 1 - (t - c->t0) / p->fade), g[3] = {given[0], given[1], given[2]};
        if (c->worst > p->slips) gentle(c, p, g);
        c->ref[0] = g[0], c->ref[1] = g[1];
        memcpy(cmd, g, sizeof cmd);
        if (c->goal[0] != given[0] || c->goal[1] != given[1] || c->goal[2] != given[2]) {
            c->jump = hypot(given[0], given[1]) - hypot(c->goal[0], c->goal[1]);
            memcpy(c->goal, given, sizeof c->goal), c->t_goal = t;
        }
        if (left > 0) cmd[0] = clip(g[0] + left * vel[0], -.6, 1.2), cmd[1] = clip(g[1] + left * vel[1], -.5, .5);
        else if (g[0] != 0 || g[1] != 0 || g[2] != 0) {
            double k = c->slip > p->slips ? 0 : p->kv;
            cmd[0] = clip(g[0] + k * (g[0] - vel[0]), -.6, 1.2), cmd[1] = clip(g[1] + k * (g[1] - vel[1]), -.5, .5);
        }
        c->moving = fabs(cmd[0]) + fabs(cmd[1]) + fabs(cmd[2]) > .03;
        if (c->moving) {
            double rate = 1.45 + .35 * hypot(cmd[0], cmd[1]), f = .4 * clip((c->slip - .12) / .08, 0, 1);
            if (t - c->t_goal < p->hurry_s) f = fmax(f, p->hurry * clip(c->jump / .5, 0, 1));
            c->phase = fmod(c->phase + .02 * rate * (1 + f), 1.);
            sc[0] = sin(2 * M_PI * c->phase), sc[1] = cos(2 * M_PI * c->phase);
        } else cmd[0] = cmd[1] = cmd[2] = 0;
        memcpy(c->eff, cmd, sizeof cmd);
    }
    if (held)                       // the network remembers the arm targets as if it had asked for them
        for (int i = 15; i < NB; i++) c->prev[i] = clip((ARMS_OUT[i - 15] - n->q0[i]) / n->scale[i], -8, 8);
    double v[NOBS];
    int k = 0;
    for (int i = 0; i < 3; i++) v[k++] = up[i];
    for (int i = 0; i < 3; i++) v[k++] = .25 * w[i];
    for (int i = 0; i < 3; i++) v[k++] = vel[i];
    v[k++] = o->z;
    for (int i = 0; i < 3; i++) v[k++] = cmd[i];
    v[k++] = 0, v[k++] = sc[0], v[k++] = sc[1], v[k++] = fl > 5, v[k++] = fr > 5;
    for (int i = 0; i < NB; i++) v[k++] = q[i] - n->q0[i];
    for (int i = 0; i < NB; i++) v[k++] = .05 * dq[i];
    for (int i = 0; i < NB; i++) v[k++] = .25 * c->prev[i];
    float in[NOBS], out[NB];
    double raw[NB], kept[NB];
    for (int i = 0; i < NOBS; i++) in[i] = (float)clip(v[i], -20, 20);
    loco_mlp(n->w, n->dims, 4, in, out);
    for (int i = 0; i < NB; i++) raw[i] = n->q0[i] + n->scale[i] * clip(out[i], -10, 10);
    if (flip) mirror(rb, raw);
    for (int i = 0; i < NB; i++) kept[i] = clip(raw[i], rb->jlo[i] + .1, rb->jhi[i] - .1), c->q[i] = clip(raw[i], rb->jlo[i] + .03, rb->jhi[i] - .03);
    if (flip) mirror(rb, kept);
    for (int i = 0; i < NB; i++) c->prev[i] = (kept[i] - n->q0[i]) / n->scale[i];
    for (int i = NB; i < N; i++) c->q[i] = 0;
    memset(c->tau, 0, sizeof c->tau);
    gains(c, n);
}

static void damping(Ctl *c, const Params *p, const Obs *o, double t, int late) {
    double fl = o->fn[0], fr = o->fn[1], since = t - c->t_goal, on = clip(t - c->t0, 0, 1), vel[3], *tau = c->tau;
    memset(tau, 0, sizeof c->tau);
    to_body(o->quat, o->vel, vel);
    if (!c->moving && o->up > .9 && since < .8) {
        double a = clip(p->k_ankle * vel[0], -p->ankle_max, p->ankle_max) * clip((.8 - since) / .2, 0, 1) * on;
        tau[4] = a * clip(fl / 300, 0, 1), tau[10] = a * clip(fr / 300, 0, 1);
    }
    if (c->moving && o->up > .9) {
        double sum = 0, top = p->ankle_max;
        for (int i = FLIGHT - late; i < FLIGHT; i++) sum += c->flight[i];
        double e = (o->ang[2] - .002 / p->inertia * sum - c->eff[2]) * on;
        tau[12] = clip(p->k_waist * e, -p->tau_max, p->tau_max);
        if (since < 1 && c->eff[0] > 0) top -= 9 * clip((since - .1) / .15, 0, 1) * clip((1 - since) / .2, 0, 1);
        double a = clip(-p->k_ankle * (c->eff[0] - vel[0]) * on, -top, p->ankle_max), r = clip(p->k_roll * (c->eff[1] - vel[1]) * on, -p->roll_max, p->roll_max);
        for (int k = 0; k < 2; k++) tau[4 + 6 * k] = a * clip(o->fn[k] / 300, 0, 1), tau[5 + 6 * k] = r * clip(o->fn[k] / 300, 0, 1);
    }
    memmove(c->flight, c->flight + 1, sizeof(double) * (FLIGHT - 1));
    c->flight[FLIGHT - 1] = tau[12];
}

static void act(Ctl *c, const Params *p, const Robot *rb, const Net *getup, const Net *walk, const Obs *o, const double *goal, double t, int late, int held) {
    double z = o->z, up = o->up, fl = o->fn[0], fr = o->fn[1];
    if (c->n % 10 == 0) {
        double v = -1;
        for (int k = 0; k < 2 && c->has_feet; k++)
            if (o->fn[k] > 80) v = fmax(v, hypot(o->foot[k][0] - c->feet[k][0], o->foot[k][1] - c->feet[k][1]) / .02);
        if (v >= 0) c->slip += .02 * (fmin(v, 1.5) - c->slip);
        memcpy(c->feet, o->foot, sizeof c->feet), c->has_feet = 1;
        c->worst = fmax(.996 * c->worst, c->walk ? c->slip : 0);
    }
    c->n++;
    if (z < .45) c->low += .002, c->stuck += .002;
    else c->low = c->stuck = 0;
    if (c->walk) {
        if (up < p->lost_c || z < p->lost_z) {
            c->walk = c->mirrored = 0, c->stood = -1, c->tried = t;
            c->failed = t - c->t0 < 1.5;
            c->low = c->stuck = 0, c->switches++;
            restart(c, t);
        }
    } else {
        if (c->stood < 0 && z > .6 && up > .85) c->stood = t;
        if (t - c->tried > p->relax_at && z < .6) c->limp = t, c->tried = t + p->relax_s, c->mirrored = !c->mirrored, c->stood = -1;
        if (t - c->limp < p->relax_s) {
            restart(c, t);
            c->stuck = c->low = 0;
            for (int i = 0; i < N; i++) c->q[i] = o->q[i], c->kp[i] = p->relax_kp * getup->kp[i], c->kd[i] = .5 * getup->kd[i], c->tau[i] = 0;
            return;
        }
        double uz = c->failed ? p->again_z : p->up_z, uc = c->failed ? p->again_c : p->up_c;
        if ((p->wait <= 0 || (c->stood >= 0 && t - c->stood >= p->wait)) && z > uz && up > uc && (z > .55 || fl + fr > p->feet)) c->walk = 1, c->switches++, restart(c, t);
        else if (c->stuck > 2.5) c->mirrored = !c->mirrored, c->stuck = 0, restart(c, t);
    }
    if (c->k % 10 == 0) decide(c, p, rb, c->walk ? walk : getup, o, goal, t, late, held);
    else if (!c->walk && z >= .45 && c->boost > 1) gains(c, getup);
    c->k++;
    if (c->walk) damping(c, p, o, t, late);
}

static void observe(const mjModel *m, const mjData *d, const Robot *rb, const double *e, const double *bias, Obs *o) {
    double ax = .5 * (e[3] + bias[0]), ay = .5 * (e[4] + bias[1]), w = d->qpos[3], x = d->qpos[4], y = d->qpos[5], z = d->qpos[6];
    double q[4] = {w - x * ax - y * ay, x + w * ax - z * ay, y + w * ay + z * ax, z + x * ay - y * ax}, n = sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
    for (int i = 0; i < 4; i++) q[i] /= n, o->quat[i] = rnd(q[i], 1e4);
    for (int i = 0; i < 3; i++) o->vel[i] = rnd(d->qvel[i], 1e3), o->ang[i] = rnd(d->qvel[3 + i] + e[i], 1e3);
    o->z = rnd(d->qpos[2], 1e4);
    o->up = rnd(1 - 2 * (q[1] * q[1] + q[2] * q[2]), 1e4);
    double fn[2] = {0, 0};
    mjtNum f[6];
    for (int i = 0; i < d->ncon; i++) {
        int a = m->geom_bodyid[d->contact[i].geom[0]], b = m->geom_bodyid[d->contact[i].geom[1]];
        for (int k = 0; k < 2; k++)
            if (a == rb->foot[k] || b == rb->foot[k]) {
                mj_contactForce(m, d, i, f);
                if (f[0] > 0) fn[k] += f[0];
            }
    }
    for (int k = 0; k < 2; k++) {
        o->fn[k] = rnd(fn[k], 10);
        for (int i = 0; i < 2; i++) o->foot[k][i] = rnd(d->xpos[3 * rb->foot[k] + i], 1e4);
    }
    for (int i = 0; i < N; i++) o->q[i] = rnd(d->qpos[rb->qa[i]], 1e4), o->dq[i] = rnd(d->qvel[rb->va[i]] + e[5 + i], 1e3);
}

static double wrap(double a) { a = fmod(a + M_PI, 2 * M_PI); return (a < 0 ? a + 2 * M_PI : a) - M_PI; }

static double yaw_of(const double *q) { return atan2(2 * (q[3] * q[6] + q[4] * q[5]), 1 - 2 * (q[5] * q[5] + q[6] * q[6])); }

static void to_go(const double *spot, const double *q, double *o) {
    double a = yaw_of(q), c = cos(a), s = sin(a), dx = spot[0] - q[0], dy = spot[1] - q[1];
    o[0] = c * dx + s * dy, o[1] = c * dy - s * dx, o[2] = wrap(spot[2] - a);
}

// The world's own hold on the arms of a robot that stands, with the load in its hands from then on.
static void hold_arms(const Robot *rb, const mjData *d, State *s, int t, int arms_at, double *tau) {
    const double *q = d->qpos;
    int standing = q[2] > .6 && 1 - 2 * (q[4] * q[4] + q[5] * q[5]) > .85;
    if (t < arms_at || !standing) {
        if (s->holding && q[2] < .45) s->holding = 0;
        if (!s->holding) return;
    }
    if (!s->holding) {
        s->holding = 1, s->arms_t = t;
        for (int i = 0; i < 14; i++) s->arms_from[i] = q[rb->qa[15 + i]];
    }
    s->loaded = 1;
    double a = fmin(1, (t - s->arms_t) * .002 / ARMS_S);
    for (int i = 0; i < 14; i++) {
        int j = 15 + i;
        double want = (1 - a) * s->arms_from[i] + a * ARMS_OUT[i];
        tau[j] = clip(ARM_KP * (want - q[rb->qa[j]]) - ARM_KD * d->qvel[rb->va[j]] + d->qfrc_bias[rb->va[j]], -rb->tmax[j], rb->tmax[j]);
    }
}

// m and its loaded twin (1 kg more in each hand) differ in nothing else and share d. The caller owns all three.
void episode(mjModel *m, mjModel *loaded, mjData *d, const Robot *rb, const Net *getup, const Net *walk, const Params *p, const Episode *e, Result *res, Saved *saved) {
    memcpy(m->body_mass, rb->base_mass, sizeof(double) * m->nbody);
    memcpy(m->body_inertia, rb->base_inertia, sizeof(double) * 3 * m->nbody);
    memcpy(m->geom_friction, rb->base_friction, sizeof(double) * 3 * m->ngeom);
    m->body_mass[rb->torso] += e->payload;
    for (int i = 0; i < 3; i++) m->body_inertia[3 * rb->torso + i] *= 1 + e->payload / 12;
    for (int i = 0; i < m->ngeom; i++) m->geom_friction[3 * i] *= e->friction;
    mj_resetData(m, d);
    memcpy(d->qpos, e->qpos, sizeof(double) * m->nq);
    memcpy(d->qvel, e->qvel, sizeof(double) * m->nv);
    mj_forward(m, d);
    memcpy(d->qacc_warmstart, e->warm, sizeof(double) * m->nv);

    static const double still[3] = {0, 0, 0};
    memset(res, 0, sizeof *res);
    res->stood_at = -1;
    State s;
    double fresh = sqrt(1 - e->keep * e->keep), sway = 0;
    int scored = 0, swayed = 0;
    if (e->from) {
        s = saved->s;
        memcpy(d->qpos, saved->qpos, sizeof(double) * m->nq), memcpy(d->qvel, saved->qvel, sizeof(double) * m->nv);
        mj_forward(s.loaded ? loaded : m, d);
        memcpy(d->qacc_warmstart, saved->warm, sizeof(double) * m->nv);
    } else {
        memset(&s, 0, sizeof s);
        s.c.t_goal = s.c.limp = -9, s.c.stood = -1, s.c.boost = 1, s.seg = -1;
        memcpy(s.x, e->noise, sizeof s.x);
    }
    for (int t = e->from; t < e->ticks; ) {
        if (e->save_at && t == e->save_at) {
            saved->s = s;
            memcpy(saved->qpos, d->qpos, sizeof(double) * m->nq), memcpy(saved->qvel, d->qvel, sizeof(double) * m->nv), memcpy(saved->warm, d->qacc_warmstart, sizeof(double) * m->nv);
            return;
        }
        double err[NOISE], g[3], goal[3], tau[N];
        for (int i = 0; i < NOISE; i++) s.x[i] = e->keep * s.x[i] + fresh * e->noise[(t + 1) * NOISE + i], err[i] = s.x[i] * e->size[i];
        observe(m, d, rb, err, e->tilt_bias, &s.ring[t % RING]);
        while (s.seg + 1 < e->ngoals && t >= e->goal_at[s.seg + 1]) {
            s.seg++;
            if (e->spots) {
                const double *to = e->goals[s.seg];
                double a = yaw_of(d->qpos), co = cos(a), si = sin(a);
                s.spot[0] = d->qpos[0] + co * to[0] - si * to[1], s.spot[1] = d->qpos[1] + si * to[0] + co * to[1], s.spot[2] = wrap(a + to[2]);
            }
        }
        memcpy(goal, s.seg < 0 || e->spots ? still : e->goals[s.seg], sizeof goal);
        if (e->spots && s.seg >= 0) {           // the world's plain planner
            double go[3];
            to_go(s.spot, d->qpos, go);
            double v = hypot(go[0], go[1]), cut = v > 1e-9 ? fmin(1, .35 / (1.5 * v)) : 1;
            goal[0] = 1.5 * go[0] * cut, goal[1] = 1.5 * go[1] * cut, goal[2] = clip(1.5 * go[2], -.8, .8);
        }
        for (int i = 0; i < 3; i++) g[i] = rnd(goal[i], 1e4);
        act(&s.c, p, rb, getup, walk, &s.ring[(t > e->late ? t - e->late : 0) % RING], g, rnd(t * .002, 1e3), t > e->late ? e->late : 0, s.holding);

        const Ctl *c = &s.c;
        for (int i = 0; i < N; i++) {
            double cap = i < NB ? 250 : 25, dcap = i < NB ? 40 : 5;
            tau[i] = clip(c->kp[i], 0, cap) * (clip(c->q[i], rb->lo[i], rb->hi[i]) - d->qpos[rb->qa[i]]) - clip(c->kd[i], 0, dcap) * d->qvel[rb->va[i]] + c->tau[i];
            tau[i] = clip(tau[i], -rb->tmax[i], rb->tmax[i]) * e->strength[i];
        }
        if (e->arms_at >= 0) hold_arms(rb, d, &s, t, e->arms_at, tau);
        for (int i = 0; i < N; i++) {
            d->ctrl[rb->aa[i]] = tau[i];
            if (i < NB) res->effort += tau[i] * tau[i] / (rb->tmax[i] * rb->tmax[i]) / NB;
        }
        int pushing = e->push_at >= 0 && t >= e->push_at && t < e->push_at + 50;
        for (int i = 0; i < 2; i++) d->xfrc_applied[6 * rb->torso + i] = pushing ? e->push[i] : 0;
        mj_step(s.loaded ? loaded : m, d);
        t++;

        const double *q = d->qpos, *v = d->qvel, upr = 1 - 2 * (q[4] * q[4] + q[5] * q[5]);
        int standing = q[2] > .6 && upr > .85;
        if (standing) {
            res->up_ticks++;
            if (res->stood_at < 0) res->stood_at = t;
        }
        if (s.was_up && (q[2] < .45 || upr < .45)) res->falls++, res->falls_early += t <= 4000, s.was_up = 0;
        else if (standing) s.was_up = 1;
        if (t == 3000) res->at_6 = standing;
        res->at_end = standing;
        if (s.seg < 0) continue;
        if (e->spots) {                         // only the end of a spot's time counts
            int a = e->goal_at[s.seg], b = s.seg + 1 < e->ngoals ? e->goal_at[s.seg + 1] : e->full;
            if (t <= b - .4 * (b - a)) continue;
        }
        scored++;
        if (!standing) continue;
        if (e->spots) {
            double go[3];
            to_go(s.spot, q, go);
            res->score += clip((.1 - hypot(go[0], go[1])) / .08, 0, 1) * clip((.25 - fabs(go[2])) / .2, 0, 1) * clip((.25 - hypot(v[0], v[1])) / .2, 0, 1);
            goal[0] = goal[1] = goal[2] = 0;
        } else {
            double yaw = yaw_of(q), co = cos(yaw), si = sin(yaw);
            double ex = co * v[0] + si * v[1] - goal[0], ey = co * v[1] - si * v[0] - goal[1], ew = .5 * (v[5] - goal[2]);
            res->score += exp(-(ex * ex + ey * ey + ew * ew) / .09);
        }
        const double *a = d->cvel + 6 * rb->torso;
        sway += a[0] * a[0] + a[1] * a[1] + (a[2] - goal[2]) * (a[2] - goal[2]), swayed++;
    }
    res->score /= scored > 0 ? scored : 1, res->effort /= e->ticks - e->from, res->sway = swayed ? sqrt(sway / swayed) : 0, res->switches = s.c.switches;
}
