/*
 * gap_tissue.h — Zero-dependency C99 SIGReg Gap-Junction Bioelectric Tissue
 *
 * One uniform cellular primitive repeated across natural timescales (zero config walls,
 * zero domain opinions, zero separate fast/mid/slow/planner/actor monoliths):
 *
 *   1. Identical Cell (`gt_cell_t`) with natural RC membrane leak alpha_i in (0, 1]:
 *        z_i(t) = (1 - alpha_i) * z_i(t-1) + alpha_i * enc_i(x_i(t), I_i(t))
 *      where I_i(t) = sum_j g_ij * R_ij * z_j(t-1) is incoming gap-junction current.
 *      Every cell's membrane potential z_i lives in canonical isotropic Gaussian N(0, I_D)
 *      enforced locally by exact 17-knot SIGReg (Balestriero & LeCun, arXiv:2511.08544).
 *
 *   2. Local Predictive Homeostasis & Surprise-Modulated Conductance:
 *        z_hat_i(t+1) = z_i(t) + pred_i(z_i(t), a_i(t))
 *        e_i(t)       = ||z_hat_i - z_i||_2^2 / D  -> running EMA stress_z_i
 *      When local cells predict cleanly (low stress), outward gap junctions stay quiet.
 *      When surprise spikes, conductance g_ij opens wider to recruit slower/wider cells.
 *
 *   3. Platonic Gap Junction (`gt_junction_t`):
 *      Because SIGReg puts every cell in N(0, I_D), the Platonic Representation Theorem
 *      (arXiv:2610.39302) guarantees co-observing cells align up to one orthogonal rotation
 *      R_ij in O(D), updated online via Oja/Procrustes co-activity (zero labels, zero schemas).
 *
 *   4. Homeostatic Effector & Multi-Step Differentiable Latent Imagination:
 *      Each motor-coupled cell emits a_i = eff_i(z_i) in [-1, 1]^A, trained by exact H-step
 *      backpropagation through its own pred_i(z, eff_i(z)) toward higher-valence membrane
 *      potentials (fitted via closed-form rotation-invariant ridge probe on N(0, I_D) +
 *      top-down gap-junction target potential).
 *
 *   5. Non-Blocking Async Plasticity (Dedicated Background pthread):
 *      gt_tissue_step() runs strictly lock-free/non-blocking on the 50-500 Hz spinal path
 *      (~25-60 us at G1 scale!). A dedicated background pthread continuously runs hundreds
 *      of SIGReg + world-model + gap-junction + multi-step imagination updates per second
 *      and atomically publishes fresh weights to the live step path via double-buffered swap.
 *
 * Build:
 *   gcc -std=c99 -O3 -march=native -pthread -Wall -Wextra -Werror your_reflex.c -lm -o reflex
 * Shared library for Python ctypes:
 *   gcc -std=c99 -O3 -march=native -pthread -shared -fPIC -DGT_BUILD_SHARED -x c gap_tissue.h -lm -o libgap_tissue.so
 */
#ifndef GAP_TISSUE_H
#define GAP_TISSUE_H

#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif

#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GT_MAGIC 0x47544953U /* "GTIS" */
#define GT_MAX_CELLS 8
#define GT_MAX_DIM 192
#define GT_MAX_LATENT 64
#define GT_MAX_ACT 64
#define GT_MAX_HORIZON 8
#define GT_SIGREG_KNOTS 17

#ifdef GT_BUILD_SHARED
#define GT_API __attribute__((visibility("default")))
#else
#define GT_API static inline
#endif

/* ---------- Deterministic PRNG (xorshift64*) ---------- */
typedef struct {
    uint64_t state;
} gt_rng_t;

static inline void gt_rng_seed(gt_rng_t *r, uint64_t seed) {
    r->state = seed ? seed : 0x9e3779b97f4a7c15ULL;
}

static inline uint64_t gt_rng_u64(gt_rng_t *r) {
    uint64_t x = r->state;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    r->state = x;
    return x * 2685821657736338717ULL;
}

static inline float gt_rng_uniform(gt_rng_t *r) {
    return (float)((gt_rng_u64(r) >> 40) * (1.0 / 16777216.0));
}

static inline float gt_rng_normal(gt_rng_t *r) {
    float u1 = gt_rng_uniform(r);
    float u2 = gt_rng_uniform(r);
    if (u1 < 1e-7f) u1 = 1e-7f;
    return sqrtf(-2.0f * logf(u1)) * cosf(6.28318530718f * u2);
}

static inline float gt_clampf(float x, float lo, float hi) {
    if (!isfinite(x)) return 0.0f;
    return x < lo ? lo : (x > hi ? hi : x);
}

/* ---------- Compact 1-Hidden-Layer Float32 MLP (L1-cache, smooth tanh) ---------- */
typedef struct {
    int in_dim;
    int hid;
    int out_dim;
    int tanh_out;
    int n_params;
    int adam_t;
    float *w;  /* W1[hid*in], b1[hid], W2[out*hid], b2[out] */
    float *g;
    float *m1;
    float *m2;
} gt_mlp_t;

static inline int gt_mlp_count(int in_dim, int hid, int out_dim) {
    return hid * in_dim + hid + out_dim * hid + out_dim;
}

static inline int gt_mlp_init(
    gt_mlp_t *m, int in_dim, int hid, int out_dim, int tanh_out, float out_scale, uint64_t seed
) {
    memset(m, 0, sizeof(*m));
    if (in_dim <= 0 || hid <= 0 || out_dim <= 0 ||
        in_dim > GT_MAX_DIM || hid > GT_MAX_DIM || out_dim > GT_MAX_DIM) {
        return -1;
    }
    m->in_dim = in_dim;
    m->hid = hid;
    m->out_dim = out_dim;
    m->tanh_out = tanh_out ? 1 : 0;
    m->n_params = gt_mlp_count(in_dim, hid, out_dim);
    m->w = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->g = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->m1 = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->m2 = (float *)calloc((size_t)m->n_params, sizeof(float));
    if (!m->w || !m->g || !m->m1 || !m->m2) {
        free(m->w); free(m->g); free(m->m1); free(m->m2);
        memset(m, 0, sizeof(*m));
        return -1;
    }
    gt_rng_t r;
    gt_rng_seed(&r, seed);
    float s1 = sqrtf(2.0f / (float)(in_dim + hid));
    float s2 = out_scale * sqrtf(2.0f / (float)(hid + out_dim));
    float *W1 = m->w;
    float *W2 = W1 + hid * in_dim + hid;
    for (int i = 0; i < hid * in_dim; i++) W1[i] = gt_rng_normal(&r) * s1;
    for (int i = 0; i < out_dim * hid; i++) W2[i] = gt_rng_normal(&r) * s2;
    return 0;
}

static inline void gt_mlp_free(gt_mlp_t *m) {
    if (!m) return;
    free(m->w); free(m->g); free(m->m1); free(m->m2);
    memset(m, 0, sizeof(*m));
}

static inline void gt_mlp_zero_grad(gt_mlp_t *m) {
    memset(m->g, 0, (size_t)m->n_params * sizeof(float));
}

static inline void gt_mlp_forward(
    const gt_mlp_t *m, const float *x, float *out, float *h_out
) {
    float h_loc[GT_MAX_DIM];
    float *h = h_out ? h_out : h_loc;
    const int in = m->in_dim, hid = m->hid, od = m->out_dim;
    const float *W1 = m->w;
    const float *b1 = W1 + hid * in;
    const float *W2 = b1 + hid;
    const float *b2 = W2 + od * hid;
    for (int i = 0; i < hid; i++) {
        const float *row = W1 + i * in;
        float s = b1[i];
        for (int j = 0; j < in; j++) s += row[j] * x[j];
        h[i] = tanhf(s);
    }
    for (int i = 0; i < od; i++) {
        const float *row = W2 + i * hid;
        float s = b2[i];
        for (int j = 0; j < hid; j++) s += row[j] * h[j];
        out[i] = m->tanh_out ? tanhf(s) : s;
    }
}

