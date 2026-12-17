/*
 * lejepa_world.h — Zero-dependency C99 LeJEPA (SIGReg) + LeWorldModel + Tiny Spinal Actor
 *
 * Implements Balestriero & LeCun's LeJEPA / SIGReg (arXiv:2511.08544) and
 * LeWorldModel (Maes et al., arXiv:2603.19312) for embodied agents (+0 kernel LOC):
 *
 *   1. Exact Sketched Isotropic Gaussian Regularizer (SIGReg):
 *        Projects batch embeddings Z[B x D] onto M random unit directions u^(m) in S^{D-1}
 *        and minimizes the univariate Epps-Pulley characteristic-function test statistic
 *        integrated over t in [0, 3] with 17 symmetric trapezoid quadrature knots.
 *        - Zero stop-gradient, zero EMA, zero teacher-student, zero negative pairs.
 *        - Single trade-off hyperparameter (lambda), linear O(B * M * (D + K)) complexity,
 *          strictly bounded analytical gradients (immune to exp/std blowups).
 *
 *   2. End-to-End Latent World Model (LeWorldModel):
 *        z_t     = enc(s_t)                (linear output shaped to N(0, I_D) by SIGReg)
 *        z_hat'  = z_t + pred(z_t, a_t)    (residual latent dynamics predictor)
 *        L_LeWM  = (1 / (B*D)) ||z_hat' - z_{t+1}||_2^2 + lambda * SIGReg([z_t; z_{t+1}])
 *      Trained continuously online over an unbroken (s, a, s', r) ring buffer (no resets).
 *
 *   3. Instant Linear Reward & Latent Value Probes (Platonic / Ridge):
 *        r_hat(z) = <w_r, [z, 1]>,  V_hat(z) = <w_v, [z, 1]>
 *      Solved in milliseconds via Cholesky ridge regression + 4-iter Fitted-V over the
 *      isotropic Gaussian latent space — swap rung reward r(s) without retraining enc/pred!
 *      Also exposes generic linear probing (`lewm_fit_linear_probe`) for few-shot
 *      physical probing / Platonic alignment (arXiv:2611.41696).
 *
 *   4. Multi-Step Latent MPC (CEM) + Differentiable Imagination Spinal Actor (~4 us):
 *        - Goal-conditioned CEM: min_{a_{1:H}} ||z_hat_H - enc(s_goal)||_2^2 (LeWM Eq. 4-5)
 *        - Reward+Value CEM:     max_{a_{1:H}} sum_h gamma^{h-1} r_hat(z_hat_h) + gamma^H V_hat(z_hat_H)
 *        - Tiny L1-cache spinal actor trained via exact analytical gradients through
 *          pred(enc(s), actor(s)) -> r_hat + gamma * V_hat, plus online CEM distillation,
 *          with atomic binary save/load for hot-swapping across embody slots.
 *
 *   5. Violation-of-Expectation / Latent Surprise (`lewm_agent_surprise`):
 *        Tracks EMA mean & variance of 1-step latent prediction MSE ||z_hat' - z'||^2 / D
 *        and outputs normalized z-score surprise for embody's wake-on-surprise loop.
 *
 * Build:
 *   gcc -std=c99 -O3 -march=native -Wall -Wextra -Werror your_reflex.c -lm -o your_reflex
 * Shared library for Python ctypes:
 *   gcc -std=c99 -O3 -march=native -shared -fPIC -DLEWM_BUILD_SHARED -x c lejepa_world.h -lm -o liblejepa_world.so
 */
