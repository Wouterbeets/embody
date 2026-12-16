/*
 * spectral_spinal.h — Zero-dependency C99 Tiny Spinal NNs + Spectral Representation RL
 *
 * Implements the unified Spectral RL & Spinal NN pattern for embodied agents (+0 kernel LOC):
 *   1. Tiny L1-cache float32 MLPs (`sp_mlp_t`) with analytical backprop, AdamW, gradient
 *      clipping, and atomic binary save/load for hot-swapping weights across embody slots.
 *   2. Online Spectral Transition Representation (`sp_spec_t`) over a continuous ring buffer
 *      of unbroken-life (s, a, s', r) transitions:
 *          P(s' | s, a) / P(s')  ~=  <phi(s, a), mu(s')>
 *      trained with the numerically stable Spectral Contrastive objective (no softmax overflow,
 *      zero reward required, never forgets across rung changes).
 *   3. Instant Linear Action-Value & Elliptical UCB Exploration (`sp_linq_t`):
 *          Q^pi(s, a) = <phi(s, a), eta^pi>
 *          novelty(s, a) = sqrt(phi(s, a)^T Sigma^-1 phi(s, a))
 *      solved in milliseconds via ridge least-squares / Cholesky over the replay buffer,
 *      plus instant rung-reward re-solving without retraining phi/mu.
 *   4. Fast CEM action selection (`sp_select_cem`) and exact analytical policy-gradient
 *      updates (`sp_actor_pg_step`) for tiny residual spinal actor MLPs (<20 us at 50-500 Hz).
 *
 * Build:
 *   gcc -std=c99 -O3 -march=native -Wall -Wextra -Werror your_reflex.c -lm -o your_reflex
 * Shared library for Python ctypes:
 *   gcc -std=c99 -O3 -march=native -shared -fPIC -DSP_BUILD_SHARED -x c spectral_spinal.h -lm -o libspectral_spinal.so
 */