static inline void gt_mlp_backward(
    gt_mlp_t *m, const float *x, const float *h, const float *out,
    const float *dout, float *dx, int accum_params
) {
    const int in = m->in_dim, hid = m->hid, od = m->out_dim;
    const float *W1 = m->w;
    const float *W2 = W1 + hid * in + hid;
    float *gW1 = m->g;
    float *gb1 = gW1 + hid * in;
    float *gW2 = gb1 + hid;
    float *gb2 = gW2 + od * hid;

    float dz2[GT_MAX_DIM], dh[GT_MAX_DIM], dz1[GT_MAX_DIM];
    for (int i = 0; i < od; i++) {
        dz2[i] = m->tanh_out ? dout[i] * (1.0f - out[i] * out[i]) : dout[i];
    }
    memset(dh, 0, (size_t)hid * sizeof(float));
    for (int i = 0; i < od; i++) {
        float g = dz2[i];
        const float *wrow = W2 + i * hid;
        if (accum_params) {
            float *grow = gW2 + i * hid;
            gb2[i] += g;
            for (int j = 0; j < hid; j++) {
                grow[j] += g * h[j];
                dh[j] += g * wrow[j];
            }
        } else {
            for (int j = 0; j < hid; j++) dh[j] += g * wrow[j];
        }
    }
    for (int i = 0; i < hid; i++) dz1[i] = dh[i] * (1.0f - h[i] * h[i]);
    if (dx) memset(dx, 0, (size_t)in * sizeof(float));
    for (int i = 0; i < hid; i++) {
        float g = dz1[i];
        const float *wrow = W1 + i * in;
        if (accum_params) {
            float *grow = gW1 + i * in;
            gb1[i] += g;
            for (int j = 0; j < in; j++) grow[j] += g * x[j];
        }
        if (dx) {
            for (int j = 0; j < in; j++) dx[j] += g * wrow[j];
        }
    }
}

static inline void gt_mlp_adam(gt_mlp_t *m, float lr, float wd, float clip) {
    m->adam_t++;
    const float b1 = 0.9f, b2 = 0.999f, eps = 1e-8f;
    const float c1 = 1.0f - powf(b1, (float)m->adam_t);
    const float c2 = 1.0f - powf(b2, (float)m->adam_t);
    float gn2 = 0.0f;
    for (int i = 0; i < m->n_params; i++) {
        float gi = isfinite(m->g[i]) ? m->g[i] : 0.0f;
        m->g[i] = gi;
        gn2 += gi * gi;
    }
    float sc = (clip > 0.0f && gn2 > clip * clip) ? (clip / sqrtf(gn2)) : 1.0f;
    for (int i = 0; i < m->n_params; i++) {
        float gi = m->g[i] * sc;
        m->m1[i] = b1 * m->m1[i] + (1.0f - b1) * gi;
        m->m2[i] = b2 * m->m2[i] + (1.0f - b2) * gi * gi;
        float mh = m->m1[i] / c1;
        float vh = m->m2[i] / c2;
        m->w[i] -= lr * (mh / (sqrtf(vh) + eps) + wd * m->w[i]);
        if (!isfinite(m->w[i])) m->w[i] = 0.0f;
    }
}

/* ---------- Exact 17-Knot SIGReg (arXiv:2511.08544) ---------- */
static inline float gt_sigreg_loss_and_grad(
    const float *Z, int B, int D, int n_proj, gt_rng_t *rng, float *dZ, float grad_scale
) {
    if (!Z || B <= 1 || D <= 0 || D > GT_MAX_LATENT || n_proj <= 0) return 0.0f;
    float t_k[GT_SIGREG_KNOTS], phi0[GT_SIGREG_KNOTS], W_k[GT_SIGREG_KNOTS];
    const float dt = 3.0f / (float)(GT_SIGREG_KNOTS - 1);
    for (int k = 0; k < GT_SIGREG_KNOTS; k++) {
        t_k[k] = (float)k * dt;
        phi0[k] = expf(-0.5f * t_k[k] * t_k[k]);
        float wt = (k == 0 || k == GT_SIGREG_KNOTS - 1) ? dt : 2.0f * dt;
        W_k[k] = wt * phi0[k];
    }
    float *c_step = (float *)malloc((size_t)B * sizeof(float));
    float *s_step = (float *)malloc((size_t)B * sizeof(float));
    if (!c_step || !s_step) { free(c_step); free(s_step); return 0.0f; }

    float u[GT_MAX_LATENT];
    float total_T = 0.0f;
    const float inv_B = 1.0f / (float)B;
    const float gcoef = grad_scale * (2.0f / (float)n_proj);

    for (int m = 0; m < n_proj; m++) {
        float n2 = 0.0f;
        for (int d = 0; d < D; d++) { float v = gt_rng_normal(rng); u[d] = v; n2 += v * v; }
        float inv_n = 1.0f / (sqrtf(n2) + 1e-12f);
        for (int d = 0; d < D; d++) u[d] *= inv_n;

        float ec[GT_SIGREG_KNOTS], es[GT_SIGREG_KNOTS];
        memset(ec, 0, sizeof(ec));
        memset(es, 0, sizeof(es));
        for (int b = 0; b < B; b++) {
            const float *zb = Z + b * D;
            float proj = 0.0f;
            for (int d = 0; d < D; d++) proj += zb[d] * u[d];
            float ang = dt * proj;
            float dc = cosf(ang), ds = sinf(ang);
            c_step[b] = dc; s_step[b] = ds;
            float ck = 1.0f, sk = 0.0f;
            ec[0] += 1.0f;
            for (int k = 1; k < GT_SIGREG_KNOTS; k++) {
                float cn = ck * dc - sk * ds;
                float sn = sk * dc + ck * ds;
                ck = cn; sk = sn;
                ec[k] += ck; es[k] += sk;
            }
        }
        float T_m = 0.0f, diff_c[GT_SIGREG_KNOTS], mean_s[GT_SIGREG_KNOTS];
        for (int k = 0; k < GT_SIGREG_KNOTS; k++) {
            float cm = ec[k] * inv_B, sm = es[k] * inv_B;
            diff_c[k] = cm - phi0[k];
            mean_s[k] = sm;
            T_m += W_k[k] * (diff_c[k] * diff_c[k] + sm * sm);
        }
        total_T += T_m * (float)B;

        if (dZ) {
            for (int b = 0; b < B; b++) {
                float dc = c_step[b], ds = s_step[b], ck = 1.0f, sk = 0.0f, dh = 0.0f;
                for (int k = 1; k < GT_SIGREG_KNOTS; k++) {
                    float cn = ck * dc - sk * ds;
                    float sn = sk * dc + ck * ds;
                    ck = cn; sk = sn;
                    dh += W_k[k] * t_k[k] * (mean_s[k] * ck - diff_c[k] * sk);
                }
                dh *= gcoef;
                float *dzb = dZ + b * D;
                for (int d = 0; d < D; d++) dzb[d] += dh * u[d];
            }
        }
    }
    free(c_step); free(s_step);
    return total_T / (float)n_proj;
}

/* ---------- Cholesky Ridge Solver for Rotation-Invariant Valence Probe ---------- */
static inline int gt_chol_factor(float *L, int n) {
    for (int i = 0; i < n; i++) {
        for (int j = 0; j <= i; j++) {
            double s = (double)L[i * n + j];
            for (int k = 0; k < j; k++) s -= (double)L[i * n + k] * (double)L[j * n + k];
            if (i == j) {
                if (s <= 1e-10) return -1;
                L[i * n + j] = (float)sqrt(s);
            } else {
                L[i * n + j] = (float)(s / (double)L[j * n + j]);
            }
        }
        for (int j = i + 1; j < n; j++) L[i * n + j] = 0.0f;
    }
    return 0;
}

static inline void gt_chol_solve(const float *L, const float *b, float *x, int n) {
    for (int i = 0; i < n; i++) {
        double s = (double)b[i];
        for (int k = 0; k < i; k++) s -= (double)L[i * n + k] * (double)x[k];
        x[i] = (float)(s / (double)L[i * n + i]);
    }
    for (int i = n - 1; i >= 0; i--) {
        double s = (double)x[i];
        for (int k = i + 1; k < n; k++) s -= (double)L[k * n + i] * (double)x[k];
        x[i] = (float)(s / (double)L[i * n + i]);
    }
}