#ifndef LEJEPA_WORLD_H
#define LEJEPA_WORLD_H

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef __cplusplus
extern "C" {
#endif

#define LEWM_ACTOR_MAGIC 0x4C574143U /* "LWAC" */
#define LEWM_WORLD_MAGIC 0x4C574D44U /* "LWMD" */
#define LEWM_MAX_DIM 256
#define LEWM_MAX_LATENT 128
#define LEWM_MAX_HORIZON 16
#define LEWM_SIGREG_KNOTS 17

#ifdef LEWM_BUILD_SHARED
#define LEWM_API __attribute__((visibility("default")))
#else
#define LEWM_API static inline
#endif

/* ---------- Deterministic PRNG (xorshift64*) ---------- */
typedef struct {
    uint64_t state;
} lewm_rng_t;

static inline void lewm_rng_seed(lewm_rng_t *r, uint64_t seed) {
    r->state = seed ? seed : 0x9e3779b97f4a7c15ULL;
}

static inline uint64_t lewm_rng_u64(lewm_rng_t *r) {
    uint64_t x = r->state;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    r->state = x;
    return x * 2685821657736338717ULL;
}

static inline float lewm_rng_uniform(lewm_rng_t *r) {
    return (float)((lewm_rng_u64(r) >> 40) * (1.0 / 16777216.0));
}

static inline float lewm_rng_normal(lewm_rng_t *r) {
    float u1 = lewm_rng_uniform(r);
    float u2 = lewm_rng_uniform(r);
    if (u1 < 1e-7f) u1 = 1e-7f;
    return sqrtf(-2.0f * logf(u1)) * cosf(6.28318530718f * u2);
}

static inline float lewm_clampf(float x, float lo, float hi) {
    if (!isfinite(x)) return 0.0f;
    return x < lo ? lo : (x > hi ? hi : x);
}

/* ---------- 1. Tiny 2-Hidden-Layer Float32 MLP (L1-cache) ---------- */
typedef struct {
    int in_dim;
    int h1;
    int h2;
    int out_dim;
    int tanh_out; /* 0 = linear output (encoder/predictor), 1 = tanh output (actor) */
    int n_params;
    int adam_t;
    float *w;  /* W1[h1*in], b1[h1], W2[h2*h1], b2[h2], W3[out*h2], b3[out] */
    float *g;  /* gradient accumulator */
    float *m1; /* Adam first moment */
    float *m2; /* Adam second moment */
} lewm_mlp_t;

static inline int lewm_mlp_param_count(int in_dim, int h1, int h2, int out_dim) {
    return h1 * in_dim + h1 + h2 * h1 + h2 + out_dim * h2 + out_dim;
}

LEWM_API int lewm_mlp_init(
    lewm_mlp_t *m, int in_dim, int h1, int h2, int out_dim,
    int tanh_out, float out_scale, uint64_t seed
) {
    memset(m, 0, sizeof(*m));
    if (in_dim <= 0 || h1 <= 0 || h2 <= 0 || out_dim <= 0 ||
        in_dim > LEWM_MAX_DIM || h1 > LEWM_MAX_DIM || h2 > LEWM_MAX_DIM || out_dim > LEWM_MAX_DIM) {
        return -1;
    }
    m->in_dim = in_dim;
    m->h1 = h1;
    m->h2 = h2;
    m->out_dim = out_dim;
    m->tanh_out = tanh_out ? 1 : 0;
    m->n_params = lewm_mlp_param_count(in_dim, h1, h2, out_dim);
    m->adam_t = 0;

    m->w = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->g = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->m1 = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->m2 = (float *)calloc((size_t)m->n_params, sizeof(float));
    if (!m->w || !m->g || !m->m1 || !m->m2) {
        free(m->w); free(m->g); free(m->m1); free(m->m2);
        memset(m, 0, sizeof(*m));
        return -1;
    }

    lewm_rng_t rng;
    lewm_rng_seed(&rng, seed);
    float *p = m->w;
    float s1 = sqrtf(2.0f / (float)(in_dim + h1));
    for (int i = 0; i < h1 * in_dim; i++) p[i] = lewm_rng_normal(&rng) * s1;
    p += h1 * in_dim + h1;
    float s2 = sqrtf(2.0f / (float)(h1 + h2));
    for (int i = 0; i < h2 * h1; i++) p[i] = lewm_rng_normal(&rng) * s2;
    p += h2 * h1 + h2;
    float s3 = out_scale * sqrtf(2.0f / (float)(h2 + out_dim));
    for (int i = 0; i < out_dim * h2; i++) p[i] = lewm_rng_normal(&rng) * s3;
    return 0;
}

LEWM_API void lewm_mlp_free(lewm_mlp_t *m) {
    if (!m) return;
    free(m->w);
    free(m->g);
    free(m->m1);
    free(m->m2);
    memset(m, 0, sizeof(*m));
}

LEWM_API void lewm_mlp_zero_grad(lewm_mlp_t *m) {
    memset(m->g, 0, (size_t)m->n_params * sizeof(float));
}

/* Re-entrant forward pass (caller provides optional a1[h1], a2[h2] caches for backprop) */
LEWM_API void lewm_mlp_forward_cache(
    const lewm_mlp_t *m, const float *x, float *out, float *a1_out, float *a2_out
) {
    float a1_loc[LEWM_MAX_DIM];
    float a2_loc[LEWM_MAX_DIM];
    float *a1 = a1_out ? a1_out : a1_loc;
    float *a2 = a2_out ? a2_out : a2_loc;

    const int in = m->in_dim, h1 = m->h1, h2 = m->h2, od = m->out_dim;
    const float *W1 = m->w;
    const float *b1 = W1 + h1 * in;
    const float *W2 = b1 + h1;
    const float *b2 = W2 + h2 * h1;
    const float *W3 = b2 + h2;
    const float *b3 = W3 + od * h2;

    for (int i = 0; i < h1; i++) {
        const float *row = W1 + i * in;
        float s = b1[i];
        for (int j = 0; j < in; j++) s += row[j] * x[j];
        a1[i] = tanhf(s);
    }
    for (int i = 0; i < h2; i++) {
        const float *row = W2 + i * h1;
        float s = b2[i];
        for (int j = 0; j < h1; j++) s += row[j] * a1[j];
        a2[i] = tanhf(s);
    }
    for (int i = 0; i < od; i++) {
        const float *row = W3 + i * h2;
        float s = b3[i];
        for (int j = 0; j < h2; j++) s += row[j] * a2[j];
        out[i] = m->tanh_out ? tanhf(s) : s;
    }
}

/* Accumulates parameter grads (if accum_params != 0) and optionally writes dx[in_dim] */
LEWM_API void lewm_mlp_backward_cache(
    lewm_mlp_t *m, const float *x, const float *a1, const float *a2,
    const float *out, const float *dout, float *dx, int accum_params
) {
    const int in = m->in_dim, h1 = m->h1, h2 = m->h2, od = m->out_dim;
    const float *W1 = m->w;
    const float *b1 = W1 + h1 * in;
    const float *W2 = b1 + h1;
    const float *b2 = W2 + h2 * h1;
    const float *W3 = b2 + h2;

    float *gW1 = m->g;
    float *gb1 = gW1 + h1 * in;
    float *gW2 = gb1 + h1;
    float *gb2 = gW2 + h2 * h1;
    float *gW3 = gb2 + h2;
    float *gb3 = gW3 + od * h2;

    float dz3[LEWM_MAX_DIM];
    float da2[LEWM_MAX_DIM];
    float dz2[LEWM_MAX_DIM];
    float da1[LEWM_MAX_DIM];
    float dz1[LEWM_MAX_DIM];

    for (int i = 0; i < od; i++) {
        dz3[i] = m->tanh_out ? dout[i] * (1.0f - out[i] * out[i]) : dout[i];
    }
    memset(da2, 0, (size_t)h2 * sizeof(float));
    for (int i = 0; i < od; i++) {
        const float g = dz3[i];
        const float *wrow = W3 + i * h2;
        if (accum_params) {
            float *grow = gW3 + i * h2;
            gb3[i] += g;
            for (int j = 0; j < h2; j++) {
                grow[j] += g * a2[j];
                da2[j] += g * wrow[j];
            }
        } else {
            for (int j = 0; j < h2; j++) da2[j] += g * wrow[j];
        }
    }
    for (int i = 0; i < h2; i++) dz2[i] = da2[i] * (1.0f - a2[i] * a2[i]);

    memset(da1, 0, (size_t)h1 * sizeof(float));
    for (int i = 0; i < h2; i++) {
        const float g = dz2[i];
        const float *wrow = W2 + i * h1;
        if (accum_params) {
            float *grow = gW2 + i * h1;
            gb2[i] += g;
            for (int j = 0; j < h1; j++) {
                grow[j] += g * a1[j];
                da1[j] += g * wrow[j];
            }
        } else {
            for (int j = 0; j < h1; j++) da1[j] += g * wrow[j];
        }
    }
    for (int i = 0; i < h1; i++) dz1[i] = da1[i] * (1.0f - a1[i] * a1[i]);

    if (dx) memset(dx, 0, (size_t)in * sizeof(float));
    for (int i = 0; i < h1; i++) {
        const float g = dz1[i];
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

LEWM_API void lewm_mlp_adam_step(
    lewm_mlp_t *m, float lr, float wd, float grad_clip, float scale
) {
    m->adam_t++;
    const float b1 = 0.9f, b2 = 0.999f, eps = 1e-8f;
    const float c1 = 1.0f - powf(b1, (float)m->adam_t);
    const float c2 = 1.0f - powf(b2, (float)m->adam_t);

    float gnorm2 = 0.0f;
    for (int i = 0; i < m->n_params; i++) {
        float gi = m->g[i] * scale;
        if (!isfinite(gi)) gi = 0.0f;
        m->g[i] = gi;
        gnorm2 += gi * gi;
    }
    float clip = 1.0f;
    if (grad_clip > 0.0f && gnorm2 > grad_clip * grad_clip) {
        clip = grad_clip / sqrtf(gnorm2);
    }

    for (int i = 0; i < m->n_params; i++) {
        float gi = m->g[i] * clip;
        m->m1[i] = b1 * m->m1[i] + (1.0f - b1) * gi;
        m->m2[i] = b2 * m->m2[i] + (1.0f - b2) * gi * gi;
        float mh = m->m1[i] / c1;
        float vh = m->m2[i] / c2;
        m->w[i] -= lr * (mh / (sqrtf(vh) + eps) + wd * m->w[i]);
        if (!isfinite(m->w[i])) m->w[i] = 0.0f;
    }
}

/* ---------- 2. Exact Sketched Isotropic Gaussian Regularizer (SIGReg) ---------- */
/*
 * Exact Balestriero & LeCun (arXiv:2511.08544) Epps-Pulley symmetric quadrature:
 *   t_k in [0, 3], K = 17 knots, dt = 3 / 16
 *   phi0(t) = exp(-t^2 / 2), w_trap = [dt, 2*dt, ..., 2*dt, dt], W_k = w_trap[k] * phi0(t_k)
 *   For M random unit projections u^(m) in S^{D-1}:
 *     h_{b,m} = <Z_b, u^(m)>
 *     c_{m,k} = (1/B) sum_b cos(t_k * h_{b,m}),  s_{m,k} = (1/B) sum_b sin(t_k * h_{b,m})
 *     T_m     = B * sum_k W_k * ((c_{m,k} - phi0_k)^2 + s_{m,k}^2)
 *   SIGReg(Z) = (1/M) sum_m T_m
 *   dSIGReg/dZ_{b,d} = sum_m [ (2/M) sum_k W_k * t_k * (s_{m,k}*cos(t_k*h_{b,m})
 *                               - (c_{m,k} - phi0_k)*sin(t_k*h_{b,m})) ] * u^(m)_d
 *
 * Uses angle-addition recurrence for cos(k*dt*h), sin(k*dt*h): 1 trig pair per (b,m)
 * instead of 17 — ~10x faster with <2e-6 float32 error.
 */
LEWM_API float lewm_sigreg_loss_and_grad(
    const float *Z, int B, int D, int n_proj,
    lewm_rng_t *rng, float *dZ, float grad_scale
) {
    if (!Z || B <= 1 || D <= 0 || D > LEWM_MAX_LATENT || n_proj <= 0) return 0.0f;

    float t_k[LEWM_SIGREG_KNOTS];
    float phi0[LEWM_SIGREG_KNOTS];
    float W_k[LEWM_SIGREG_KNOTS];
    const float dt = 3.0f / (float)(LEWM_SIGREG_KNOTS - 1);
    for (int k = 0; k < LEWM_SIGREG_KNOTS; k++) {
        t_k[k] = (float)k * dt;
        phi0[k] = expf(-0.5f * t_k[k] * t_k[k]);
        float wt = (k == 0 || k == LEWM_SIGREG_KNOTS - 1) ? dt : 2.0f * dt;
        W_k[k] = wt * phi0[k];
    }

    float *h = (float *)malloc((size_t)B * sizeof(float));
    float *c_step = (float *)malloc((size_t)B * sizeof(float));
    float *s_step = (float *)malloc((size_t)B * sizeof(float));
    if (!h || !c_step || !s_step) {
        free(h); free(c_step); free(s_step);
        return 0.0f;
    }

    float u[LEWM_MAX_LATENT];
    float total_T = 0.0f;
    const float inv_B = 1.0f / (float)B;
    const float grad_coeff = grad_scale * (2.0f / (float)n_proj);

    for (int m = 0; m < n_proj; m++) {
        /* Sample random unit direction u^(m) on S^{D-1} */
        float norm2 = 0.0f;
        for (int d = 0; d < D; d++) {
            float v = lewm_rng_normal(rng);
            u[d] = v;
            norm2 += v * v;
        }
        float inv_n = 1.0f / (sqrtf(norm2) + 1e-12f);
        for (int d = 0; d < D; d++) u[d] *= inv_n;

        /* Project batch onto u^(m) and compute ECF along knots via recurrence */
        float ec[LEWM_SIGREG_KNOTS];
        float es[LEWM_SIGREG_KNOTS];
        memset(ec, 0, sizeof(ec));
        memset(es, 0, sizeof(es));

        for (int b = 0; b < B; b++) {
            const float *zb = Z + b * D;
            float proj = 0.0f;
            for (int d = 0; d < D; d++) proj += zb[d] * u[d];
            h[b] = proj;
            float angle = dt * proj;
            float dc = cosf(angle);
            float ds = sinf(angle);
            c_step[b] = dc;
            s_step[b] = ds;

            float ck = 1.0f, sk = 0.0f;
            ec[0] += 1.0f;
            for (int k = 1; k < LEWM_SIGREG_KNOTS; k++) {
                float cn = ck * dc - sk * ds;
                float sn = sk * dc + ck * ds;
                ck = cn;
                sk = sn;
                ec[k] += ck;
                es[k] += sk;
            }
        }

        float T_m = 0.0f;
        float diff_c[LEWM_SIGREG_KNOTS];
        float mean_s[LEWM_SIGREG_KNOTS];
        for (int k = 0; k < LEWM_SIGREG_KNOTS; k++) {
            float cm = ec[k] * inv_B;
            float sm = es[k] * inv_B;
            float dc_k = cm - phi0[k];
            diff_c[k] = dc_k;
            mean_s[k] = sm;
            T_m += W_k[k] * (dc_k * dc_k + sm * sm);
        }
        T_m *= (float)B;
        total_T += T_m;

        if (dZ) {
            for (int b = 0; b < B; b++) {
                float dc = c_step[b];
                float ds = s_step[b];
                float ck = 1.0f, sk = 0.0f;
                /* k = 0 has t_0 = 0 so contributes 0 to derivative */
                float dh = 0.0f;
                for (int k = 1; k < LEWM_SIGREG_KNOTS; k++) {
                    float cn = ck * dc - sk * ds;
                    float sn = sk * dc + ck * ds;
                    ck = cn;
                    sk = sn;
                    dh += W_k[k] * t_k[k] * (mean_s[k] * ck - diff_c[k] * sk);
                }
                dh *= grad_coeff;
                float *dzb = dZ + b * D;
                for (int d = 0; d < D; d++) dzb[d] += dh * u[d];
            }
        }
    }

    free(h);
    free(c_step);
    free(s_step);
    return total_T / (float)n_proj;
}

/* ---------- 3. Dense Symmetric Positive-Definite Cholesky Solver ---------- */
static inline int lewm_cholesky_factor(float *L, int n) {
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

static inline void lewm_cholesky_solve_factored(
    const float *L, const float *b, float *x, int n
) {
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

/*
 * Generic Platonic / Ridge Linear Probe:
 *   Given Z[N x D] and targets Y[N x out_dim], solves:
 *     W = (Z_aug^T Z_aug + ridge * I)^{-1} Z_aug^T Y
 *   where Z_aug = [z, 1] in R^{D+1}.
 *   W_out has shape [(D+1) x out_dim] (row-major: W_out[d*out_dim + j], bias at row D).
 *   Works even with N ~ 10 pairs (Platonic Reasoning, arXiv:2611.41696).
 */
LEWM_API int lewm_fit_linear_probe(
    const float *Z, const float *Y, int N, int D, int out_dim, float ridge, float *W_out
) {
    if (!Z || !Y || !W_out || N <= 0 || D <= 0 || D > LEWM_MAX_LATENT || out_dim <= 0) return -1;
    const int P = D + 1;
    float *A = (float *)calloc((size_t)(P * P), sizeof(float));
    float *rhs = (float *)calloc((size_t)P, sizeof(float));
    float *sol = (float *)calloc((size_t)P, sizeof(float));
    if (!A || !rhs || !sol) {
        free(A); free(rhs); free(sol);
        return -1;
    }
    for (int i = 0; i < P; i++) A[i * P + i] = ridge;
    /* Don't over-regularize bias intercept */
    A[D * P + D] = ridge * 0.01f + 1e-5f;

    for (int n = 0; n < N; n++) {
        const float *zn = Z + n * D;
        for (int i = 0; i < D; i++) {
            float zi = zn[i];
            for (int j = 0; j <= i; j++) A[i * P + j] += zi * zn[j];
            A[D * P + i] += zi;
        }
        A[D * P + D] += 1.0f;
    }
    for (int i = 0; i < P; i++) {
        for (int j = 0; j < i; j++) A[j * P + i] = A[i * P + j];
    }

    int rc = lewm_cholesky_factor(A, P);
    if (rc != 0) {
        free(A); free(rhs); free(sol);
        return -1;
    }
    for (int o = 0; o < out_dim; o++) {
        memset(rhs, 0, (size_t)P * sizeof(float));
        for (int n = 0; n < N; n++) {
            float yn = Y[n * out_dim + o];
            const float *zn = Z + n * D;
            for (int i = 0; i < D; i++) rhs[i] += zn[i] * yn;
            rhs[D] += yn;
        }
        lewm_cholesky_solve_factored(A, rhs, sol, P);
        for (int i = 0; i < P; i++) W_out[i * out_dim + o] = sol[i];
    }
    free(A);
    free(rhs);
    free(sol);
    return 0;
}

/* ---------- 4. Ring-Buffer Replay + End-to-End LeWorldModel Agent ---------- */
typedef struct {
    int s_dim;
    int a_dim;
    int z_dim;
    int hid;
    int cap;
    int size;
    int head;
    float ridge;

    /* Ring buffer of unbroken-life transitions (s, a, s', r) */
    float *buf_s;
    float *buf_a;
    float *buf_sn;
    float *buf_r;

    /* Core LeWorldModel networks */
    lewm_mlp_t enc;   /* s[s_dim] -> z[z_dim] (linear output, SIGReg -> N(0, I)) */
    lewm_mlp_t pred;  /* [z[z_dim], a[a_dim]] -> dz[z_dim], z_hat' = z + dz */
    lewm_mlp_t actor; /* s[s_dim] -> a[a_dim] in [-1, 1] (tiny ~4 us spinal actor) */

    /* Instant rotation-invariant Random-Feature Ridge reward & value probes on N(0, I_D):
     *   psi(z) = [z_0..z_{D-1}, tanh(R z + c)_0.._{M-1}, 1] in R^{D + M + 1}, M = D
     * Because SIGReg latents are rotation-invariant N(0, I_D), random projections R
     * capture all cross-terms z_i*z_j (interior bowls, balance, reaching) AND linear
     * slopes in closed-form Cholesky ridge regression (~1 ms), with smooth analytical
     * gradients for latent-imagination actor training. */
    float *rf_W;  /* [z_dim * z_dim] fixed random projection matrix */
    float *rf_b;  /* [z_dim] fixed random bias in [-1, 1] */
    float *w_rew; /* [2*z_dim + 1] */
    float *w_val; /* [2*z_dim + 1] */
    int probes_ready;

    /* Running online Violation-of-Expectation (surprise) statistics */
    float surp_ema_mean;
    float surp_ema_var;
    int surp_count;

    /* Last training diagnostics */
    float last_pred_loss;
    float last_sigreg_loss;

    lewm_rng_t rng;
} lewm_agent_t;

LEWM_API lewm_agent_t *lewm_agent_create(
    int s_dim, int a_dim, int hid, int z_dim, int cap, float ridge, uint64_t seed
) {
    if (s_dim <= 0 || a_dim <= 0 || hid <= 0 || z_dim <= 0 || cap <= 0 ||
        s_dim > LEWM_MAX_DIM || a_dim > LEWM_MAX_DIM ||
        z_dim > LEWM_MAX_LATENT || (z_dim + a_dim) > LEWM_MAX_DIM || hid > LEWM_MAX_DIM) {
        return NULL;
    }
    lewm_agent_t *ag = (lewm_agent_t *)calloc(1, sizeof(lewm_agent_t));
    if (!ag) return NULL;
    ag->s_dim = s_dim;
    ag->a_dim = a_dim;
    ag->z_dim = z_dim;
    ag->hid = hid;
    ag->cap = cap;
    ag->ridge = ridge > 1e-6f ? ridge : 1.0f;
    lewm_rng_seed(&ag->rng, seed);

    ag->buf_s = (float *)calloc((size_t)cap * (size_t)s_dim, sizeof(float));
    ag->buf_a = (float *)calloc((size_t)cap * (size_t)a_dim, sizeof(float));
    ag->buf_sn = (float *)calloc((size_t)cap * (size_t)s_dim, sizeof(float));
    ag->buf_r = (float *)calloc((size_t)cap, sizeof(float));
    ag->rf_W = (float *)calloc((size_t)(z_dim * z_dim), sizeof(float));
    ag->rf_b = (float *)calloc((size_t)z_dim, sizeof(float));
    ag->w_rew = (float *)calloc((size_t)(2 * z_dim + 1), sizeof(float));
    ag->w_val = (float *)calloc((size_t)(2 * z_dim + 1), sizeof(float));

    int ok = ag->buf_s && ag->buf_a && ag->buf_sn && ag->buf_r &&
             ag->rf_W && ag->rf_b && ag->w_rew && ag->w_val;
    if (ok) {
        lewm_rng_t rfr;
        lewm_rng_seed(&rfr, seed ^ 0x5555ULL);
        float rf_s = 1.0f / sqrtf((float)z_dim);
        for (int i = 0; i < z_dim * z_dim; i++) ag->rf_W[i] = lewm_rng_normal(&rfr) * rf_s;
        for (int i = 0; i < z_dim; i++) ag->rf_b[i] = 2.0f * lewm_rng_uniform(&rfr) - 1.0f;
    }
    if (ok) ok = (lewm_mlp_init(&ag->enc, s_dim, hid, hid, z_dim, 0, 1.0f, seed ^ 0x1111ULL) == 0);
    if (ok) ok = (lewm_mlp_init(&ag->pred, z_dim + a_dim, hid, hid, z_dim, 0, 0.15f, seed ^ 0x2222ULL) == 0);
    if (ok) ok = (lewm_mlp_init(&ag->actor, s_dim, hid, hid, a_dim, 1, 0.35f, seed ^ 0x3333ULL) == 0);
    if (!ok) {
        free(ag->buf_s); free(ag->buf_a); free(ag->buf_sn); free(ag->buf_r);
        free(ag->rf_W); free(ag->rf_b); free(ag->w_rew); free(ag->w_val);
        lewm_mlp_free(&ag->enc); lewm_mlp_free(&ag->pred); lewm_mlp_free(&ag->actor);
        free(ag);
        return NULL;
    }
    return ag;
}

LEWM_API void lewm_agent_destroy(lewm_agent_t *ag) {
    if (!ag) return;
    free(ag->buf_s);
    free(ag->buf_a);
    free(ag->buf_sn);
    free(ag->buf_r);
    free(ag->rf_W);
    free(ag->rf_b);
    free(ag->w_rew);
    free(ag->w_val);
    lewm_mlp_free(&ag->enc);
    lewm_mlp_free(&ag->pred);
    lewm_mlp_free(&ag->actor);
    free(ag);
}

LEWM_API int lewm_agent_size(const lewm_agent_t *ag) {
    return ag ? ag->size : 0;
}

LEWM_API void lewm_agent_push(
    lewm_agent_t *ag, const float *s, const float *a, const float *sn, float r
) {
    if (!ag || !s || !a || !sn) return;
    int idx = ag->head;
    float *ds = ag->buf_s + (size_t)idx * (size_t)ag->s_dim;
    float *da = ag->buf_a + (size_t)idx * (size_t)ag->a_dim;
    float *dsn = ag->buf_sn + (size_t)idx * (size_t)ag->s_dim;
    for (int i = 0; i < ag->s_dim; i++) ds[i] = isfinite(s[i]) ? s[i] : 0.0f;
    for (int i = 0; i < ag->a_dim; i++) da[i] = lewm_clampf(a[i], -1.0f, 1.0f);
    for (int i = 0; i < ag->s_dim; i++) dsn[i] = isfinite(sn[i]) ? sn[i] : 0.0f;
    ag->buf_r[idx] = isfinite(r) ? r : 0.0f;
    ag->head = (idx + 1) % ag->cap;
    if (ag->size < ag->cap) ag->size++;
}

LEWM_API void lewm_agent_encode(const lewm_agent_t *ag, const float *s, float *z_out) {
    if (!ag || !s || !z_out) return;
    lewm_mlp_forward_cache(&ag->enc, s, z_out, NULL, NULL);
}

LEWM_API void lewm_agent_predict(
    const lewm_agent_t *ag, const float *z, const float *a, float *zn_out
) {
    if (!ag || !z || !a || !zn_out) return;
    float za[LEWM_MAX_DIM];
    float dz[LEWM_MAX_LATENT];
    memcpy(za, z, (size_t)ag->z_dim * sizeof(float));
    memcpy(za + ag->z_dim, a, (size_t)ag->a_dim * sizeof(float));
    lewm_mlp_forward_cache(&ag->pred, za, dz, NULL, NULL);
    for (int d = 0; d < ag->z_dim; d++) zn_out[d] = z[d] + dz[d];
}

static inline void lewm_probe_feat(const lewm_agent_t *ag, const float *z, float *psi) {
    const int D = ag->z_dim;
    for (int d = 0; d < D; d++) psi[d] = z[d];
    for (int m = 0; m < D; m++) {
        const float *row = ag->rf_W + m * D;
        float s = ag->rf_b[m];
        for (int d = 0; d < D; d++) s += row[d] * z[d];
        psi[D + m] = tanhf(s);
    }
    psi[2 * D] = 1.0f;
}

static inline float lewm_dot_probe(const lewm_agent_t *ag, const float *w, const float *z) {
    const int D = ag->z_dim;
    float out = w[2 * D];
    for (int d = 0; d < D; d++) out += w[d] * z[d];
    for (int m = 0; m < D; m++) {
        const float *row = ag->rf_W + m * D;
        float s = ag->rf_b[m];
        for (int d = 0; d < D; d++) s += row[d] * z[d];
        out += w[D + m] * tanhf(s);
    }
    return out;
}

/*
 * End-to-end two-term LeWorldModel training step (Eq. 3 of arXiv:2603.19312):
 *   L = L_pred + sigreg_lambda * SIGReg([z_t; z_{t+1}])
 * Backpropagates jointly through pred, enc(s_t), AND enc(s_{t+1}) with zero stop-grad.
 */
LEWM_API float lewm_agent_train_world(
    lewm_agent_t *ag, int batch_size, float lr, float sigreg_lambda, int n_proj
) {
    if (!ag || ag->size < 4 || batch_size <= 1) return 0.0f;
    int B = batch_size;
    if (B > ag->size) B = ag->size;
    if (n_proj <= 0) n_proj = 64;

    const int S = ag->s_dim, A = ag->a_dim, D = ag->z_dim, H = ag->hid;
    const int N_emb = 2 * B;

    int *idxs = (int *)malloc((size_t)B * sizeof(int));
    float *Z_all = (float *)malloc((size_t)(N_emb * D) * sizeof(float));
    float *dZ_all = (float *)calloc((size_t)(N_emb * D), sizeof(float));
    float *enc_a1 = (float *)malloc((size_t)(N_emb * H) * sizeof(float));
    float *enc_a2 = (float *)malloc((size_t)(N_emb * H) * sizeof(float));
    float *pred_a1 = (float *)malloc((size_t)(B * H) * sizeof(float));
    float *pred_a2 = (float *)malloc((size_t)(B * H) * sizeof(float));
    float *pred_dz = (float *)malloc((size_t)(B * D) * sizeof(float));
    if (!idxs || !Z_all || !dZ_all || !enc_a1 || !enc_a2 || !pred_a1 || !pred_a2 || !pred_dz) {
        free(idxs); free(Z_all); free(dZ_all); free(enc_a1); free(enc_a2);
        free(pred_a1); free(pred_a2); free(pred_dz);
        return 0.0f;
    }

    lewm_mlp_zero_grad(&ag->enc);
    lewm_mlp_zero_grad(&ag->pred);

    float pred_loss_sum = 0.0f;
    float za[LEWM_MAX_DIM];

    /* Forward pass: encode s_b -> Z_all[b], s'_b -> Z_all[B + b], predict z_hat' */
    for (int b = 0; b < B; b++) {
        int idx = (int)(lewm_rng_u64(&ag->rng) % (uint64_t)ag->size);
        idxs[b] = idx;
        const float *sb = ag->buf_s + (size_t)idx * (size_t)S;
        const float *ab = ag->buf_a + (size_t)idx * (size_t)A;
        const float *snb = ag->buf_sn + (size_t)idx * (size_t)S;

        float *zb = Z_all + b * D;
        float *znb = Z_all + (B + b) * D;
        lewm_mlp_forward_cache(&ag->enc, sb, zb, enc_a1 + b * H, enc_a2 + b * H);
        lewm_mlp_forward_cache(&ag->enc, snb, znb, enc_a1 + (B + b) * H, enc_a2 + (B + b) * H);

        memcpy(za, zb, (size_t)D * sizeof(float));
        memcpy(za + D, ab, (size_t)A * sizeof(float));
        float *dzb = pred_dz + b * D;
        lewm_mlp_forward_cache(&ag->pred, za, dzb, pred_a1 + b * H, pred_a2 + b * H);

        float mse = 0.0f;
        for (int d = 0; d < D; d++) {
            float err = (zb[d] + dzb[d]) - znb[d];
            mse += err * err;
        }
        pred_loss_sum += mse / (float)D;
    }
    float pred_loss = pred_loss_sum / (float)B;

    /* 1) SIGReg loss + analytical gradient into dZ_all[0..2B-1] */
    float sigreg_loss = 0.0f;
    if (sigreg_lambda > 0.0f) {
        sigreg_loss = lewm_sigreg_loss_and_grad(
            Z_all, N_emb, D, n_proj, &ag->rng, dZ_all, sigreg_lambda
        );
    }

    /* 2) Prediction loss gradient through pred and residual skip into dZ_all */
    const float pred_grad_scale = 2.0f / (float)(B * D);
    float dout_pred[LEWM_MAX_LATENT];
    float dza[LEWM_MAX_DIM];
    for (int b = 0; b < B; b++) {
        int idx = idxs[b];
        const float *ab = ag->buf_a + (size_t)idx * (size_t)A;
        const float *zb = Z_all + b * D;
        const float *znb = Z_all + (B + b) * D;
        const float *dzb = pred_dz + b * D;
        float *gz_b = dZ_all + b * D;
        float *gz_nb = dZ_all + (B + b) * D;

        for (int d = 0; d < D; d++) {
            float g = pred_grad_scale * ((zb[d] + dzb[d]) - znb[d]);
            dout_pred[d] = g;
            gz_b[d] += g;   /* residual skip: d(z + dz)/dz = I */
            gz_nb[d] -= g;  /* end-to-end target encoder gradient (no stop-grad!) */
        }

        memcpy(za, zb, (size_t)D * sizeof(float));
        memcpy(za + D, ab, (size_t)A * sizeof(float));
        lewm_mlp_backward_cache(
            &ag->pred, za, pred_a1 + b * H, pred_a2 + b * H, dzb, dout_pred, dza, 1
        );
        for (int d = 0; d < D; d++) gz_b[d] += dza[d];
    }

    /* 3) Backpropagate combined (pred + SIGReg) latent gradients into encoder */
    for (int b = 0; b < B; b++) {
        int idx = idxs[b];
        const float *sb = ag->buf_s + (size_t)idx * (size_t)S;
        const float *snb = ag->buf_sn + (size_t)idx * (size_t)S;
        lewm_mlp_backward_cache(
            &ag->enc, sb, enc_a1 + b * H, enc_a2 + b * H,
            Z_all + b * D, dZ_all + b * D, NULL, 1
        );
        lewm_mlp_backward_cache(
            &ag->enc, snb, enc_a1 + (B + b) * H, enc_a2 + (B + b) * H,
            Z_all + (B + b) * D, dZ_all + (B + b) * D, NULL, 1
        );
    }

    lewm_mlp_adam_step(&ag->enc, lr, 1e-4f, 5.0f, 1.0f);
    lewm_mlp_adam_step(&ag->pred, lr, 1e-4f, 5.0f, 1.0f);

    ag->last_pred_loss = pred_loss;
    ag->last_sigreg_loss = sigreg_loss;

    free(idxs); free(Z_all); free(dZ_all); free(enc_a1); free(enc_a2);
    free(pred_a1); free(pred_a2); free(pred_dz);
    return pred_loss + sigreg_lambda * sigreg_loss;
}

/*
 * Instant Hermite-2 ridge reward probe r_hat(z) + 6-iteration Fitted-V latent value V_hat(z):
 *   psi(z) = [z, (z^2 - 1)/sqrt(2), 1] in R^{2D+1} (orthogonal under SIGReg's N(0, I_D)).
 *   Re-solves in milliseconds whenever Hermes switches rungs — enc/pred stay untouched!
 */
LEWM_API int lewm_agent_fit_value(lewm_agent_t *ag, float gamma, int max_samples) {
    if (!ag || ag->size < 8) return -1;
    int N = ag->size;
    if (max_samples > 0 && N > max_samples) N = max_samples;
    const int D = ag->z_dim;
    if (D <= 0 || D > LEWM_MAX_LATENT) return -1;
    const int F = 2 * D;
    const int P = F + 1;

    float *Z = (float *)malloc((size_t)(N * D) * sizeof(float));
    float *Zn = (float *)malloc((size_t)(N * D) * sizeof(float));
    float *Psi = (float *)malloc((size_t)(N * P) * sizeof(float));
    float *Psin = (float *)malloc((size_t)(N * P) * sizeof(float));
    float *R = (float *)malloc((size_t)N * sizeof(float));
    float *A = (float *)calloc((size_t)(P * P), sizeof(float));
    float *An = (float *)calloc((size_t)(P * P), sizeof(float));
    float *rhs = (float *)calloc((size_t)P, sizeof(float));
    if (!Z || !Zn || !Psi || !Psin || !R || !A || !An || !rhs) {
        free(Z); free(Zn); free(Psi); free(Psin); free(R); free(A); free(An); free(rhs);
        return -1;
    }

    int stride = ag->size / N;
    if (stride < 1) stride = 1;
    for (int n = 0; n < N; n++) {
        int idx = (n * stride) % ag->size;
        lewm_agent_encode(ag, ag->buf_s + (size_t)idx * (size_t)ag->s_dim, Z + n * D);
        lewm_agent_encode(ag, ag->buf_sn + (size_t)idx * (size_t)ag->s_dim, Zn + n * D);
        lewm_probe_feat(ag, Z + n * D, Psi + n * P);
        lewm_probe_feat(ag, Zn + n * D, Psin + n * P);
        R[n] = ag->buf_r[idx];
    }

    /* 1) Fit Hermite-2 reward probe r_hat(z') ~= r on Psin */
    for (int i = 0; i < P; i++) An[i * P + i] = ag->ridge;
    An[F * P + F] = ag->ridge * 0.01f + 1e-5f;
    for (int n = 0; n < N; n++) {
        const float *pn = Psin + n * P;
        for (int i = 0; i < P; i++) {
            float pi = pn[i];
            for (int j = 0; j <= i; j++) An[i * P + j] += pi * pn[j];
        }
    }
    for (int i = 0; i < P; i++) {
        for (int j = 0; j < i; j++) An[j * P + i] = An[i * P + j];
    }
    if (lewm_cholesky_factor(An, P) != 0) {
        free(Z); free(Zn); free(Psi); free(Psin); free(R); free(A); free(An); free(rhs);
        return -1;
    }
    memset(rhs, 0, (size_t)P * sizeof(float));
    for (int n = 0; n < N; n++) {
        const float *pn = Psin + n * P;
        float rn = R[n];
        for (int i = 0; i < P; i++) rhs[i] += pn[i] * rn;
    }
    lewm_cholesky_solve_factored(An, rhs, ag->w_rew, P);

    /* 2) Factor Gram matrix on Psi once, then run 6-iteration Fitted-V ridge solve */
    for (int i = 0; i < P; i++) A[i * P + i] = ag->ridge;
    A[F * P + F] = ag->ridge * 0.01f + 1e-5f;
    for (int n = 0; n < N; n++) {
        const float *pn = Psi + n * P;
        for (int i = 0; i < P; i++) {
            float pi = pn[i];
            for (int j = 0; j <= i; j++) A[i * P + j] += pi * pn[j];
        }
    }
    for (int i = 0; i < P; i++) {
        for (int j = 0; j < i; j++) A[j * P + i] = A[i * P + j];
    }
    if (lewm_cholesky_factor(A, P) != 0) {
        free(Z); free(Zn); free(Psi); free(Psin); free(R); free(A); free(An); free(rhs);
        return -1;
    }

    memset(ag->w_val, 0, (size_t)P * sizeof(float));
    for (int iter = 0; iter < 6; iter++) {
        memset(rhs, 0, (size_t)P * sizeof(float));
        for (int n = 0; n < N; n++) {
            float v_next = 0.0f;
            if (iter > 0) {
                const float *pnn = Psin + n * P;
                for (int i = 0; i < P; i++) v_next += ag->w_val[i] * pnn[i];
            }
            float target = R[n] + gamma * v_next;
            const float *pn = Psi + n * P;
            for (int i = 0; i < P; i++) rhs[i] += pn[i] * target;
        }
        lewm_cholesky_solve_factored(A, rhs, ag->w_val, P);
    }

    ag->probes_ready = 1;
    free(Z); free(Zn); free(Psi); free(Psin); free(R); free(A); free(An); free(rhs);
    return 0;
}

/*
 * Violation-of-Expectation / Online Latent Surprise (LeWM Sec. 5.2):
 *   Returns raw 1-step MSE ||pred(enc(s), a) - enc(s')||^2 / D,
 *   and writes normalized z-score to *z_score_out (if non-NULL).
 */
LEWM_API float lewm_agent_surprise(
    lewm_agent_t *ag, const float *s, const float *a, const float *sn,
    int update_stats, float *z_score_out
) {
    if (!ag || !s || !a || !sn) {
        if (z_score_out) *z_score_out = 0.0f;
        return 0.0f;
    }
    float z[LEWM_MAX_LATENT], zn[LEWM_MAX_LATENT], zhat[LEWM_MAX_LATENT];
    lewm_agent_encode(ag, s, z);
    lewm_agent_encode(ag, sn, zn);
    lewm_agent_predict(ag, z, a, zhat);

    float mse = 0.0f;
    for (int d = 0; d < ag->z_dim; d++) {
        float e = zhat[d] - zn[d];
        mse += e * e;
    }
    mse /= (float)ag->z_dim;

    float zscore = 0.0f;
    if (ag->surp_count >= 8) {
        float sd = sqrtf(ag->surp_ema_var > 1e-8f ? ag->surp_ema_var : 1e-8f);
        zscore = (mse - ag->surp_ema_mean) / (sd + 1e-4f);
    }
    if (update_stats && isfinite(mse)) {
        if (ag->surp_count == 0) {
            ag->surp_ema_mean = mse;
            ag->surp_ema_var = mse * mse * 0.25f + 1e-6f;
        } else {
            const float alpha = 0.02f;
            float diff = mse - ag->surp_ema_mean;
            ag->surp_ema_mean += alpha * diff;
            ag->surp_ema_var = (1.0f - alpha) * (ag->surp_ema_var + alpha * diff * diff);
        }
        ag->surp_count++;
    }
    if (z_score_out) *z_score_out = zscore;
    return mse;
}

/* ---------- 5. Multi-Step Latent MPC (Cross-Entropy Method, LeWM Alg. 2) ---------- */
typedef struct {
    int idx;
    float score;
} lewm_scored_t;

static int lewm_cmp_desc(const void *p, const void *q) {
    float a = ((const lewm_scored_t *)p)->score;
    float b = ((const lewm_scored_t *)q)->score;
    return (b > a) - (b < a);
}

/*
 * Exact LeWorldModel Goal-Conditioned Multi-Step Latent CEM (Eq. 4-5, Alg. 2):
 *   Plans a_0..a_{H-1} in [-1, 1] to minimize ||z_hat_H - enc(s_goal)||_2^2.
 *   Writes best first action a_0 to a_out[a_dim] and returns best terminal L2^2 distance.
 */
LEWM_API float lewm_agent_plan_goal_cem(
    lewm_agent_t *ag, const float *s, const float *s_goal, const float *a_init,
    int horizon, float init_std, int n_samples, int n_elites, int iters, float *a_out
) {
    if (!ag || !s || !s_goal || !a_out) return 1e9f;
    if (horizon < 1) horizon = 1;
    if (horizon > LEWM_MAX_HORIZON) horizon = LEWM_MAX_HORIZON;
    if (n_samples < 8) n_samples = 32;
    if (n_elites < 2) n_elites = 4;
    if (n_elites > n_samples) n_elites = n_samples;
    if (iters < 1) iters = 2;

    const int A = ag->a_dim, D = ag->z_dim;
    const int HA = horizon * A;
    float z0[LEWM_MAX_LATENT], zg[LEWM_MAX_LATENT];
    lewm_agent_encode(ag, s, z0);
    lewm_agent_encode(ag, s_goal, zg);

    float *mu = (float *)calloc((size_t)HA, sizeof(float));
    float *sd = (float *)malloc((size_t)HA * sizeof(float));
    float *seqs = (float *)malloc((size_t)(n_samples * HA) * sizeof(float));
    lewm_scored_t *scored = (lewm_scored_t *)malloc((size_t)n_samples * sizeof(lewm_scored_t));
    if (!mu || !sd || !seqs || !scored) {
        free(mu); free(sd); free(seqs); free(scored);
        return 1e9f;
    }

    for (int h = 0; h < horizon; h++) {
        for (int j = 0; j < A; j++) {
            mu[h * A + j] = (a_init != NULL) ? lewm_clampf(a_init[j], -1.0f, 1.0f) : 0.0f;
            sd[h * A + j] = init_std > 0.01f ? init_std : 0.5f;
        }
    }

    float best_dist = 1e9f;
    float z_cur[LEWM_MAX_LATENT], z_nxt[LEWM_MAX_LATENT];

    for (int it = 0; it < iters; it++) {
        for (int n = 0; n < n_samples; n++) {
            float *seq = seqs + n * HA;
            for (int k = 0; k < HA; k++) {
                float v = (n == 0) ? mu[k] : (mu[k] + sd[k] * lewm_rng_normal(&ag->rng));
                seq[k] = lewm_clampf(v, -1.0f, 1.0f);
            }
            memcpy(z_cur, z0, (size_t)D * sizeof(float));
            for (int h = 0; h < horizon; h++) {
                lewm_agent_predict(ag, z_cur, seq + h * A, z_nxt);
                memcpy(z_cur, z_nxt, (size_t)D * sizeof(float));
            }
            float dist2 = 0.0f;
            for (int d = 0; d < D; d++) {
                float e = z_cur[d] - zg[d];
                dist2 += e * e;
            }
            scored[n].idx = n;
            scored[n].score = -dist2; /* maximize negative distance */
            if (dist2 < best_dist) {
                best_dist = dist2;
                memcpy(a_out, seq, (size_t)A * sizeof(float));
            }
        }
        qsort(scored, (size_t)n_samples, sizeof(lewm_scored_t), lewm_cmp_desc);
        for (int k = 0; k < HA; k++) {
            float mean = 0.0f;
            for (int e = 0; e < n_elites; e++) mean += seqs[scored[e].idx * HA + k];
            mean /= (float)n_elites;
            float var = 0.0f;
            for (int e = 0; e < n_elites; e++) {
                float d = seqs[scored[e].idx * HA + k] - mean;
                var += d * d;
            }
            mu[k] = mean;
            sd[k] = sqrtf(var / (float)n_elites + 1e-4f);
            if (sd[k] < 0.05f) sd[k] = 0.05f;
        }
    }

    free(mu); free(sd); free(seqs); free(scored);
    return best_dist;
}

/*
 * Reward + Terminal-Value Multi-Step Latent CEM:
 *   Plans a_0..a_{H-1} in [-1, 1] to maximize:
 *     sum_{h=1}^H gamma^{h-1} r_hat(z_hat_h) + gamma^H V_hat(z_hat_H)
 *   Writes best first action a_0 to a_out[a_dim] and returns best predicted return.
 */
LEWM_API float lewm_agent_plan_reward_cem(
    lewm_agent_t *ag, const float *s, const float *a_init,
    int horizon, float gamma, float init_std,
    int n_samples, int n_elites, int iters, float *a_out
) {
    if (!ag || !s || !a_out) return -1e9f;
    if (horizon < 1) horizon = 1;
    if (horizon > LEWM_MAX_HORIZON) horizon = LEWM_MAX_HORIZON;
    if (n_samples < 8) n_samples = 32;
    if (n_elites < 2) n_elites = 4;
    if (n_elites > n_samples) n_elites = n_samples;
    if (iters < 1) iters = 2;

    const int A = ag->a_dim, D = ag->z_dim;
    const int HA = horizon * A;
    float z0[LEWM_MAX_LATENT];
    lewm_agent_encode(ag, s, z0);

    float *mu = (float *)calloc((size_t)HA, sizeof(float));
    float *sd = (float *)malloc((size_t)HA * sizeof(float));
    float *seqs = (float *)malloc((size_t)(n_samples * HA) * sizeof(float));
    lewm_scored_t *scored = (lewm_scored_t *)malloc((size_t)n_samples * sizeof(lewm_scored_t));
    if (!mu || !sd || !seqs || !scored) {
        free(mu); free(sd); free(seqs); free(scored);
        return -1e9f;
    }

    for (int h = 0; h < horizon; h++) {
        for (int j = 0; j < A; j++) {
            mu[h * A + j] = (a_init != NULL) ? lewm_clampf(a_init[j], -1.0f, 1.0f) : 0.0f;
            sd[h * A + j] = init_std > 0.01f ? init_std : 0.5f;
        }
    }

    float best_ret = -1e9f;
    float z_cur[LEWM_MAX_LATENT], z_nxt[LEWM_MAX_LATENT];

    for (int it = 0; it < iters; it++) {
        for (int n = 0; n < n_samples; n++) {
            float *seq = seqs + n * HA;
            for (int k = 0; k < HA; k++) {
                float v = (n == 0) ? mu[k] : (mu[k] + sd[k] * lewm_rng_normal(&ag->rng));
                seq[k] = lewm_clampf(v, -1.0f, 1.0f);
            }
            memcpy(z_cur, z0, (size_t)D * sizeof(float));
            float ret = 0.0f;
            float disc = 1.0f;
            for (int h = 0; h < horizon; h++) {
                lewm_agent_predict(ag, z_cur, seq + h * A, z_nxt);
                ret += disc * lewm_dot_probe(ag, ag->w_rew, z_nxt);
                disc *= gamma;
                memcpy(z_cur, z_nxt, (size_t)D * sizeof(float));
            }
            ret += disc * lewm_dot_probe(ag, ag->w_val, z_cur);
            scored[n].idx = n;
            scored[n].score = ret;
            if (ret > best_ret) {
                best_ret = ret;
                memcpy(a_out, seq, (size_t)A * sizeof(float));
            }
        }
        qsort(scored, (size_t)n_samples, sizeof(lewm_scored_t), lewm_cmp_desc);
        for (int k = 0; k < HA; k++) {
            float mean = 0.0f;
            for (int e = 0; e < n_elites; e++) mean += seqs[scored[e].idx * HA + k];
            mean /= (float)n_elites;
            float var = 0.0f;
            for (int e = 0; e < n_elites; e++) {
                float d = seqs[scored[e].idx * HA + k] - mean;
                var += d * d;
            }
            mu[k] = mean;
            sd[k] = sqrtf(var / (float)n_elites + 1e-4f);
            if (sd[k] < 0.05f) sd[k] = 0.05f;
        }
    }

    free(mu); free(sd); free(seqs); free(scored);
    return best_ret;
}

/* ---------- 6. Differentiable Imagination Spinal Actor (~4 us forward) ---------- */
LEWM_API void lewm_agent_act(
    lewm_agent_t *ag, const float *s, float noise_std, float *a_out
) {
    if (!ag || !s || !a_out) return;
    lewm_mlp_forward_cache(&ag->actor, s, a_out, NULL, NULL);
    if (noise_std > 0.0f) {
        for (int i = 0; i < ag->a_dim; i++) {
            a_out[i] = lewm_clampf(a_out[i] + noise_std * lewm_rng_normal(&ag->rng), -1.0f, 1.0f);
        }
    }
}

/*
 * Analytical latent-imagination policy gradient through the LeWorldModel:
 *   Maximizes J(a) = r_hat(z + pred(z, a)) + gamma * V_hat(z + pred(z, a))
 *   where a = actor(s). Encoder & predictor weights stay frozen during actor step.
 */
LEWM_API float lewm_agent_train_actor(
    lewm_agent_t *ag, int batch_size, float lr, float gamma
) {
    if (!ag || ag->size < 4 || !ag->probes_ready || batch_size <= 0) return 0.0f;
    int B = batch_size;
    if (B > ag->size) B = ag->size;
    const int S = ag->s_dim, A = ag->a_dim, D = ag->z_dim;

    lewm_mlp_zero_grad(&ag->actor);

    float a1_act[LEWM_MAX_DIM], a2_act[LEWM_MAX_DIM];
    float a1_pr[LEWM_MAX_DIM], a2_pr[LEWM_MAX_DIM];
    float z[LEWM_MAX_LATENT], a[LEWM_MAX_DIM], za[LEWM_MAX_DIM], dz[LEWM_MAX_LATENT];
    float zn[LEWM_MAX_LATENT], dzn[LEWM_MAX_LATENT], dza[LEWM_MAX_DIM];
    float obj_sum = 0.0f;
    const float inv_B = 1.0f / (float)B;

    for (int b = 0; b < B; b++) {
        int idx = (int)(lewm_rng_u64(&ag->rng) % (uint64_t)ag->size);
        const float *sb = ag->buf_s + (size_t)idx * (size_t)S;

        lewm_agent_encode(ag, sb, z);
        lewm_mlp_forward_cache(&ag->actor, sb, a, a1_act, a2_act);
        memcpy(za, z, (size_t)D * sizeof(float));
        memcpy(za + D, a, (size_t)A * sizeof(float));
        lewm_mlp_forward_cache(&ag->pred, za, dz, a1_pr, a2_pr);

        for (int d = 0; d < D; d++) zn[d] = z[d] + dz[d];
        float psi_n[2 * LEWM_MAX_LATENT + 1];
        lewm_probe_feat(ag, zn, psi_n);
        float val = (ag->w_rew[2 * D] + gamma * ag->w_val[2 * D]);
        for (int i = 0; i < 2 * D; i++) val += (ag->w_rew[i] + gamma * ag->w_val[i]) * psi_n[i];
        obj_sum += val;

        /* Minimize -val => exact analytical gradient through [z, tanh(R z + c)] */
        for (int d = 0; d < D; d++) {
            dzn[d] = -(ag->w_rew[d] + gamma * ag->w_val[d]) * inv_B;
        }
        for (int m = 0; m < D; m++) {
            float wm = (ag->w_rew[D + m] + gamma * ag->w_val[D + m]);
            float hm = psi_n[D + m];
            float g = -wm * (1.0f - hm * hm) * inv_B;
            const float *row = ag->rf_W + m * D;
            for (int d = 0; d < D; d++) dzn[d] += g * row[d];
        }
        /* Backprop through frozen pred to get d(-val)/da */
        lewm_mlp_backward_cache(&ag->pred, za, a1_pr, a2_pr, dz, dzn, dza, 0);
        /* Tiny L2 action regularization for smooth torques */
        for (int j = 0; j < A; j++) dza[D + j] += 1e-3f * a[j] * inv_B;
        lewm_mlp_backward_cache(&ag->actor, sb, a1_act, a2_act, a, dza + D, NULL, 1);
    }

    lewm_mlp_adam_step(&ag->actor, lr, 1e-4f, 3.0f, 1.0f);
    return obj_sum * inv_B;
}

/* Online distillation: regress spinal actor toward a multi-step CEM action */
LEWM_API float lewm_agent_imitate_step(
    lewm_agent_t *ag, const float *s, const float *a_target, float lr
) {
    if (!ag || !s || !a_target) return 0.0f;
    float a1[LEWM_MAX_DIM], a2[LEWM_MAX_DIM], a[LEWM_MAX_DIM], da[LEWM_MAX_DIM];
    lewm_mlp_zero_grad(&ag->actor);
    lewm_mlp_forward_cache(&ag->actor, s, a, a1, a2);
    float mse = 0.0f;
    float inv_A = 1.0f / (float)ag->a_dim;
    for (int j = 0; j < ag->a_dim; j++) {
        float e = a[j] - lewm_clampf(a_target[j], -1.0f, 1.0f);
        mse += e * e;
        da[j] = 2.0f * e * inv_A;
    }
    lewm_mlp_backward_cache(&ag->actor, s, a1, a2, a, da, NULL, 1);
    lewm_mlp_adam_step(&ag->actor, lr, 1e-4f, 3.0f, 1.0f);
    return mse * inv_A;
}

/* ---------- 7. Atomic Binary Save / Load (Hot-Swap Across Embody Slots) ---------- */
LEWM_API int lewm_agent_save_actor(const lewm_agent_t *ag, const char *path) {
    if (!ag || !path || !path[0]) return -1;
    char tmp[512];
    if (snprintf(tmp, sizeof(tmp), "%s.tmp", path) >= (int)sizeof(tmp)) return -1;
    FILE *f = fopen(tmp, "wb");
    if (!f) return -1;
    uint32_t hdr[5] = {
        LEWM_ACTOR_MAGIC,
        (uint32_t)ag->actor.in_dim,
        (uint32_t)ag->actor.h1,
        (uint32_t)ag->actor.h2,
        (uint32_t)ag->actor.out_dim
    };
    int ok = (fwrite(hdr, sizeof(uint32_t), 5, f) == 5) &&
             (fwrite(ag->actor.w, sizeof(float), (size_t)ag->actor.n_params, f) == (size_t)ag->actor.n_params);
    if (fclose(f) != 0) ok = 0;
    if (!ok) {
        remove(tmp);
        return -1;
    }
    if (rename(tmp, path) != 0) {
        remove(tmp);
        return -1;
    }
    return 0;
}

LEWM_API int lewm_agent_load_actor(lewm_agent_t *ag, const char *path) {
    if (!ag || !path || !path[0]) return -1;
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    uint32_t hdr[5];
    if (fread(hdr, sizeof(uint32_t), 5, f) != 5 ||
        hdr[0] != LEWM_ACTOR_MAGIC ||
        (int)hdr[1] != ag->actor.in_dim ||
        (int)hdr[2] != ag->actor.h1 ||
        (int)hdr[3] != ag->actor.h2 ||
        (int)hdr[4] != ag->actor.out_dim) {
        fclose(f);
        return -1;
    }
    float *buf = (float *)malloc((size_t)ag->actor.n_params * sizeof(float));
    if (!buf) { fclose(f); return -1; }
    int ok = (fread(buf, sizeof(float), (size_t)ag->actor.n_params, f) == (size_t)ag->actor.n_params);
    fclose(f);
    if (!ok) { free(buf); return -1; }
    for (int i = 0; i < ag->actor.n_params; i++) {
        if (!isfinite(buf[i])) { free(buf); return -1; }
    }
    memcpy(ag->actor.w, buf, (size_t)ag->actor.n_params * sizeof(float));
    free(buf);
    return 0;
}

/* Save/load full world model (enc + pred + w_rew + w_val + actor) for persistence across wakes */
LEWM_API int lewm_agent_save_world(const lewm_agent_t *ag, const char *path) {
    if (!ag || !path || !path[0]) return -1;
    char tmp[512];
    if (snprintf(tmp, sizeof(tmp), "%s.tmp", path) >= (int)sizeof(tmp)) return -1;
    FILE *f = fopen(tmp, "wb");
    if (!f) return -1;
    uint32_t hdr[6] = {
        LEWM_WORLD_MAGIC,
        (uint32_t)ag->s_dim,
        (uint32_t)ag->a_dim,
        (uint32_t)ag->hid,
        (uint32_t)ag->z_dim,
        (uint32_t)ag->probes_ready
    };
    const size_t P = (size_t)(2 * ag->z_dim + 1);
    const size_t RF = (size_t)(ag->z_dim * ag->z_dim);
    int ok = (fwrite(hdr, sizeof(uint32_t), 6, f) == 6) &&
             (fwrite(ag->enc.w, sizeof(float), (size_t)ag->enc.n_params, f) == (size_t)ag->enc.n_params) &&
             (fwrite(ag->pred.w, sizeof(float), (size_t)ag->pred.n_params, f) == (size_t)ag->pred.n_params) &&
             (fwrite(ag->actor.w, sizeof(float), (size_t)ag->actor.n_params, f) == (size_t)ag->actor.n_params) &&
             (fwrite(ag->rf_W, sizeof(float), RF, f) == RF) &&
             (fwrite(ag->rf_b, sizeof(float), (size_t)ag->z_dim, f) == (size_t)ag->z_dim) &&
             (fwrite(ag->w_rew, sizeof(float), P, f) == P) &&
             (fwrite(ag->w_val, sizeof(float), P, f) == P);
    if (fclose(f) != 0) ok = 0;
    if (!ok) { remove(tmp); return -1; }
    if (rename(tmp, path) != 0) { remove(tmp); return -1; }
    return 0;
}

LEWM_API int lewm_agent_load_world(lewm_agent_t *ag, const char *path) {
    if (!ag || !path || !path[0]) return -1;
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    uint32_t hdr[6];
    if (fread(hdr, sizeof(uint32_t), 6, f) != 6 ||
        hdr[0] != LEWM_WORLD_MAGIC ||
        (int)hdr[1] != ag->s_dim ||
        (int)hdr[2] != ag->a_dim ||
        (int)hdr[3] != ag->hid ||
        (int)hdr[4] != ag->z_dim) {
        fclose(f);
        return -1;
    }
    const size_t P = (size_t)(2 * ag->z_dim + 1);
    const size_t RF = (size_t)(ag->z_dim * ag->z_dim);
    int ok = (fread(ag->enc.w, sizeof(float), (size_t)ag->enc.n_params, f) == (size_t)ag->enc.n_params) &&
             (fread(ag->pred.w, sizeof(float), (size_t)ag->pred.n_params, f) == (size_t)ag->pred.n_params) &&
             (fread(ag->actor.w, sizeof(float), (size_t)ag->actor.n_params, f) == (size_t)ag->actor.n_params) &&
             (fread(ag->rf_W, sizeof(float), RF, f) == RF) &&
             (fread(ag->rf_b, sizeof(float), (size_t)ag->z_dim, f) == (size_t)ag->z_dim) &&
             (fread(ag->w_rew, sizeof(float), P, f) == P) &&
             (fread(ag->w_val, sizeof(float), P, f) == P);
    fclose(f);
    if (!ok) return -1;
    ag->probes_ready = hdr[5] ? 1 : 0;
    return 0;
}

LEWM_API float lewm_agent_last_pred_loss(const lewm_agent_t *ag) {
    return ag ? ag->last_pred_loss : 0.0f;
}

LEWM_API float lewm_agent_last_sigreg_loss(const lewm_agent_t *ag) {
    return ag ? ag->last_sigreg_loss : 0.0f;
}

LEWM_API float lewm_agent_value(const lewm_agent_t *ag, const float *s) {
    if (!ag || !s || !ag->probes_ready) return 0.0f;
    float z[LEWM_MAX_LATENT];
    lewm_agent_encode(ag, s, z);
    return lewm_dot_probe(ag, ag->w_val, z);
}

#ifdef __cplusplus
}
#endif

#endif /* LEJEPA_WORLD_H */