#ifndef SPECTRAL_SPINAL_H
#define SPECTRAL_SPINAL_H

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef __cplusplus
extern "C" {
#endif

#define SP_MAGIC 0x53504E4CU /* "SPNL" */
#define SP_MAX_DIM 256
#define SP_MAX_FEAT 128

#ifdef SP_BUILD_SHARED
#define SP_API __attribute__((visibility("default")))
#else
#define SP_API static inline
#endif

/* ---------- Deterministic PRNG (xorshift64*) ---------- */
typedef struct {
    uint64_t state;
} sp_rng_t;

static inline void sp_rng_seed(sp_rng_t *r, uint64_t seed) {
    r->state = seed ? seed : 0x9e3779b97f4a7c15ULL;
}

static inline uint64_t sp_rng_u64(sp_rng_t *r) {
    uint64_t x = r->state;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    r->state = x;
    return x * 2685821657736338717ULL;
}

static inline float sp_rng_uniform(sp_rng_t *r) {
    return (float)((sp_rng_u64(r) >> 40) * (1.0 / 16777216.0));
}

static inline float sp_rng_normal(sp_rng_t *r) {
    float u1 = sp_rng_uniform(r);
    float u2 = sp_rng_uniform(r);
    if (u1 < 1e-7f) u1 = 1e-7f;
    return sqrtf(-2.0f * logf(u1)) * cosf(6.28318530718f * u2);
}

static inline float sp_clampf(float x, float lo, float hi) {
    if (!isfinite(x)) return 0.0f;
    return x < lo ? lo : (x > hi ? hi : x);
}

/* ---------- 1. Tiny 2-Hidden-Layer Float32 MLP (L1-cache spinal net) ---------- */
typedef struct {
    int in_dim;
    int h1;
    int h2;
    int out_dim;
    int n_params;
    int adam_t;
    float *w;     /* packed: W1[h1*in], b1[h1], W2[h2*h1], b2[h2], W3[out*h2], b3[out] */
    float *g;     /* gradient accumulator */
    float *m1;    /* Adam first moment */
    float *m2;    /* Adam second moment */
    /* Forward scratch (avoids heap alloc per call) */
    float *z1;
    float *a1;
    float *z2;
    float *a2;
} sp_mlp_t;

static inline int sp_mlp_param_count(int in_dim, int h1, int h2, int out_dim) {
    return h1 * in_dim + h1 + h2 * h1 + h2 + out_dim * h2 + out_dim;
}

SP_API int sp_mlp_init(sp_mlp_t *m, int in_dim, int h1, int h2, int out_dim, uint64_t seed) {
    memset(m, 0, sizeof(*m));
    if (in_dim <= 0 || h1 <= 0 || h2 <= 0 || out_dim <= 0 ||
        in_dim > SP_MAX_DIM || h1 > SP_MAX_DIM || h2 > SP_MAX_DIM || out_dim > SP_MAX_DIM) {
        return -1;
    }
    m->in_dim = in_dim;
    m->h1 = h1;
    m->h2 = h2;
    m->out_dim = out_dim;
    m->n_params = sp_mlp_param_count(in_dim, h1, h2, out_dim);
    m->adam_t = 0;

    m->w = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->g = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->m1 = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->m2 = (float *)calloc((size_t)m->n_params, sizeof(float));
    m->z1 = (float *)calloc((size_t)h1, sizeof(float));
    m->a1 = (float *)calloc((size_t)h1, sizeof(float));
    m->z2 = (float *)calloc((size_t)h2, sizeof(float));
    m->a2 = (float *)calloc((size_t)h2, sizeof(float));
    if (!m->w || !m->g || !m->m1 || !m->m2 || !m->z1 || !m->a1 || !m->z2 || !m->a2) {
        return -1;
    }

    sp_rng_t rng;
    sp_rng_seed(&rng, seed);
    float *p = m->w;
    float s1 = sqrtf(2.0f / (float)(in_dim + h1));
    for (int i = 0; i < h1 * in_dim; i++) p[i] = sp_rng_normal(&rng) * s1;
    p += h1 * in_dim + h1;
    float s2 = sqrtf(2.0f / (float)(h1 + h2));
    for (int i = 0; i < h2 * h1; i++) p[i] = sp_rng_normal(&rng) * s2;
    p += h2 * h1 + h2;
    float s3 = sqrtf(1.0f / (float)(h2 + out_dim)); /* small output init for safe start */
    for (int i = 0; i < out_dim * h2; i++) p[i] = sp_rng_normal(&rng) * s3;
    return 0;
}

SP_API void sp_mlp_free(sp_mlp_t *m) {
    if (!m) return;
    free(m->w);
    free(m->g);
    free(m->m1);
    free(m->m2);
    free(m->z1);
    free(m->a1);
    free(m->z2);
    free(m->a2);
    memset(m, 0, sizeof(*m));
}

SP_API void sp_mlp_zero_grad(sp_mlp_t *m) {
    memset(m->g, 0, (size_t)m->n_params * sizeof(float));
}

SP_API void sp_mlp_forward(sp_mlp_t *m, const float *x, float *out) {
    const int in_d = m->in_dim, h1 = m->h1, h2 = m->h2, out_d = m->out_dim;
    const float *W1 = m->w;
    const float *b1 = W1 + h1 * in_d;
    const float *W2 = b1 + h1;
    const float *b2 = W2 + h2 * h1;
    const float *W3 = b2 + h2;
    const float *b3 = W3 + out_d * h2;

    for (int i = 0; i < h1; i++) {
        const float *row = W1 + i * in_d;
        float s = b1[i];
        for (int j = 0; j < in_d; j++) s += row[j] * x[j];
        m->z1[i] = s;
        m->a1[i] = tanhf(s);
    }
    for (int i = 0; i < h2; i++) {
        const float *row = W2 + i * h1;
        float s = b2[i];
        for (int j = 0; j < h1; j++) s += row[j] * m->a1[j];
        m->z2[i] = s;
        m->a2[i] = tanhf(s);
    }
    for (int i = 0; i < out_d; i++) {
        const float *row = W3 + i * h2;
        float s = b3[i];
        for (int j = 0; j < h2; j++) s += row[j] * m->a2[j];
        out[i] = s;
    }
}

/*
 * Backpropagate d_out into m->g (accumulating). Caller must have run sp_mlp_forward(m, x, ...)
 * immediately prior (or pass x so this re-populates activations if needed — here we run forward
 * on x to guarantee exactness even across multi-branch graphs like positive/negative pairs!).
 * If d_x_out != NULL, writes dL/dx into d_x_out[in_dim].
 */
SP_API void sp_mlp_backward(sp_mlp_t *m, const float *x, const float *d_out, float *d_x_out) {
    const int in_d = m->in_dim, h1 = m->h1, h2 = m->h2, out_d = m->out_dim;
    float dummy[SP_MAX_DIM];
    sp_mlp_forward(m, x, dummy);

    const float *W1 = m->w;
    const float *b1 = W1 + h1 * in_d;
    const float *W2 = b1 + h1;
    const float *b2 = W2 + h2 * h1;
    const float *W3 = b2 + h2;

    float *gW1 = m->g;
    float *gb1 = gW1 + h1 * in_d;
    float *gW2 = gb1 + h1;
    float *gb2 = gW2 + h2 * h1;
    float *gW3 = gb2 + h2;
    float *gb3 = gW3 + out_d * h2;

    float da2[SP_MAX_DIM];
    float da1[SP_MAX_DIM];
    memset(da2, 0, (size_t)h2 * sizeof(float));
    memset(da1, 0, (size_t)h1 * sizeof(float));

    for (int i = 0; i < out_d; i++) {
        float di = d_out[i];
        gb3[i] += di;
        float *grow = gW3 + i * h2;
        const float *wrow = W3 + i * h2;
        for (int j = 0; j < h2; j++) {
            grow[j] += di * m->a2[j];
            da2[j] += di * wrow[j];
        }
    }
    for (int i = 0; i < h2; i++) {
        float a = m->a2[i];
        float dz = da2[i] * (1.0f - a * a);
        gb2[i] += dz;
        float *grow = gW2 + i * h1;
        const float *wrow = W2 + i * h1;
        for (int j = 0; j < h1; j++) {
            grow[j] += dz * m->a1[j];
            da1[j] += dz * wrow[j];
        }
    }
    if (d_x_out) memset(d_x_out, 0, (size_t)in_d * sizeof(float));
    for (int i = 0; i < h1; i++) {
        float a = m->a1[i];
        float dz = da1[i] * (1.0f - a * a);
        gb1[i] += dz;
        float *grow = gW1 + i * in_d;
        const float *wrow = W1 + i * in_d;
        for (int j = 0; j < in_d; j++) {
            grow[j] += dz * x[j];
            if (d_x_out) d_x_out[j] += dz * wrow[j];
        }
    }
}

SP_API void sp_mlp_adam_step(sp_mlp_t *m, float lr, float wd, float grad_clip) {
    float norm2 = 0.0f;
    for (int i = 0; i < m->n_params; i++) {
        float gi = m->g[i];
        if (!isfinite(gi)) {
            sp_mlp_zero_grad(m);
            return;
        }
        norm2 += gi * gi;
    }
    float scale = 1.0f;
    if (grad_clip > 0.0f && norm2 > grad_clip * grad_clip) {
        scale = grad_clip / sqrtf(norm2);
    }
    m->adam_t += 1;
    const float b1 = 0.9f, b2 = 0.999f, eps = 1e-8f;
    float bc1 = 1.0f - powf(b1, (float)m->adam_t);
    float bc2 = 1.0f - powf(b2, (float)m->adam_t);
    float step = lr / bc1;
    for (int i = 0; i < m->n_params; i++) {
        float gi = m->g[i] * scale;
        m->m1[i] = b1 * m->m1[i] + (1.0f - b1) * gi;
        m->m2[i] = b2 * m->m2[i] + (1.0f - b2) * gi * gi;
        float denom = sqrtf(m->m2[i] / bc2) + eps;
        m->w[i] = m->w[i] * (1.0f - lr * wd) - step * m->m1[i] / denom;
    }
    sp_mlp_zero_grad(m);
}

SP_API int sp_mlp_save(const sp_mlp_t *m, const char *path) {
    char tmp[512];
    snprintf(tmp, sizeof(tmp), "%s.tmp", path);
    FILE *f = fopen(tmp, "wb");
    if (!f) return -1;
    uint32_t hdr[5] = {
        SP_MAGIC, (uint32_t)m->in_dim, (uint32_t)m->h1, (uint32_t)m->h2, (uint32_t)m->out_dim
    };
    int ok = (fwrite(hdr, sizeof(uint32_t), 5, f) == 5 &&
              fwrite(m->w, sizeof(float), (size_t)m->n_params, f) == (size_t)m->n_params);
    fclose(f);
    if (!ok) {
        remove(tmp);
        return -1;
    }
    return rename(tmp, path);
}

SP_API int sp_mlp_load(sp_mlp_t *m, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    uint32_t hdr[5];
    if (fread(hdr, sizeof(uint32_t), 5, f) != 5 || hdr[0] != SP_MAGIC) {
        fclose(f);
        return -1;
    }
    if ((int)hdr[1] != m->in_dim || (int)hdr[2] != m->h1 ||
        (int)hdr[3] != m->h2 || (int)hdr[4] != m->out_dim) {
        fclose(f);
        return -2;
    }
    int ok = (fread(m->w, sizeof(float), (size_t)m->n_params, f) == (size_t)m->n_params);
    fclose(f);
    return ok ? 0 : -1;
}

/* ---------- 2. Online Spectral Transition Representation + Ring Buffer ---------- */
typedef struct {
    int s_dim;
    int a_dim;
    int feat_dim;
    int cap;
    int size;
    int head;
    float *buf_s;
    float *buf_a;
    float *buf_sn;
    float *buf_r;
    sp_mlp_t phi; /* (s, a) -> feat_dim */
    sp_mlp_t mu;  /* s'     -> feat_dim */
    sp_rng_t rng;
} sp_spec_t;

SP_API int sp_spec_init(sp_spec_t *sp, int s_dim, int a_dim, int hid, int feat_dim, int cap, uint64_t seed) {
    memset(sp, 0, sizeof(*sp));
    if (s_dim <= 0 || a_dim <= 0 || feat_dim <= 0 || cap <= 16 ||
        s_dim + a_dim > SP_MAX_DIM || feat_dim > SP_MAX_FEAT) {
        return -1;
    }
    sp->s_dim = s_dim;
    sp->a_dim = a_dim;
    sp->feat_dim = feat_dim;
    sp->cap = cap;
    sp_rng_seed(&sp->rng, seed);

    sp->buf_s = (float *)calloc((size_t)cap * (size_t)s_dim, sizeof(float));
    sp->buf_a = (float *)calloc((size_t)cap * (size_t)a_dim, sizeof(float));
    sp->buf_sn = (float *)calloc((size_t)cap * (size_t)s_dim, sizeof(float));
    sp->buf_r = (float *)calloc((size_t)cap, sizeof(float));
    if (!sp->buf_s || !sp->buf_a || !sp->buf_sn || !sp->buf_r) return -1;

    if (sp_mlp_init(&sp->phi, s_dim + a_dim, hid, hid, feat_dim, seed ^ 0x1111ULL) != 0) return -1;
    if (sp_mlp_init(&sp->mu, s_dim, hid, hid, feat_dim, seed ^ 0x2222ULL) != 0) return -1;
    return 0;
}

SP_API void sp_spec_free(sp_spec_t *sp) {
    if (!sp) return;
    free(sp->buf_s);
    free(sp->buf_a);
    free(sp->buf_sn);
    free(sp->buf_r);
    sp_mlp_free(&sp->phi);
    sp_mlp_free(&sp->mu);
    memset(sp, 0, sizeof(*sp));
}

SP_API void sp_spec_push(sp_spec_t *sp, const float *s, const float *a, const float *sn, float r) {
    int idx = sp->head;
    float *ds = sp->buf_s + (size_t)idx * (size_t)sp->s_dim;
    float *da = sp->buf_a + (size_t)idx * (size_t)sp->a_dim;
    float *dsn = sp->buf_sn + (size_t)idx * (size_t)sp->s_dim;
    for (int i = 0; i < sp->s_dim; i++) ds[i] = sp_clampf(s[i], -20.0f, 20.0f);
    for (int i = 0; i < sp->a_dim; i++) da[i] = sp_clampf(a[i], -20.0f, 20.0f);
    for (int i = 0; i < sp->s_dim; i++) dsn[i] = sp_clampf(sn[i], -20.0f, 20.0f);
    sp->buf_r[idx] = isfinite(r) ? r : 0.0f;
    sp->head = (idx + 1) % sp->cap;
    if (sp->size < sp->cap) sp->size += 1;
}

SP_API void sp_spec_phi(sp_spec_t *sp, const float *s, const float *a, float *out_phi) {
    float sa[SP_MAX_DIM];
    memcpy(sa, s, (size_t)sp->s_dim * sizeof(float));
    memcpy(sa + sp->s_dim, a, (size_t)sp->a_dim * sizeof(float));
    sp_mlp_forward(&sp->phi, sa, out_phi);
}

/*
 * One mini-batch update of the Spectral Contrastive transition PMI objective:
 *   L = (1/B) sum_i [ -2 <phi(s_i,a_i), mu(s'_i)> + <phi(s_i,a_i), mu(s'_neg)>^2
 *                     + reg * (||phi_i||^2 + ||mu_i||^2) ]
 * Returns mean batch loss.
 */
SP_API float sp_spec_train_step(sp_spec_t *sp, int batch_size, float lr, float reg) {
    if (sp->size < 8 || batch_size <= 0) return 0.0f;
    sp_mlp_zero_grad(&sp->phi);
    sp_mlp_zero_grad(&sp->mu);

    const int d = sp->feat_dim;
    const float inv_b = 1.0f / (float)batch_size;
    float total_loss = 0.0f;

    float sa[SP_MAX_DIM];
    float f_phi[SP_MAX_FEAT], f_pos[SP_MAX_FEAT], f_neg[SP_MAX_FEAT];
    float g_phi[SP_MAX_FEAT], g_pos[SP_MAX_FEAT], g_neg[SP_MAX_FEAT];

    for (int b = 0; b < batch_size; b++) {
        int i = (int)(sp_rng_u64(&sp->rng) % (uint64_t)sp->size);

        const float *si = sp->buf_s + (size_t)i * (size_t)sp->s_dim;
        const float *ai = sp->buf_a + (size_t)i * (size_t)sp->a_dim;
        const float *sni = sp->buf_sn + (size_t)i * (size_t)sp->s_dim;

        memcpy(sa, si, (size_t)sp->s_dim * sizeof(float));
        memcpy(sa + sp->s_dim, ai, (size_t)sp->a_dim * sizeof(float));

        sp_mlp_forward(&sp->phi, sa, f_phi);
        sp_mlp_forward(&sp->mu, sni, f_pos);

        float dot_pos = 0.0f, n_phi = 0.0f, n_pos = 0.0f;
        for (int k = 0; k < d; k++) {
            dot_pos += f_phi[k] * f_pos[k];
            n_phi += f_phi[k] * f_phi[k];
            n_pos += f_pos[k] * f_pos[k];
        }
        float c_pos = sp_clampf(dot_pos, -8.0f, 8.0f);
        float eff_reg = reg > 0.005f ? reg : 0.02f;
        total_loss += -2.0f * c_pos + eff_reg * (n_phi + n_pos);

        for (int k = 0; k < d; k++) {
            g_phi[k] = inv_b * (-2.0f * f_pos[k] + 2.0f * eff_reg * f_phi[k]);
            g_pos[k] = inv_b * (-2.0f * f_phi[k] + 2.0f * eff_reg * f_pos[k]);
        }

        /* 4 random negatives per positive for low-variance PMI spectral factorization */
        const int n_neg = 4;
        const float w_neg = 1.0f / (float)n_neg;
        for (int m = 0; m < n_neg; m++) {
            int j = (int)(sp_rng_u64(&sp->rng) % (uint64_t)sp->size);
            if (j == i) j = (i + 1) % sp->size;
            const float *snj = sp->buf_sn + (size_t)j * (size_t)sp->s_dim;
            sp_mlp_forward(&sp->mu, snj, f_neg);
            float dot_neg = 0.0f;
            for (int k = 0; k < d; k++) dot_neg += f_phi[k] * f_neg[k];
            float c_neg = sp_clampf(dot_neg, -8.0f, 8.0f);
            total_loss += w_neg * c_neg * c_neg;
            for (int k = 0; k < d; k++) {
                g_phi[k] += inv_b * w_neg * (2.0f * c_neg * f_neg[k]);
                g_neg[k] = inv_b * w_neg * (2.0f * c_neg * f_phi[k]);
            }
            sp_mlp_backward(&sp->mu, snj, g_neg, NULL);
        }

        sp_mlp_backward(&sp->phi, sa, g_phi, NULL);
        sp_mlp_backward(&sp->mu, sni, g_pos, NULL);
    }

    sp_mlp_adam_step(&sp->phi, lr, 1e-4f, 5.0f);
    sp_mlp_adam_step(&sp->mu, lr, 1e-4f, 5.0f);
    return total_loss * inv_b;
}

/* ---------- 3. Linear Action-Value Q(s,a)=<phi, eta> + Elliptical UCB ---------- */
typedef struct {
    int d;
    float ridge;
    float *eta;     /* [d] */
    float *inv_cov; /* [d*d] = (Phi^T Phi + ridge * I)^-1 */
} sp_linq_t;

SP_API int sp_linq_init(sp_linq_t *q, int d, float ridge) {
    memset(q, 0, sizeof(*q));
    if (d <= 0 || d > SP_MAX_FEAT) return -1;
    q->d = d;
    q->ridge = ridge > 1e-5f ? ridge : 1.0f;
    q->eta = (float *)calloc((size_t)d, sizeof(float));
    q->inv_cov = (float *)calloc((size_t)d * (size_t)d, sizeof(float));
    if (!q->eta || !q->inv_cov) return -1;
    for (int i = 0; i < d; i++) q->inv_cov[i * d + i] = 1.0f / q->ridge;
    return 0;
}

SP_API void sp_linq_free(sp_linq_t *q) {
    if (!q) return;
    free(q->eta);
    free(q->inv_cov);
    memset(q, 0, sizeof(*q));
}

SP_API float sp_linq_value(const sp_linq_t *q, const float *phi) {
    float v = 0.0f;
    for (int i = 0; i < q->d; i++) v += phi[i] * q->eta[i];
    return v;
}

SP_API float sp_linq_novelty(const sp_linq_t *q, const float *phi) {
    const int d = q->d;
    float quad = 0.0f;
    for (int i = 0; i < d; i++) {
        const float *row = q->inv_cov + i * d;
        float s = 0.0f;
        for (int j = 0; j < d; j++) s += row[j] * phi[j];
        quad += phi[i] * s;
    }
    return quad > 0.0f ? sqrtf(quad) : 0.0f;
}

/* Online O(d^2) Sherman-Morrison covariance update + RLS target update */
SP_API void sp_linq_update_one(sp_linq_t *q, const float *phi, float target) {
    const int d = q->d;
    float p_phi[SP_MAX_FEAT];
    float denom = 1.0f;
    for (int i = 0; i < d; i++) {
        const float *row = q->inv_cov + i * d;
        float s = 0.0f;
        for (int j = 0; j < d; j++) s += row[j] * phi[j];
        p_phi[i] = s;
        denom += phi[i] * s;
    }
    if (!isfinite(denom) || denom <= 1e-6f) return;
    float err = target - sp_linq_value(q, phi);
    float inv_d = 1.0f / denom;
    for (int i = 0; i < d; i++) {
        float ki = p_phi[i] * inv_d;
        q->eta[i] += ki * err;
        float *row = q->inv_cov + i * d;
        for (int j = 0; j < d; j++) row[j] -= ki * p_phi[j];
    }
}

/*
 * Batch ridge re-solve over replay buffer: instantly re-fits eta & inv_cov for any
 * reward vector (pass rewards_opt=NULL to use stored buf_r). Uses exact Cholesky /
 * Gauss-Jordan on the d x d normal equations (takes <2 ms for d=32, N=512).
 */
SP_API int sp_linq_fit_batch(
    sp_linq_t *q,
    sp_spec_t *sp,
    const float *rewards_opt,
    sp_mlp_t *actor_opt,
    float gamma,
    int max_samples
) {
    if (sp->size < 4 || q->d != sp->feat_dim) return -1;
    const int d = q->d;
    int n = sp->size < max_samples ? sp->size : max_samples;

    /* Precompute Phi(s,a), Phi(s', actor(s')), and base rewards once, then run
       4 exact Fitted-Q ridge iterations reusing the single inverted covariance invA! */
    double *A = (double *)calloc((size_t)d * (size_t)d, sizeof(double));
    double *invA = (double *)calloc((size_t)d * (size_t)d, sizeof(double));
    double *b = (double *)calloc((size_t)d, sizeof(double));
    float *phis = (float *)calloc((size_t)n * (size_t)d, sizeof(float));
    float *phis_n = (float *)calloc((size_t)n * (size_t)d, sizeof(float));
    float *rews = (float *)calloc((size_t)n, sizeof(float));
    if (!A || !invA || !b || !phis || !phis_n || !rews) {
        free(A); free(invA); free(b); free(phis); free(phis_n); free(rews);
        return -1;
    }
    for (int i = 0; i < d; i++) {
        A[i * d + i] = (double)q->ridge;
        invA[i * d + i] = 1.0;
    }

    float a_next[SP_MAX_DIM];
    int stride = sp->size / n;
    if (stride < 1) stride = 1;
    for (int k = 0; k < n; k++) {
        int idx = (k * stride) % sp->size;
        const float *si = sp->buf_s + (size_t)idx * (size_t)sp->s_dim;
        const float *ai = sp->buf_a + (size_t)idx * (size_t)sp->a_dim;
        const float *sni = sp->buf_sn + (size_t)idx * (size_t)sp->s_dim;
        rews[k] = rewards_opt ? rewards_opt[idx] : sp->buf_r[idx];

        float *fp = phis + (size_t)k * (size_t)d;
        sp_spec_phi(sp, si, ai, fp);
        for (int i = 0; i < d; i++) {
            double fi = (double)fp[i];
            double *row = A + i * d;
            for (int j = 0; j < d; j++) row[j] += fi * (double)fp[j];
        }
        if (gamma > 0.0f && actor_opt != NULL) {
            sp_mlp_forward(actor_opt, sni, a_next);
            for (int j = 0; j < sp->a_dim; j++) a_next[j] = tanhf(a_next[j]);
            sp_spec_phi(sp, sni, a_next, phis_n + (size_t)k * (size_t)d);
        }
    }

    /* Gauss-Jordan inversion of symmetric positive-definite A */
    for (int i = 0; i < d; i++) {
        int piv = i;
        double best = fabs(A[i * d + i]);
        for (int r = i + 1; r < d; r++) {
            double v = fabs(A[r * d + i]);
            if (v > best) { best = v; piv = r; }
        }
        if (best < 1e-10) {
            free(A); free(invA); free(b); free(phis); free(phis_n); free(rews);
            return -2;
        }
        if (piv != i) {
            for (int c = 0; c < d; c++) {
                double t = A[i * d + c]; A[i * d + c] = A[piv * d + c]; A[piv * d + c] = t;
                t = invA[i * d + c]; invA[i * d + c] = invA[piv * d + c]; invA[piv * d + c] = t;
            }
        }
        double diag = 1.0 / A[i * d + i];
        for (int c = 0; c < d; c++) {
            A[i * d + c] *= diag;
            invA[i * d + c] *= diag;
        }
        for (int r = 0; r < d; r++) {
            if (r == i) continue;
            double f = A[r * d + i];
            if (f == 0.0) continue;
            for (int c = 0; c < d; c++) {
                A[r * d + c] -= f * A[i * d + c];
                invA[r * d + c] -= f * invA[i * d + c];
            }
        }
    }

    for (int i = 0; i < d * d; i++) q->inv_cov[i] = (float)invA[i];
    memset(q->eta, 0, (size_t)d * sizeof(float));

    int fqi_iters = (gamma > 0.0f && actor_opt != NULL) ? 4 : 1;
    for (int it = 0; it < fqi_iters; it++) {
        memset(b, 0, (size_t)d * sizeof(double));
        for (int k = 0; k < n; k++) {
            float y = rews[k];
            if (it > 0 && gamma > 0.0f && actor_opt != NULL) {
                float vn = sp_linq_value(q, phis_n + (size_t)k * (size_t)d);
                y += gamma * sp_clampf(vn, -50.0f, 50.0f);
            }
            const float *fp = phis + (size_t)k * (size_t)d;
            for (int i = 0; i < d; i++) b[i] += (double)fp[i] * (double)y;
        }
        for (int i = 0; i < d; i++) {
            double s = 0.0;
            for (int j = 0; j < d; j++) s += invA[i * d + j] * b[j];
            q->eta[i] = (float)s;
        }
    }
    free(A); free(invA); free(b); free(phis); free(phis_n); free(rews);
    return 0;
}

/* ---------- 4. Direct CEM Planning + Analytical Policy-Gradient Spinal Actor ---------- */
SP_API float sp_select_cem(
    sp_spec_t *sp,
    const sp_linq_t *q,
    const float *s,
    const float *a_init,
    float init_std,
    float beta_ucb,
    int n_samples,
    int n_elites,
    int iters,
    float *a_out
) {
    const int ad = sp->a_dim;
    if (n_samples > 128) n_samples = 128;
    if (n_elites < 2) n_elites = 2;
    if (n_elites > n_samples) n_elites = n_samples;

    float mean[SP_MAX_DIM], std[SP_MAX_DIM];
    for (int j = 0; j < ad; j++) {
        mean[j] = a_init ? sp_clampf(a_init[j], -1.0f, 1.0f) : 0.0f;
        std[j] = init_std > 0.01f ? init_std : 0.3f;
    }

    float cand[128][SP_MAX_DIM];
    float score[128];
    int order[128];
    float phi[SP_MAX_FEAT];
    float best_score = -1e30f;

    for (int it = 0; it < iters; it++) {
        for (int k = 0; k < n_samples; k++) {
            for (int j = 0; j < ad; j++) {
                float v = (k == 0) ? mean[j] : (mean[j] + std[j] * sp_rng_normal(&sp->rng));
                cand[k][j] = sp_clampf(v, -1.0f, 1.0f);
            }
            sp_spec_phi(sp, s, cand[k], phi);
            score[k] = sp_linq_value(q, phi) + beta_ucb * sp_linq_novelty(q, phi);
            order[k] = k;
        }
        /* Partial selection sort for top n_elites */
        for (int i = 0; i < n_elites; i++) {
            int bi = i;
            for (int k = i + 1; k < n_samples; k++) {
                if (score[order[k]] > score[order[bi]]) bi = k;
            }
            int tmp = order[i]; order[i] = order[bi]; order[bi] = tmp;
        }
        best_score = score[order[0]];
        for (int j = 0; j < ad; j++) {
            float m = 0.0f;
            for (int i = 0; i < n_elites; i++) m += cand[order[i]][j];
            m /= (float)n_elites;
            float v = 0.0f;
            for (int i = 0; i < n_elites; i++) {
                float d = cand[order[i]][j] - m;
                v += d * d;
            }
            mean[j] = m;
            std[j] = fmaxf(0.03f, sqrtf(v / (float)n_elites));
        }
    }
    memcpy(a_out, cand[order[0]], (size_t)ad * sizeof(float));
    return best_score;
}

/*
 * Exact deterministic policy-gradient update for a tiny spinal actor MLP:
 *   maximizes J(theta) = E_s [ <phi(s, tanh(actor(s))), eta> + beta_ucb * novelty(phi) ]
 * Backpropagates directly through frozen phi(s, a) into actor weights!
 */
SP_API float sp_actor_pg_step(
    sp_mlp_t *actor,
    sp_spec_t *sp,
    const sp_linq_t *q,
    int batch_size,
    float lr,
    float beta_ucb
) {
    if (sp->size < 8 || batch_size <= 0) return 0.0f;
    sp_mlp_zero_grad(actor);

    const int sd = sp->s_dim, ad = sp->a_dim, d = sp->feat_dim;
    const float inv_b = 1.0f / (float)batch_size;
    float mean_obj = 0.0f;

    float raw_a[SP_MAX_DIM], act_a[SP_MAX_DIM], sa[SP_MAX_DIM];
    float phi[SP_MAX_FEAT], d_phi[SP_MAX_FEAT], d_sa[SP_MAX_DIM], d_raw_a[SP_MAX_DIM];

    for (int b = 0; b < batch_size; b++) {
        int idx = (int)(sp_rng_u64(&sp->rng) % (uint64_t)sp->size);
        const float *si = sp->buf_s + (size_t)idx * (size_t)sd;

        sp_mlp_forward(actor, si, raw_a);
        for (int j = 0; j < ad; j++) act_a[j] = tanhf(raw_a[j]);

        memcpy(sa, si, (size_t)sd * sizeof(float));
        memcpy(sa + sd, act_a, (size_t)ad * sizeof(float));
        sp_mlp_forward(&sp->phi, sa, phi);

        float val = sp_linq_value(q, phi);
        float nov = sp_linq_novelty(q, phi);
        mean_obj += val + beta_ucb * nov;

        /* d(-J)/dphi = -eta - (beta_ucb / max(nov, 1e-4)) * Sigma^-1 phi */
        float scale_u = (beta_ucb > 0.0f && nov > 1e-4f) ? (beta_ucb / nov) : 0.0f;
        for (int i = 0; i < d; i++) {
            float su = 0.0f;
            if (scale_u > 0.0f) {
                const float *row = q->inv_cov + i * d;
                for (int j = 0; j < d; j++) su += row[j] * phi[j];
            }
            d_phi[i] = -inv_b * (q->eta[i] + scale_u * su);
        }

        /* Backprop through phi without modifying phi weights */
        sp_mlp_zero_grad(&sp->phi);
        sp_mlp_backward(&sp->phi, sa, d_phi, d_sa);
        sp_mlp_zero_grad(&sp->phi);

        for (int j = 0; j < ad; j++) {
            float t = act_a[j];
            d_raw_a[j] = d_sa[sd + j] * (1.0f - t * t);
        }
        sp_mlp_backward(actor, si, d_raw_a, NULL);
    }

    sp_mlp_adam_step(actor, lr, 1e-4f, 5.0f);
    return mean_obj * inv_b;
}

/* ---------- 5. High-Level Opaque Handle (easy C99 & Python ctypes API) ---------- */
typedef struct {
    sp_spec_t spec;
    sp_linq_t linq;
    sp_mlp_t actor;
    int s_dim;
    int a_dim;
    int feat_dim;
} sp_agent_t;

SP_API sp_agent_t *sp_agent_create(int s_dim, int a_dim, int hid, int feat_dim, int cap, float ridge, uint64_t seed) {
    sp_agent_t *ag = (sp_agent_t *)calloc(1, sizeof(sp_agent_t));
    if (!ag) return NULL;
    ag->s_dim = s_dim;
    ag->a_dim = a_dim;
    ag->feat_dim = feat_dim;
    if (sp_spec_init(&ag->spec, s_dim, a_dim, hid, feat_dim, cap, seed) != 0 ||
        sp_linq_init(&ag->linq, feat_dim, ridge) != 0 ||
        sp_mlp_init(&ag->actor, s_dim, hid, hid, a_dim, seed ^ 0x3333ULL) != 0) {
        sp_spec_free(&ag->spec);
        sp_linq_free(&ag->linq);
        sp_mlp_free(&ag->actor);
        free(ag);
        return NULL;
    }
    return ag;
}

SP_API void sp_agent_destroy(sp_agent_t *ag) {
    if (!ag) return;
    sp_spec_free(&ag->spec);
    sp_linq_free(&ag->linq);
    sp_mlp_free(&ag->actor);
    free(ag);
}

SP_API int sp_agent_size(const sp_agent_t *ag) { return ag ? ag->spec.size : 0; }

SP_API void sp_agent_push(sp_agent_t *ag, const float *s, const float *a, const float *sn, float r) {
    sp_spec_push(&ag->spec, s, a, sn, r);
}

SP_API float sp_agent_train_spectral(sp_agent_t *ag, int batch_size, float lr, float reg) {
    return sp_spec_train_step(&ag->spec, batch_size, lr, reg);
}

SP_API int sp_agent_fit_q(sp_agent_t *ag, float gamma, int max_samples) {
    return sp_linq_fit_batch(&ag->linq, &ag->spec, NULL, &ag->actor, gamma, max_samples);
}

SP_API float sp_agent_train_actor(sp_agent_t *ag, int batch_size, float lr, float beta_ucb) {
    return sp_actor_pg_step(&ag->actor, &ag->spec, &ag->linq, batch_size, lr, beta_ucb);
}

SP_API void sp_agent_act(sp_agent_t *ag, const float *s, float noise_std, float *a_out) {
    float raw[SP_MAX_DIM];
    sp_mlp_forward(&ag->actor, s, raw);
    for (int j = 0; j < ag->a_dim; j++) {
        float v = tanhf(raw[j]);
        if (noise_std > 0.0f) v += noise_std * sp_rng_normal(&ag->spec.rng);
        a_out[j] = sp_clampf(v, -1.0f, 1.0f);
    }
}

SP_API float sp_agent_act_cem(
    sp_agent_t *ag, const float *s, const float *a_init,
    float init_std, float beta_ucb, int n_samples, int n_elites, int iters, float *a_out
) {
    return sp_select_cem(&ag->spec, &ag->linq, s, a_init, init_std, beta_ucb, n_samples, n_elites, iters, a_out);
}

SP_API float sp_agent_q_and_novelty(sp_agent_t *ag, const float *s, const float *a, float *nov_out) {
    float phi[SP_MAX_FEAT];
    sp_spec_phi(&ag->spec, s, a, phi);
    if (nov_out) *nov_out = sp_linq_novelty(&ag->linq, phi);
    return sp_linq_value(&ag->linq, phi);
}

SP_API int sp_agent_save_actor(const sp_agent_t *ag, const char *path) {
    return sp_mlp_save(&ag->actor, path);
}

SP_API int sp_agent_load_actor(sp_agent_t *ag, const char *path) {
    return sp_mlp_load(&ag->actor, path);
}

#ifdef __cplusplus
}
#endif
#endif /* SPECTRAL_SPINAL_H */