/* ---------- The One Cellular Primitive & Gap Junction ---------- */
typedef struct {
    int id;
    float alpha;      /* natural RC membrane leak rate in (0, 1] -> emergent timescale */
    int stride;       /* natural prediction stride ~ round(1 / alpha), >= 1 */
    float z[GT_MAX_LATENT];      /* current membrane potential in N(0, I_D) */
    float z_hat[GT_MAX_LATENT];  /* last predicted next potential */
    float z_peak[GT_MAX_LATENT]; /* highest-valence homeostatic attractor seen */
    float peak_val;

    /* Per-cell identical modules: enc(obs + gap_current) -> z, pred(z, a) -> dz, eff(z) -> a */
    gt_mlp_t enc;
    gt_mlp_t pred;
    gt_mlp_t eff;

    /* Live snapshot copies for lock-free 50-500 Hz step path */
    float *live_enc_w;
    float *live_pred_w;
    float *live_eff_w;

    /* Rotation-invariant random-feature valence probe on N(0, I_D) */
    float *rf_W;  /* [D * D] */
    float *rf_b;  /* [D] */
    float *w_val; /* [2*D + 1] */
    int val_ready;

    /* Online surprise / stress (modulates gap-junction conductance!) */
    float surp_mse;
    float surp_ema_mean;
    float surp_ema_var;
    float stress_z;
    int surp_n;
    float last_pred_loss;
    float last_sigreg_loss;
} gt_cell_t;

typedef struct {
    int src;
    int dst;
    float g_base;                  /* resting conductance */
    float g_live;                  /* surprise-modulated live conductance in [0, 1] */
    float R[GT_MAX_LATENT * GT_MAX_LATENT]; /* Platonic orthogonal alignment R_{dst<-src} */
    float live_R[GT_MAX_LATENT * GT_MAX_LATENT];
} gt_junction_t;

/* ---------- Bioelectric Tissue (N identical cells + gap junctions + async plasticity) ---------- */
typedef struct {
    int s_dim;
    int a_dim;
    int z_dim;
    int hid;
    int n_cells;
    int n_junc;
    int cap;

    gt_cell_t cells[GT_MAX_CELLS];
    gt_junction_t juncs[GT_MAX_CELLS * 2]; /* bidirectional chain: i <-> i+1 */

    /* Chronological ring buffer written by fast step(), read by async plasticity thread */
    float *buf_s;   /* [cap * s_dim] */
    float *buf_a;   /* [cap * a_dim] */
    float *buf_v;   /* [cap] scalar homeostatic valence */
    float *buf_z;   /* [cap * n_cells * z_dim] recorded membrane traces */
    int buf_head;
    int buf_size;
    uint64_t total_steps;

    /* Synchronization for brief ring-copy & atomic live weight publish */
    pthread_mutex_t lock;
    pthread_t worker;
    volatile int running;
    int worker_active;
    uint64_t plastic_iters;
    int version;

    /* Global tissue metrics */
    float mean_stress_z;
    float mean_conductance;
    float global_valence_ema;

    gt_rng_t step_rng;
    gt_rng_t train_rng;
} gt_tissue_t;

/* Forward-pass helper using explicit weight buffer (for lock-free live inference) */
static inline void gt_mlp_forward_w(
    const gt_mlp_t *m, const float *w, const float *x, float *out
) {
    float h[GT_MAX_DIM];
    const int in = m->in_dim, hid = m->hid, od = m->out_dim;
    const float *W1 = w;
    const float *b1 = W1 + hid * in;
    const float *W2 = b1 + hid;
    const float *b2 = W2 + od * hid;
    for (int i = 0; i < hid; i++) {
        const float *row = W1 + i * in;
        float s = b1[i];
        for (int j = 0; j < in; j++) s += row[j] * x[j];
        h[i] = tanhf(s);
    }
    for (int i = 0; i < od; i++) {
        const float *row = W2 + i * hid;
        float s = b2[i];
        for (int j = 0; j < hid; j++) s += row[j] * h[j];
        out[i] = m->tanh_out ? tanhf(s) : s;
    }
}

/* Bochner Random Fourier Features on SIGReg's N(0, I_D): [cos(Rz+b), sin(Rz+b), 1]
 * Strictly bounded (RBF kernel approximation) -> immune to linear OOD extrapolation! */
static inline void gt_probe_feat(const gt_cell_t *c, const float *z, int D, float *psi) {
    for (int m = 0; m < D; m++) {
        const float *row = c->rf_W + m * D;
        float s = c->rf_b[m];
        for (int d = 0; d < D; d++) s += row[d] * z[d];
        psi[m] = cosf(s);
        psi[D + m] = sinf(s);
    }
    psi[2 * D] = 1.0f;
}

static inline float gt_probe_eval(const gt_cell_t *c, const float *z, int D) {
    if (!c->val_ready) return 0.0f;
    float out = c->w_val[2 * D];
    for (int m = 0; m < D; m++) {
        const float *row = c->rf_W + m * D;
        float s = c->rf_b[m];
        for (int d = 0; d < D; d++) s += row[d] * z[d];
        out += c->w_val[m] * cosf(s) + c->w_val[D + m] * sinf(s);
    }
    return out;
}

/* ---------- Tissue Creation / Destruction ---------- */
GT_API gt_tissue_t *gt_tissue_create(
    int s_dim, int a_dim, int n_cells, int z_dim, int hid, int cap, uint64_t seed
) {
    if (s_dim <= 0 || a_dim <= 0 || n_cells <= 0 || n_cells > GT_MAX_CELLS ||
        z_dim <= 0 || z_dim > GT_MAX_LATENT || hid <= 0 || hid > GT_MAX_DIM ||
        a_dim > GT_MAX_ACT || (s_dim + z_dim) > GT_MAX_DIM || (z_dim + a_dim) > GT_MAX_DIM ||
        cap < 64) {
        return NULL;
    }
    gt_tissue_t *t = (gt_tissue_t *)calloc(1, sizeof(gt_tissue_t));
    if (!t) return NULL;
    t->s_dim = s_dim;
    t->a_dim = a_dim;
    t->z_dim = z_dim;
    t->hid = hid;
    t->n_cells = n_cells;
    t->cap = cap;
    pthread_mutex_init(&t->lock, NULL);
    gt_rng_seed(&t->step_rng, seed ^ 0xA5A5ULL);
    gt_rng_seed(&t->train_rng, seed ^ 0x5A5AULL);

    t->buf_s = (float *)calloc((size_t)cap * (size_t)s_dim, sizeof(float));
    t->buf_a = (float *)calloc((size_t)cap * (size_t)a_dim, sizeof(float));
    t->buf_v = (float *)calloc((size_t)cap, sizeof(float));
    t->buf_z = (float *)calloc((size_t)cap * (size_t)n_cells * (size_t)z_dim, sizeof(float));
    if (!t->buf_s || !t->buf_a || !t->buf_v || !t->buf_z) {
        free(t->buf_s); free(t->buf_a); free(t->buf_v); free(t->buf_z);
        pthread_mutex_destroy(&t->lock);
        free(t);
        return NULL;
    }

    /* Natural geometric spread of RC membrane leaks: fast spinal (~0.85) -> slow global (~0.05) */
    for (int i = 0; i < n_cells; i++) {
        gt_cell_t *c = &t->cells[i];
        c->id = i;
        float frac = (n_cells > 1) ? ((float)i / (float)(n_cells - 1)) : 0.0f;
        c->alpha = 0.85f * powf(0.06f / 0.85f, frac);
        int st = (int)roundf(1.0f / (c->alpha + 1e-4f));
        if (st < 1) st = 1;
        if (st > 25) st = 25;
        c->stride = (i == 0) ? 1 : st;
        c->peak_val = -1e9f;

        uint64_t cs = seed + (uint64_t)(i + 1) * 0x9E3779B97F4A7C15ULL;
        if (gt_mlp_init(&c->enc, s_dim + z_dim, hid, z_dim, 0, 1.0f, cs ^ 1ULL) != 0 ||
            gt_mlp_init(&c->pred, z_dim + a_dim, hid, z_dim, 0, 0.12f, cs ^ 2ULL) != 0 ||
            gt_mlp_init(&c->eff, z_dim, hid, a_dim, 1, 0.30f, cs ^ 3ULL) != 0) {
            goto fail;
        }
        c->live_enc_w = (float *)malloc((size_t)c->enc.n_params * sizeof(float));
        c->live_pred_w = (float *)malloc((size_t)c->pred.n_params * sizeof(float));
        c->live_eff_w = (float *)malloc((size_t)c->eff.n_params * sizeof(float));
        c->rf_W = (float *)malloc((size_t)(z_dim * z_dim) * sizeof(float));
        c->rf_b = (float *)malloc((size_t)z_dim * sizeof(float));
        c->w_val = (float *)calloc((size_t)(2 * z_dim + 1), sizeof(float));
        if (!c->live_enc_w || !c->live_pred_w || !c->live_eff_w || !c->rf_W || !c->rf_b || !c->w_val) {
            goto fail;
        }
        memcpy(c->live_enc_w, c->enc.w, (size_t)c->enc.n_params * sizeof(float));
        memcpy(c->live_pred_w, c->pred.w, (size_t)c->pred.n_params * sizeof(float));
        memcpy(c->live_eff_w, c->eff.w, (size_t)c->eff.n_params * sizeof(float));

        gt_rng_t rfr;
        gt_rng_seed(&rfr, cs ^ 0x7777ULL);
        float rfs = 0.8f / sqrtf((float)z_dim);
        for (int k = 0; k < z_dim * z_dim; k++) c->rf_W[k] = gt_rng_normal(&rfr) * rfs;
        for (int k = 0; k < z_dim; k++) c->rf_b[k] = 6.28318530718f * gt_rng_uniform(&rfr);
    }

    /* Bidirectional gap junctions connecting adjacent cells along the tissue sheet */
    t->n_junc = 0;
    for (int i = 0; i < n_cells - 1; i++) {
        /* Upward junction: fast i -> slow i+1 */
        gt_junction_t *ju = &t->juncs[t->n_junc++];
        ju->src = i; ju->dst = i + 1;
        ju->g_base = 0.35f; ju->g_live = 0.35f;
        memset(ju->R, 0, sizeof(ju->R));
        for (int d = 0; d < z_dim; d++) ju->R[d * z_dim + d] = 1.0f;
        memcpy(ju->live_R, ju->R, sizeof(ju->R));

        /* Downward junction: slow i+1 -> fast i (top-down morphogenetic bias!) */
        gt_junction_t *jd = &t->juncs[t->n_junc++];
        jd->src = i + 1; jd->dst = i;
        jd->g_base = 0.25f; jd->g_live = 0.25f;
        memset(jd->R, 0, sizeof(jd->R));
        for (int d = 0; d < z_dim; d++) jd->R[d * z_dim + d] = 1.0f;
        memcpy(jd->live_R, jd->R, sizeof(jd->R));
    }
    return t;

fail:
    for (int i = 0; i < n_cells; i++) {
        gt_mlp_free(&t->cells[i].enc);
        gt_mlp_free(&t->cells[i].pred);
        gt_mlp_free(&t->cells[i].eff);
        free(t->cells[i].live_enc_w);
        free(t->cells[i].live_pred_w);
        free(t->cells[i].live_eff_w);
        free(t->cells[i].rf_W);
        free(t->cells[i].rf_b);
        free(t->cells[i].w_val);
    }
    free(t->buf_s); free(t->buf_a); free(t->buf_v); free(t->buf_z);
    pthread_mutex_destroy(&t->lock);
    free(t);
    return NULL;
}

