/* Many physics steps between two decisions: joint servos through the motors' limits, air drag on the ball, the net, and who touched the ball. */
#include <math.h>
#include <mujoco/mujoco.h>

typedef struct {
    int n, ball_v, ball_q, ball_geom;   /* motors; the ball's first velocity, first position and geom */
    const int *qa, *va;                 /* motor -> qpos, qvel address */
    const double *kp, *kd, *y1, *y2, *x1, *x2;   /* gains; torque with the motion, against it, full up to, none from this speed */
    const int *tag;                     /* geom -> bit reported when it touches the ball (0: ignore) */
    double drag, net_x, dry, near;   /* dry: joint friction as a torque, for the trainer (MuJoCo's own costs a constraint per joint)
                                           near: trainer only, 4 ms steps while the ball is further than this from the pelvis */
} Rig;

/* target: k x n. touch: k. peak: k x n largest |joint speed| / no-load speed. */
void advance(mjModel *m, mjData **ds, int k, int steps, const Rig *r, const double *target, int *touch, double *peak) {
    for (int i = 0; i < k; i++) {
        mjData *d = ds[i];
        const double *q = target + i * r->n;
        double *pk = peak + i * r->n;
        touch[i] = 0;
        int n = steps;
        const double dt = m->opt.timestep;
        if (r->near > 0) {
            double a = d->qpos[r->ball_q] - d->qpos[0], b = d->qpos[r->ball_q + 1] - d->qpos[1];
            if (a * a + b * b > r->near * r->near) n = 5, m->opt.timestep = 0.004;
        }
        for (int s = 0; s < n; s++) {
            for (int j = 0; j < r->n; j++) {
                double w = d->qvel[r->va[j]], a = fabs(w), f = r->kp[j] * (q[j] - d->qpos[r->qa[j]]) - r->kd[j] * w;
                double cap = (f * w > 0 ? r->y1[j] : r->y2[j]) * mju_clip((r->x2[j] - a) / (r->x2[j] - r->x1[j]), 0, 1);
                d->qfrc_applied[r->va[j]] = mju_clip(f, -cap, cap);
                if (r->dry > 0) d->qfrc_applied[r->va[j]] -= r->dry * tanh(10 * w);
                if (a / r->x2[j] > pk[j]) pk[j] = a / r->x2[j];
            }
            double *v = d->qvel + r->ball_v, c = -r->drag * sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
            if (d->qpos[r->ball_q] > r->net_x) c -= 6.0;
            for (int a = 0; a < 3; a++) d->qfrc_applied[r->ball_v + a] = c * v[a];
            mj_step(m, d);
            for (int c = 0; c < d->ncon; c++) {
                int a = d->contact[c].geom1, b = d->contact[c].geom2;
                if (a == r->ball_geom || b == r->ball_geom) touch[i] |= r->tag[a == r->ball_geom ? b : a];
            }
        }
        m->opt.timestep = dt;
    }
}