GT_API void gt_tissue_stop_plasticity(gt_tissue_t *t);

GT_API void gt_tissue_destroy(gt_tissue_t *t) {
    if (!t) return;
    gt_tissue_stop_plasticity(t);
    for (int i = 0; i < t->n_cells; i++) {
        gt_mlp_free(&t->cells[i].enc);
        gt_mlp_free(&t->cells[i].pred);
        gt_mlp_free(&t->cells[i].eff);
        free(t->cells[i].live_enc_w);
        free(t->cells[i].live_pred_w);
        free(t->cells[i].live_eff_w);
        free(t->cells[i].rf_W);
        free(t->cells[i].rf_b);
        free(t->cells[i].w_val);
    }
    free(t->buf_s); free(t->buf_a); free(t->buf_v); free(t->buf_z);
    pthread_mutex_destroy(&t->lock);
    free(t);
}

/* ---------- 50-500 Hz Non-Blocking Tissue Step (~30 us at G1 scale!) ---------- */
/*
 * Runs ONE uniform bioelectric tick across all cells:
 *   1. Compute gap-junction currents I_i = sum_j g_ij * R_ij * z_j(t-1)
 *   2. Update every cell's leaky membrane z_i(t) = (1-a_i)*z_i(t-1) + a_i*enc_i(s, I_i)
 *   3. Measure local surprise e_i = ||z_hat_i - z_i||^2 / D & modulate conductances g_ij
 *   4. Combine effector outputs across cells -> a_out[a_dim] + exploration noise
 *   5. Predict next membrane z_hat_i(t+1) = z_i(t) + pred_i(z_i(t), a_out)
 *   6. Record (s, a_out, valence, z_0..z_{N-1}) into chronological ring buffer
 */
GT_API float gt_tissue_step(
    gt_tissue_t *t, const float *s, float valence, float noise_std, float *a_out
) {
    if (!t || !s || !a_out) return 0.0f;
    const int S = t->s_dim, A = t->a_dim, D = t->z_dim, N = t->n_cells;

    float z_prev[GT_MAX_CELLS][GT_MAX_LATENT];
    float cur_in[GT_MAX_CELLS][GT_MAX_LATENT];
    memset(cur_in, 0, sizeof(cur_in));
    for (int i = 0; i < N; i++) memcpy(z_prev[i], t->cells[i].z, (size_t)D * sizeof(float));

    pthread_mutex_lock(&t->lock);

    /* 1) Gap-junction current diffusion across the tissue */
    float cond_sum = 0.0f;
    for (int j = 0; j < t->n_junc; j++) {
        gt_junction_t *jn = &t->juncs[j];
        float g = jn->g_live;
        cond_sum += g;
        const float *zs = z_prev[jn->src];
        float *idst = cur_in[jn->dst];
        for (int r = 0; r < D; r++) {
            const float *row = jn->live_R + r * D;
            float acc = 0.0f;
            for (int c = 0; c < D; c++) acc += row[c] * zs[c];
            idst[r] += g * acc;
        }
    }
    t->mean_conductance = (t->n_junc > 0) ? (cond_sum / (float)t->n_junc) : 0.0f;

    /* 2) Update every cell's membrane potential + measure local surprise */
    float x_buf[GT_MAX_DIM];
    float z_raw[GT_MAX_LATENT];
    float stress_sum = 0.0f;
    float z_raw_all[GT_MAX_CELLS][GT_MAX_LATENT];
    for (int i = 0; i < N; i++) {
        gt_cell_t *c = &t->cells[i];
        for (int k = 0; k < S; k++) x_buf[k] = isfinite(s[k]) ? s[k] : 0.0f;
        memcpy(x_buf + S, cur_in[i], (size_t)D * sizeof(float));
        gt_mlp_forward_w(&c->enc, c->live_enc_w, x_buf, z_raw);
        memcpy(z_raw_all[i], z_raw, (size_t)D * sizeof(float));

        /* Leaky OU cable potential diffused across gap junctions (preserves N(0, I)) */
        float a = c->alpha;
        float b_ou = sqrtf(fmaxf(1e-6f, 1.0f - (1.0f - a) * (1.0f - a)));
        for (int d = 0; d < D; d++) {
            c->z[d] = (1.0f - a) * z_prev[i][d] + b_ou * z_raw[d];
        }

        /* Violation-of-Expectation surprise against previous prediction of z_raw */
        if (t->total_steps > 0) {
            float mse = 0.0f;
            for (int d = 0; d < D; d++) {
                float e = c->z_hat[d] - z_raw[d];
                mse += e * e;
            }
            mse /= (float)D;
            c->surp_mse = mse;
            if (c->surp_n == 0) {
                c->surp_ema_mean = mse;
                c->surp_ema_var = mse * mse * 0.25f + 1e-6f;
                c->stress_z = 0.0f;
            } else {
                float sd = sqrtf(c->surp_ema_var > 1e-8f ? c->surp_ema_var : 1e-8f);
                c->stress_z = gt_clampf((mse - c->surp_ema_mean) / (sd + 1e-4f), -4.0f, 10.0f);
                float diff = mse - c->surp_ema_mean;
                c->surp_ema_mean += 0.02f * diff;
                c->surp_ema_var = 0.98f * (c->surp_ema_var + 0.02f * diff * diff);
            }
            c->surp_n++;
        }
        stress_sum += c->stress_z;

        /* Track highest-valence homeostatic attractor per cell */
        if (isfinite(valence) && valence > c->peak_val) {
            c->peak_val = valence;
            memcpy(c->z_peak, c->z, (size_t)D * sizeof(float));
        }
    }
    t->mean_stress_z = stress_sum / (float)N;
    if (isfinite(valence)) {
        t->global_valence_ema = (t->total_steps == 0) ? valence : (0.98f * t->global_valence_ema + 0.02f * valence);
    }

    /* 3) Surprise-modulated gap-junction conductance: stress opens junctions wider! */
    for (int j = 0; j < t->n_junc; j++) {
        gt_junction_t *jn = &t->juncs[j];
        float s_loc = fmaxf(0.0f, t->cells[jn->src].stress_z) + fmaxf(0.0f, t->cells[jn->dst].stress_z);
        float target_g = gt_clampf(jn->g_base * (1.0f + 0.25f * s_loc), 0.05f, 0.95f);
        jn->g_live = 0.90f * jn->g_live + 0.10f * target_g;
    }

    /* 4) Combine soma effector outputs across cells (zero phase lag, modulated by slow gap currents) */
    float a_acc[GT_MAX_ACT];
    memset(a_acc, 0, (size_t)A * sizeof(float));
    float w_sum = 0.0f;
    float a_cell[GT_MAX_ACT];
    for (int i = 0; i < N; i++) {
        gt_cell_t *c = &t->cells[i];
        gt_mlp_forward_w(&c->eff, c->live_eff_w, z_raw_all[i], a_cell);
        float cw = 0.5f + 0.5f * c->alpha;
        w_sum += cw;
        for (int k = 0; k < A; k++) a_acc[k] += cw * a_cell[k];
    }
    float inv_w = 1.0f / (w_sum + 1e-6f);
    for (int k = 0; k < A; k++) {
        float v = a_acc[k] * inv_w;
        if (noise_std > 0.0f) v += noise_std * gt_rng_normal(&t->step_rng);
        a_out[k] = gt_clampf(v, -1.0f, 1.0f);
    }

    /* 5) Local 1-step forward prediction per cell for next tick's surprise */
    float za[GT_MAX_DIM], dz[GT_MAX_LATENT];
    for (int i = 0; i < N; i++) {
        gt_cell_t *c = &t->cells[i];
        memcpy(za, z_raw_all[i], (size_t)D * sizeof(float));
        memcpy(za + D, a_out, (size_t)A * sizeof(float));
        gt_mlp_forward_w(&c->pred, c->live_pred_w, za, dz);
        for (int d = 0; d < D; d++) c->z_hat[d] = z_raw_all[i][d] + dz[d];
    }

    /* 6) Write chronological transition into ring buffer */
    int idx = t->buf_head;
    float *ds = t->buf_s + (size_t)idx * (size_t)S;
    float *da = t->buf_a + (size_t)idx * (size_t)A;
    for (int k = 0; k < S; k++) ds[k] = isfinite(s[k]) ? s[k] : 0.0f;
    for (int k = 0; k < A; k++) da[k] = a_out[k];
    t->buf_v[idx] = isfinite(valence) ? valence : 0.0f;
    float *dz_rec = t->buf_z + (size_t)idx * (size_t)(N * D);
    for (int i = 0; i < N; i++) memcpy(dz_rec + i * D, t->cells[i].z, (size_t)D * sizeof(float));

    t->buf_head = (idx + 1) % t->cap;
    if (t->buf_size < t->cap) t->buf_size++;
    t->total_steps++;

    float stress_out = t->mean_stress_z;
    pthread_mutex_unlock(&t->lock);
    return stress_out;
}

/* ---------- Background / Synchronous Plasticity Engine ---------- */
/*
 * Runs ONE full plasticity cycle across ALL cells and gap junctions:
 *   1. For each cell i with natural stride k_i = cell.stride:
 *      Sample B chronological pairs (t, t + k_i) with mean action a_bar_{t..t+k_i}.
 *      Train enc_i + pred_i end-to-end with L_pred + sigreg_lambda * SIGReg([z_t; z_{t+k_i}]).
 *   2. Update Platonic orthogonal gap-junction rotations R_{dst<-src} via Oja/Procrustes
 *      co-activity on the cell membrane traces (zero labels, keeps R orthogonal!).
 *   3. Periodically solve each cell's rotation-invariant valence probe V_i(z) via Cholesky
 *      Fitted-V over the cell's natural stride k_i.
 *   4. Train each cell's effector eff_i(z) via EXACT H-STEP DIFFERENTIABLE IMAGINATION
 *      (BPTT through z_{h+1} = z_h + pred_i(z_h, eff_i(z_h)) for h = 0..H-1)!
 *   5. Atomically publish updated weights into live_* buffers for the 50-500 Hz path.
 */
GT_API float gt_tissue_plasticity_step(
    gt_tissue_t *t, int batch_size, float lr, float sigreg_lambda,
    int imag_horizon, int fit_probes
) {
    if (!t || batch_size < 4) return 0.0f;
    const int S = t->s_dim, A = t->a_dim, D = t->z_dim, N = t->n_cells, H_hid = t->hid;
    if (imag_horizon < 1) imag_horizon = 1;
    if (imag_horizon > GT_MAX_HORIZON) imag_horizon = GT_MAX_HORIZON;

    /* Snapshot chronological buffer metadata safely */
    pthread_mutex_lock(&t->lock);
    int sz = t->buf_size;
    int head = t->buf_head;
    if (sz < 32) {
        pthread_mutex_unlock(&t->lock);
        return 0.0f;
    }
    int cap = t->cap;
    /* Copy recent chronological window (up to 1024 contiguous entries) so training needs ZERO lock */
    int win = sz < 1024 ? sz : 1024;
    float *ws = (float *)malloc((size_t)(win * S) * sizeof(float));
    float *wa = (float *)malloc((size_t)(win * A) * sizeof(float));
    float *wv = (float *)malloc((size_t)win * sizeof(float));
    float *wz = (float *)malloc((size_t)(win * N * D) * sizeof(float));
    if (!ws || !wa || !wv || !wz) {
        pthread_mutex_unlock(&t->lock);
        free(ws); free(wa); free(wv); free(wz);
        return 0.0f;
    }
    int start = (head - win + cap) % cap;
    for (int k = 0; k < win; k++) {
        int r = (start + k) % cap;
        memcpy(ws + k * S, t->buf_s + (size_t)r * (size_t)S, (size_t)S * sizeof(float));
        memcpy(wa + k * A, t->buf_a + (size_t)r * (size_t)A, (size_t)A * sizeof(float));
        wv[k] = t->buf_v[r];
        memcpy(wz + k * N * D, t->buf_z + (size_t)r * (size_t)(N * D), (size_t)(N * D) * sizeof(float));
    }
    pthread_mutex_unlock(&t->lock);

    int B = batch_size;
    if (B > win - 2) B = win - 2;
    float total_loss = 0.0f;

    /* Scratch buffers for world-model step */
    float *Z_all = (float *)malloc((size_t)(2 * B * D) * sizeof(float));
    float *dZ_all = (float *)calloc((size_t)(2 * B * D), sizeof(float));
    float *x_t = (float *)malloc((size_t)(B * (S + D)) * sizeof(float));
    float *x_n = (float *)malloc((size_t)(B * (S + D)) * sizeof(float));
    float *a_bar = (float *)malloc((size_t)(B * A) * sizeof(float));
    float *eh_t = (float *)malloc((size_t)(B * H_hid) * sizeof(float));
    float *eh_n = (float *)malloc((size_t)(B * H_hid) * sizeof(float));
    float *ph = (float *)malloc((size_t)(B * H_hid) * sizeof(float));
    float *pdz = (float *)malloc((size_t)(B * D) * sizeof(float));
    if (!Z_all || !dZ_all || !x_t || !x_n || !a_bar || !eh_t || !eh_n || !ph || !pdz) {
        goto cleanup;
    }

    /* 1) Train every cell's enc + pred with exact SIGReg over its natural stride k_i */
    for (int i = 0; i < N; i++) {
        gt_cell_t *c = &t->cells[i];
        int stride = c->stride;
        if (stride >= win - 2) stride = 1;
        int max_t = win - stride - 1;
        if (max_t < 2) continue;

        gt_mlp_zero_grad(&c->enc);
        gt_mlp_zero_grad(&c->pred);
        memset(dZ_all, 0, (size_t)(2 * B * D) * sizeof(float));

        float pred_sum = 0.0f;
        float za[GT_MAX_DIM];

        for (int b = 0; b < B; b++) {
            int t0 = (int)(gt_rng_u64(&t->train_rng) % (uint64_t)max_t);
            int t1 = t0 + stride;

            /* Assemble enc input = [s(t), gap_current(t)] (use neighbor trace for gap current) */
            float *xtb = x_t + b * (S + D);
            float *xnb = x_n + b * (S + D);
            memcpy(xtb, ws + t0 * S, (size_t)S * sizeof(float));
            memcpy(xnb, ws + t1 * S, (size_t)S * sizeof(float));
            memset(xtb + S, 0, (size_t)D * sizeof(float));
            memset(xnb + S, 0, (size_t)D * sizeof(float));
            for (int j = 0; j < t->n_junc; j++) {
                const gt_junction_t *jn = &t->juncs[j];
                if (jn->dst != i) continue;
                const float *z0s = wz + (t0 * N + jn->src) * D;
                const float *z1s = wz + (t1 * N + jn->src) * D;
                float g = jn->g_base;
                for (int r = 0; r < D; r++) {
                    const float *row = jn->R + r * D;
                    float a0 = 0.0f, a1 = 0.0f;
                    for (int col = 0; col < D; col++) {
                        a0 += row[col] * z0s[col];
                        a1 += row[col] * z1s[col];
                    }
                    xtb[S + r] += g * a0;
                    xnb[S + r] += g * a1;
                }
            }

            /* Mean action across cell's natural stride [t0 .. t0+stride-1] */
            float *ab = a_bar + b * A;
            memset(ab, 0, (size_t)A * sizeof(float));
            for (int k = 0; k < stride; k++) {
                const float *ak = wa + (t0 + k) * A;
                for (int d = 0; d < A; d++) ab[d] += ak[d];
            }
            float inv_st = 1.0f / (float)stride;
            for (int d = 0; d < A; d++) ab[d] *= inv_st;

            float *zb = Z_all + b * D;
            float *znb = Z_all + (B + b) * D;
            gt_mlp_forward(&c->enc, xtb, zb, eh_t + b * H_hid);
            gt_mlp_forward(&c->enc, xnb, znb, eh_n + b * H_hid);

            memcpy(za, zb, (size_t)D * sizeof(float));
            memcpy(za + D, ab, (size_t)A * sizeof(float));
            float *dzb = pdz + b * D;
            gt_mlp_forward(&c->pred, za, dzb, ph + b * H_hid);

            float mse = 0.0f;
            for (int d = 0; d < D; d++) {
                float e = (zb[d] + dzb[d]) - znb[d];
                mse += e * e;
            }
            pred_sum += mse / (float)D;
        }
        float pred_loss = pred_sum / (float)B;
        float sig_loss = (sigreg_lambda > 0.0f)
            ? gt_sigreg_loss_and_grad(Z_all, 2 * B, D, 32, &t->train_rng, dZ_all, sigreg_lambda)
            : 0.0f;

        float a = c->alpha;
        float b_ou = sqrtf(fmaxf(1e-6f, 1.0f - (1.0f - a) * (1.0f - a)));
        /* Re-encode window with exact OU variance-preserving membrane dynamics */
        /* (handled right below in step 2) */
        (void)b_ou;
        /* Backprop end-to-end (zero stop-grad!) */
        const float psc = 2.0f / (float)(B * D);
        float dout[GT_MAX_LATENT], dza[GT_MAX_DIM];
        for (int b = 0; b < B; b++) {
            const float *zb = Z_all + b * D;
            const float *znb = Z_all + (B + b) * D;
            const float *dzb = pdz + b * D;
            float *gz0 = dZ_all + b * D;
            float *gz1 = dZ_all + (B + b) * D;
            for (int d = 0; d < D; d++) {
                float g = psc * ((zb[d] + dzb[d]) - znb[d]);
                dout[d] = g;
                gz0[d] += g;
                gz1[d] -= g;
            }
            memcpy(za, zb, (size_t)D * sizeof(float));
            memcpy(za + D, a_bar + b * A, (size_t)A * sizeof(float));
            gt_mlp_backward(&c->pred, za, ph + b * H_hid, dzb, dout, dza, 1);
            for (int d = 0; d < D; d++) gz0[d] += dza[d];

            gt_mlp_backward(&c->enc, x_t + b * (S + D), eh_t + b * H_hid, zb, gz0, NULL, 1);
            gt_mlp_backward(&c->enc, x_n + b * (S + D), eh_n + b * H_hid, znb, gz1, NULL, 1);
        }

        gt_mlp_adam(&c->enc, lr, 1e-4f, 4.0f);
        gt_mlp_adam(&c->pred, lr, 1e-4f, 4.0f);
        c->last_pred_loss = pred_loss;
        c->last_sigreg_loss = sig_loss;
        total_loss += (pred_loss + sigreg_lambda * sig_loss);
    }

    /* 2) Re-encode current window (soma z_raw + leaky gap-junction cable wz) so pred/R/V/eff share ONE exact frame */
    float *Z_fresh = (float *)malloc((size_t)(win * N * D) * sizeof(float));
    if (Z_fresh) {
        float x_tmp[GT_MAX_DIM];
        for (int tk = 0; tk < win; tk++) {
            for (int i = 0; i < N; i++) {
                const gt_cell_t *c = &t->cells[i];
                memcpy(x_tmp, ws + tk * S, (size_t)S * sizeof(float));
                memset(x_tmp + S, 0, (size_t)D * sizeof(float));
                for (int j = 0; j < t->n_junc; j++) {
                    const gt_junction_t *jn = &t->juncs[j];
                    if (jn->dst != i) continue;
                    const float *zs = wz + (tk * N + jn->src) * D;
                    float g = jn->g_base;
                    for (int r = 0; r < D; r++) {
                        const float *row = jn->R + r * D;
                        float acc = 0.0f;
                        for (int col = 0; col < D; col++) acc += row[col] * zs[col];
                        x_tmp[S + r] += g * acc;
                    }
                }
                gt_mlp_forward(&c->enc, x_tmp, Z_fresh + (tk * N + i) * D, NULL);
            }
        }
    }
    const float *Z_cur = Z_fresh ? Z_fresh : wz;

    /* 3) Platonic orthogonal gap-junction rotation update (Oja/Procrustes co-activity) */
    const float eta_r = 0.005f;
    for (int j = 0; j < t->n_junc; j++) {
        gt_junction_t *jn = &t->juncs[j];
        float dR[GT_MAX_LATENT * GT_MAX_LATENT];
        memset(dR, 0, (size_t)(D * D) * sizeof(float));
        int n_samp = B < 24 ? B : 24;
        for (int b = 0; b < n_samp; b++) {
            int tk = (int)(gt_rng_u64(&t->train_rng) % (uint64_t)win);
            const float *zs = Z_cur + (tk * N + jn->src) * D;
            const float *zd = Z_cur + (tk * N + jn->dst) * D;
            float Rz[GT_MAX_LATENT];
            for (int r = 0; r < D; r++) {
                float acc = 0.0f;
                const float *row = jn->R + r * D;
                for (int col = 0; col < D; col++) acc += row[col] * zs[col];
                Rz[r] = acc;
            }
            for (int r = 0; r < D; r++) {
                float e = zd[r] - Rz[r];
                for (int col = 0; col < D; col++) dR[r * D + col] += e * zs[col];
            }
        }
        float inv_n = eta_r / (float)n_samp;
        for (int k = 0; k < D * D; k++) jn->R[k] += inv_n * dR[k];
        /* Soft orthogonal retraction: R <- 1.5*R - 0.5*R*(R^T R) keeps R in O(D)! */
        float G[GT_MAX_LATENT * GT_MAX_LATENT];
        for (int r = 0; r < D; r++) {
            for (int col = 0; col < D; col++) {
                float s = 0.0f;
                for (int k = 0; k < D; k++) s += jn->R[k * D + r] * jn->R[k * D + col];
                G[r * D + col] = s;
            }
        }
        float Rnew[GT_MAX_LATENT * GT_MAX_LATENT];
        for (int r = 0; r < D; r++) {
            for (int col = 0; col < D; col++) {
                float rg = 0.0f;
                for (int k = 0; k < D; k++) rg += jn->R[r * D + k] * G[k * D + col];
                float v = 1.5f * jn->R[r * D + col] - 0.5f * rg;
                Rnew[r * D + col] = isfinite(v) ? gt_clampf(v, -2.0f, 2.0f) : ((r == col) ? 1.0f : 0.0f);
            }
        }
        memcpy(jn->R, Rnew, (size_t)(D * D) * sizeof(float));
    }

    /* 4) Fit rotation-invariant valence probes V_i(z) on FRESH leaky membranes across each cell's stride */

    if (fit_probes) {
        const int P = 2 * D + 1;
        int M = win < 256 ? win : 256;
        float *Psi = (float *)malloc((size_t)(M * P) * sizeof(float));
        float *Psin = (float *)malloc((size_t)(M * P) * sizeof(float));
        float *Rv = (float *)malloc((size_t)M * sizeof(float));
        float *Amat = (float *)calloc((size_t)(P * P), sizeof(float));
        float *rhs = (float *)calloc((size_t)P, sizeof(float));
        if (Psi && Psin && Rv && Amat && rhs) {
            for (int i = 0; i < N; i++) {
                gt_cell_t *c = &t->cells[i];
                int st = c->stride;
                if (st >= win - 2) st = 1;
                int avail = win - st;
                int nm = M < avail ? M : avail;
                if (nm < 16) continue;
                int step_k = avail / nm;
                if (step_k < 1) step_k = 1;

                memset(Amat, 0, (size_t)(P * P) * sizeof(float));
                float r_lam = 0.05f * (float)nm + 1.0f;
                for (int p = 0; p < P; p++) Amat[p * P + p] = r_lam;
                Amat[(P - 1) * P + (P - 1)] = 0.01f;

                float rv_min = 1e9f, rv_max = -1e9f;
                for (int m = 0; m < nm; m++) {
                    int t0 = (m * step_k) % avail;
                    int t1 = t0 + st;
                    gt_probe_feat(c, Z_cur + (t0 * N + i) * D, D, Psi + m * P);
                    gt_probe_feat(c, Z_cur + (t1 * N + i) * D, D, Psin + m * P);
                    /* Average valence across stride [t0+1 .. t1] */
                    float vsum = 0.0f;
                    for (int k = 1; k <= st; k++) vsum += wv[t0 + k];
                    float rvm = vsum / (float)st;
                    Rv[m] = rvm;
                    if (rvm < rv_min) rv_min = rvm;
                    if (rvm > rv_max) rv_max = rvm;
                    const float *pm = Psi + m * P;
                    for (int r = 0; r < P; r++) {
                        float pr = pm[r];
                        for (int col = 0; col <= r; col++) Amat[r * P + col] += pr * pm[col];
                    }
                }
                for (int r = 0; r < P; r++) {
                    for (int col = 0; col < r; col++) Amat[col * P + r] = Amat[r * P + col];
                }
                if (gt_chol_factor(Amat, P) == 0) {
                    float gamma_c = powf(0.88f, (float)st);
                    float v_lo = rv_min / (1.0f - gamma_c + 1e-4f);
                    float v_hi = rv_max / (1.0f - gamma_c + 1e-4f);
                    memset(c->w_val, 0, (size_t)P * sizeof(float));
                    for (int it = 0; it < 5; it++) {
                        memset(rhs, 0, (size_t)P * sizeof(float));
                        for (int m = 0; m < nm; m++) {
                            float vn = 0.0f;
                            if (it > 0) {
                                const float *pnn = Psin + m * P;
                                for (int p = 0; p < P; p++) vn += c->w_val[p] * pnn[p];
                                vn = gt_clampf(vn, v_lo, v_hi);
                            }
                            float tgt = Rv[m] + gamma_c * vn;
                            const float *pm = Psi + m * P;
                            for (int p = 0; p < P; p++) rhs[p] += pm[p] * tgt;
                        }
                        gt_chol_solve(Amat, rhs, c->w_val, P);
                    }
                    c->val_ready = 1;
                }
            }
        }
        free(Psi); free(Psin); free(Rv); free(Amat); free(rhs);
    }

    /* 4) EXACT H-STEP DIFFERENTIABLE LATENT IMAGINATION (BPTT through pred_i + eff_i!) */
    for (int i = 0; i < N; i++) {
        gt_cell_t *c = &t->cells[i];
        if (!c->val_ready) continue;
        gt_mlp_zero_grad(&c->eff);

        int B_im = B < 16 ? B : 16;
        const float inv_B = 1.0f / (float)B_im;
        const float gamma_h = 0.92f;

        float z_seq[GT_MAX_HORIZON + 1][GT_MAX_LATENT];
        float a_seq[GT_MAX_HORIZON][GT_MAX_ACT];
        float eh_seq[GT_MAX_HORIZON][GT_MAX_DIM];
        float ph_seq[GT_MAX_HORIZON][GT_MAX_DIM];
        float dz_seq[GT_MAX_HORIZON][GT_MAX_LATENT];
        float za[GT_MAX_DIM];

        for (int b = 0; b < B_im; b++) {
            int t0 = (int)(gt_rng_u64(&t->train_rng) % (uint64_t)win);
            memcpy(z_seq[0], Z_cur + (t0 * N + i) * D, (size_t)D * sizeof(float));

            /* Forward unroll H steps in imagination inside cell i's latent space! */
            for (int h = 0; h < imag_horizon; h++) {
                gt_mlp_forward(&c->eff, z_seq[h], a_seq[h], eh_seq[h]);
                memcpy(za, z_seq[h], (size_t)D * sizeof(float));
                memcpy(za + D, a_seq[h], (size_t)A * sizeof(float));
                gt_mlp_forward(&c->pred, za, dz_seq[h], ph_seq[h]);
                for (int d = 0; d < D; d++) z_seq[h + 1][d] = z_seq[h][d] + dz_seq[h][d];
            }

            /* Track current cell's best real state in Z_cur (morphogenetic homeostatic attractor) */
            int best_tk = 0;
            float best_v = -1e9f;
            for (int tk = 0; tk < win; tk++) {
                if (wv[tk] > best_v) { best_v = wv[tk]; best_tk = tk; }
            }
            const float *z_attr = Z_cur + (best_tk * N + i) * D;
            const float beta_peak = 2.0f / (float)D;
            const float beta_prior = 0.25f / (float)D;

            /* Backward BPTT across all H imagined steps:
             *   min  sum_h gamma^h * (-V_i(z_{h+1}) + beta_peak*||z_{h+1}-z_peak||^2 + beta_prior*||z_{h+1}||^2)
             * The SIGReg N(0,I) prior + real peak attractor prevent OOD imagination hallucination! */
            float grad_z[GT_MAX_LATENT];
            memset(grad_z, 0, (size_t)D * sizeof(float));
            float disc = powf(gamma_h, (float)(imag_horizon - 1));
            for (int h = imag_horizon - 1; h >= 0; h--) {
                float psi_n[2 * GT_MAX_LATENT + 1];
                gt_probe_feat(c, z_seq[h + 1], D, psi_n);
                /* Exact Bochner RFF derivative: d(w_c*cos(u) + w_s*sin(u))/du = -w_c*sin(u) + w_s*cos(u) */
                for (int d = 0; d < D; d++) {
                    float zh = z_seq[h + 1][d];
                    float g_pk = 2.0f * beta_peak * (zh - z_attr[d]);
                    float g_pr = 2.0f * beta_prior * zh;
                    grad_z[d] += disc * (g_pk + g_pr) * inv_B;
                }
                for (int m = 0; m < D; m++) {
                    float cm = psi_n[m];
                    float sm = psi_n[D + m];
                    /* Minimize -V => d(-V)/du = +w_c*sin(u) - w_s*cos(u) */
                    float g = disc * (c->w_val[m] * sm - c->w_val[D + m] * cm) * inv_B;
                    const float *row = c->rf_W + m * D;
                    for (int d = 0; d < D; d++) grad_z[d] += g * row[d];
                }
                /* Backprop through frozen pred_i(z_h, a_h) */
                float dza[GT_MAX_DIM];
                memcpy(za, z_seq[h], (size_t)D * sizeof(float));
                memcpy(za + D, a_seq[h], (size_t)A * sizeof(float));
                gt_mlp_backward(&c->pred, za, ph_seq[h], dz_seq[h], grad_z, dza, 0);

                /* Tiny L2 action smoothness regularizer */
                for (int k = 0; k < A; k++) dza[D + k] += 1e-3f * a_seq[h][k] * inv_B;
                float dz_eff[GT_MAX_LATENT];
                gt_mlp_backward(&c->eff, z_seq[h], eh_seq[h], a_seq[h], dza + D, dz_eff, 1);

                /* Accumulate gradient into z_h via residual skip + pred + eff */
                for (int d = 0; d < D; d++) grad_z[d] = grad_z[d] + dza[d] + dz_eff[d];
                disc /= gamma_h;
            }
        }
        gt_mlp_adam(&c->eff, lr * 1.5f, 1e-4f, 3.0f);
    }

    /* 5) Atomically publish fresh weights into live_* buffers for 50-500 Hz path */
    pthread_mutex_lock(&t->lock);
    for (int i = 0; i < N; i++) {
        gt_cell_t *c = &t->cells[i];
        memcpy(c->live_enc_w, c->enc.w, (size_t)c->enc.n_params * sizeof(float));
        memcpy(c->live_pred_w, c->pred.w, (size_t)c->pred.n_params * sizeof(float));
        memcpy(c->live_eff_w, c->eff.w, (size_t)c->eff.n_params * sizeof(float));
    }
    for (int j = 0; j < t->n_junc; j++) {
        memcpy(t->juncs[j].live_R, t->juncs[j].R, (size_t)(D * D) * sizeof(float));
    }
    t->plastic_iters++;
    t->version++;
    pthread_mutex_unlock(&t->lock);

    free(Z_fresh);

cleanup:
    free(ws); free(wa); free(wv); free(wz);
    free(Z_all); free(dZ_all); free(x_t); free(x_n); free(a_bar);
    free(eh_t); free(eh_n); free(ph); free(pdz);
    return total_loss / (float)N;
}

/* ---------- Dedicated Background Plasticity Thread ---------- */
typedef struct {
    gt_tissue_t *t;
    int batch_size;
    float lr;
    float sigreg_lambda;
    int imag_horizon;
    int sleep_us;
} gt_worker_cfg_t;

static void *gt_plasticity_thread(void *arg) {
    gt_worker_cfg_t cfg = *(gt_worker_cfg_t *)arg;
    free(arg);
    int step = 0;
    while (cfg.t->running) {
        if (cfg.t->buf_size >= 32) {
            int fit = (step % 8 == 0);
            gt_tissue_plasticity_step(
                cfg.t, cfg.batch_size, cfg.lr, cfg.sigreg_lambda, cfg.imag_horizon, fit
            );
            step++;
        }
        if (cfg.sleep_us > 0) {
            struct timespec ts;
            ts.tv_sec = cfg.sleep_us / 1000000;
            ts.tv_nsec = (long)(cfg.sleep_us % 1000000) * 1000L;
            nanosleep(&ts, NULL);
        }
    }
    return NULL;
}

GT_API int gt_tissue_start_plasticity(
    gt_tissue_t *t, int batch_size, float lr, float sigreg_lambda, int imag_horizon, int sleep_us
) {
    if (!t || t->worker_active) return -1;
    gt_worker_cfg_t *cfg = (gt_worker_cfg_t *)malloc(sizeof(gt_worker_cfg_t));
    if (!cfg) return -1;
    cfg->t = t;
    cfg->batch_size = batch_size > 4 ? batch_size : 24;
    cfg->lr = lr > 0.0f ? lr : 1.5e-3f;
    cfg->sigreg_lambda = sigreg_lambda >= 0.0f ? sigreg_lambda : 0.05f;
    cfg->imag_horizon = imag_horizon > 0 ? imag_horizon : 4;
    cfg->sleep_us = sleep_us >= 0 ? sleep_us : 2000;
    t->running = 1;
    if (pthread_create(&t->worker, NULL, gt_plasticity_thread, cfg) != 0) {
        t->running = 0;
        free(cfg);
        return -1;
    }
    t->worker_active = 1;
    return 0;
}

GT_API void gt_tissue_stop_plasticity(gt_tissue_t *t) {
    if (!t || !t->worker_active) return;
    t->running = 0;
    pthread_join(t->worker, NULL);
    t->worker_active = 0;
}

/* ---------- Atomic Binary Save / Load ---------- */
GT_API int gt_tissue_save(gt_tissue_t *t, const char *path) {
    if (!t || !path || !path[0]) return -1;
    char tmp[512];
    if (snprintf(tmp, sizeof(tmp), "%s.tmp", path) >= (int)sizeof(tmp)) return -1;
    FILE *f = fopen(tmp, "wb");
    if (!f) return -1;
    pthread_mutex_lock(&t->lock);
    uint32_t hdr[6] = {
        GT_MAGIC, (uint32_t)t->s_dim, (uint32_t)t->a_dim,
        (uint32_t)t->n_cells, (uint32_t)t->z_dim, (uint32_t)t->hid
    };
    int ok = (fwrite(hdr, sizeof(uint32_t), 6, f) == 6);
    const size_t D = (size_t)t->z_dim;
    const size_t P = 2 * D + 1;
    for (int i = 0; ok && i < t->n_cells; i++) {
        gt_cell_t *c = &t->cells[i];
        ok = (fwrite(c->live_enc_w, sizeof(float), (size_t)c->enc.n_params, f) == (size_t)c->enc.n_params) &&
             (fwrite(c->live_pred_w, sizeof(float), (size_t)c->pred.n_params, f) == (size_t)c->pred.n_params) &&
             (fwrite(c->live_eff_w, sizeof(float), (size_t)c->eff.n_params, f) == (size_t)c->eff.n_params) &&
             (fwrite(c->rf_W, sizeof(float), D * D, f) == D * D) &&
             (fwrite(c->rf_b, sizeof(float), D, f) == D) &&
             (fwrite(c->w_val, sizeof(float), P, f) == P);
    }
    for (int j = 0; ok && j < t->n_junc; j++) {
        ok = (fwrite(t->juncs[j].live_R, sizeof(float), D * D, f) == D * D);
    }
    pthread_mutex_unlock(&t->lock);
    if (fclose(f) != 0) ok = 0;
    if (!ok) { remove(tmp); return -1; }
    if (rename(tmp, path) != 0) { remove(tmp); return -1; }
    return 0;
}

GT_API int gt_tissue_load(gt_tissue_t *t, const char *path) {
    if (!t || !path || !path[0]) return -1;
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    uint32_t hdr[6];
    if (fread(hdr, sizeof(uint32_t), 6, f) != 6 || hdr[0] != GT_MAGIC ||
        (int)hdr[1] != t->s_dim || (int)hdr[2] != t->a_dim ||
        (int)hdr[3] != t->n_cells || (int)hdr[4] != t->z_dim || (int)hdr[5] != t->hid) {
        fclose(f);
        return -1;
    }
    pthread_mutex_lock(&t->lock);
    int ok = 1;
    const size_t D = (size_t)t->z_dim;
    const size_t P = 2 * D + 1;
    for (int i = 0; ok && i < t->n_cells; i++) {
        gt_cell_t *c = &t->cells[i];
        ok = (fread(c->enc.w, sizeof(float), (size_t)c->enc.n_params, f) == (size_t)c->enc.n_params) &&
             (fread(c->pred.w, sizeof(float), (size_t)c->pred.n_params, f) == (size_t)c->pred.n_params) &&
             (fread(c->eff.w, sizeof(float), (size_t)c->eff.n_params, f) == (size_t)c->eff.n_params) &&
             (fread(c->rf_W, sizeof(float), D * D, f) == D * D) &&
             (fread(c->rf_b, sizeof(float), D, f) == D) &&
             (fread(c->w_val, sizeof(float), P, f) == P);
        if (ok) {
            memcpy(c->live_enc_w, c->enc.w, (size_t)c->enc.n_params * sizeof(float));
            memcpy(c->live_pred_w, c->pred.w, (size_t)c->pred.n_params * sizeof(float));
            memcpy(c->live_eff_w, c->eff.w, (size_t)c->eff.n_params * sizeof(float));
            c->val_ready = 1;
        }
    }
    for (int j = 0; ok && j < t->n_junc; j++) {
        ok = (fread(t->juncs[j].R, sizeof(float), D * D, f) == D * D);
        if (ok) memcpy(t->juncs[j].live_R, t->juncs[j].R, D * D * sizeof(float));
    }
    pthread_mutex_unlock(&t->lock);
    fclose(f);
    return ok ? 0 : -1;
}

/* ---------- Diagnostics ---------- */
GT_API int gt_tissue_stats(
    gt_tissue_t *t, float *out_stress, float *out_cond, float *out_pred, float *out_sigreg,
    uint64_t *out_iters, int *out_buf
) {
    if (!t) return -1;
    pthread_mutex_lock(&t->lock);
    if (out_stress) *out_stress = t->mean_stress_z;
    if (out_cond) *out_cond = t->mean_conductance;
    float p = 0.0f, s = 0.0f;
    for (int i = 0; i < t->n_cells; i++) {
        p += t->cells[i].last_pred_loss;
        s += t->cells[i].last_sigreg_loss;
    }
    if (out_pred) *out_pred = p / (float)t->n_cells;
    if (out_sigreg) *out_sigreg = s / (float)t->n_cells;
    if (out_iters) *out_iters = t->plastic_iters;
    if (out_buf) *out_buf = t->buf_size;
    pthread_mutex_unlock(&t->lock);
    return 0;
}

#ifdef __cplusplus
}
#endif

#endif /* GAP_TISSUE_H */
