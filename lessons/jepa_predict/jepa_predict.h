/*
 * jepa_predict.h — Minimal, domain-agnostic SIGReg Latent Predictor (C99 + pthread)
 *
 * One small material, zero opinions:
 *   - encode(obs) -> z in N(0, I_D) via exact 17-knot Epps-Pulley SIGReg
 *   - predict(z, act) -> z_hat = z + delta_mlp(z, act)  (residual dynamics)
 *   - learn(obs, executed_act, next_obs, valid) -> prequential honesty metrics:
 *       * competence  = 1 - pred_mse / persist_mse   (beats "nothing changes"?)
 *       * action_gain = 1 - pred_mse / shuffled_mse  (executed action is causal?)
 *       * surprise    = pred_mse / ema_pred_mse      (normalized anomaly signal)
 *   - save(path) / load(path)                        (disposable weight artifact)
 *   - start_async() / stop_async()                   (non-blocking background SGD)
 *
 * No actor. No planner. No value head. No domain constants.
 * Works identically for robotics, web traffic, schedulers, or anomaly senses.
 *
 * Compile:
 *   cc -std=c99 -O3 -march=native -pthread -shared -fPIC \
 *      -DJEPAP_IMPLEMENTATION jepa_predict.h -lm -o libjepa_predict.so
 */
#ifndef JEPA_PREDICT_H
#define JEPA_PREDICT_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#ifndef JP_API
#define JP_API
#endif

#define JP_MAX_OBS   256
#define JP_MAX_ACT   128
#define JP_MAX_Z     64
#define JP_MAX_HID   128
#define JP_SIG_KNOTS 17
#define JP_SIG_DIRS  16
#define JP_MAGIC     0x5041504Au /* "JPAP" */
#define JP_VERSION   1

typedef struct {
    float surprise;     /* pred_mse / (ema_pred_mse + eps), 0 when no error */
    float pred_mse;     /* ||pred(z_t, a_t) - z_{t+1}||^2 / D */
    float persist_mse;  /* ||z_t - z_{t+1}||^2 / D (nothing-changes baseline) */
    float shuffled_mse; /* ||pred(z_t, a_rand) - z_{t+1}||^2 / D */
    float competence;   /* 1 - ema_pred / ema_persist (0 when no-evidence stillness) */
    float action_gain;  /* 1 - ema_pred / ema_shuffled (action-conditioned predictive gain; 0 when no evidence) */
    float sigreg_loss;  /* last SIGReg isotropic Gaussianity loss */
    uint64_t iters;
    uint64_t transitions;
    int valid_accepted;
} jp_metrics_t;

typedef struct jp_model jp_model_t;

JP_API jp_model_t *jp_create(int obs_dim, int act_dim, int z_dim, int hid, int cap, uint64_t seed);
JP_API void        jp_destroy(jp_model_t *m);

JP_API void jp_encode(jp_model_t *m, const float *obs, float *z_out);
JP_API void jp_predict(jp_model_t *m, const float *z, const float *act, float *z_next_out);

JP_API jp_metrics_t jp_learn(
    jp_model_t *m,
    const float *obs,
    const float *executed_act,
    const float *next_obs,
    int valid
);

JP_API float jp_train_step(jp_model_t *m, int batch_size, float lr, float sigreg_lambda);
JP_API jp_metrics_t jp_stats(jp_model_t *m);

JP_API int  jp_start_async(jp_model_t *m, int batch_size, float lr, float sigreg_lambda, int sleep_us);
JP_API void jp_stop_async(jp_model_t *m);

JP_API int jp_save(jp_model_t *m, const char *path);
JP_API int jp_load(jp_model_t *m, const char *path);

#ifdef __cplusplus
}
#endif

#ifdef JEPAP_IMPLEMENTATION

#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <math.h>
#include <pthread.h>
#include <time.h>

typedef struct { uint64_t s; } jp_rng_t;

static inline uint64_t jp_next_u64(jp_rng_t *r) {
    uint64_t z = (r->s += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}
static inline float jp_uniform(jp_rng_t *r) {
    return (float)((jp_next_u64(r) >> 40) * (1.0 / 16777216.0));
}
static inline float jp_gauss(jp_rng_t *r) {
    float u1 = jp_uniform(r); if (u1 < 1e-7f) u1 = 1e-7f;
    float u2 = jp_uniform(r);
    return sqrtf(-2.0f * logf(u1)) * cosf(6.28318530718f * u2);
}

/* Exact 17-knot symmetric Epps-Pulley quadrature on [0, 3] */
static const float JP_KNOT_T[JP_SIG_KNOTS] = {
    -3.0f, -2.625f, -2.25f, -1.875f, -1.5f, -1.125f, -0.75f, -0.375f,
     0.0f,  0.375f,  0.75f,  1.125f,  1.5f,  1.875f,  2.25f,  2.625f, 3.0f
};
static const float JP_KNOT_W[JP_SIG_KNOTS] = {
    0.00208106f, 0.01195559f, 0.02988062f, 0.06480279f, 0.12194923f,
    0.19918075f, 0.28238451f, 0.34740038f, 0.37209480f, 0.34740038f,
    0.28238451f, 0.19918075f, 0.12194923f, 0.06480279f, 0.02988062f,
    0.01195559f, 0.00208106f
};
static const float JP_KNOT_PHI[JP_SIG_KNOTS] = {
    0.01110900f, 0.03188055f, 0.07955951f, 0.17242162f, 0.32465247f,
    0.53109467f, 0.75483960f, 0.93210221f, 1.00000000f, 0.93210221f,
    0.75483960f, 0.53109467f, 0.32465247f, 0.17242162f, 0.07955951f,
    0.03188055f, 0.01110900f
};

typedef struct {
    /* Encoder: obs -> hid -> z */
    float *ew1, *eb1, *ew2, *eb2;
    /* Residual predictor: [z, act] -> hid -> delta_z */
    float *pw1, *pb1, *pw2, *pb2;
} jp_weights_t;

typedef struct {
    int obs_dim, act_dim, z_dim, hid;
    size_t n_params;
    float *blob; /* contiguous weight memory */
    jp_weights_t w;
} jp_param_pack_t;

static void jp_bind_pack(jp_param_pack_t *p) {
    int S = p->obs_dim, A = p->act_dim, D = p->z_dim, H = p->hid;
    float *q = p->blob;
    p->w.ew1 = q; q += (size_t)H * S;
    p->w.eb1 = q; q += (size_t)H;
    p->w.ew2 = q; q += (size_t)D * H;
    p->w.eb2 = q; q += (size_t)D;
    p->w.pw1 = q; q += (size_t)H * (D + A);
    p->w.pb1 = q; q += (size_t)H;
    p->w.pw2 = q; q += (size_t)D * H;
    p->w.pb2 = q; q += (size_t)D;
    p->n_params = (size_t)(q - p->blob);
}

static int jp_alloc_pack(jp_param_pack_t *p, int S, int A, int D, int H) {
    memset(p, 0, sizeof(*p));
    p->obs_dim = S; p->act_dim = A; p->z_dim = D; p->hid = H;
    size_t n = (size_t)H * S + H + (size_t)D * H + D
             + (size_t)H * (D + A) + H + (size_t)D * H + D;
    p->blob = (float *)calloc(n, sizeof(float));
    if (!p->blob) return -1;
    jp_bind_pack(p);
    return 0;
}

static void jp_free_pack(jp_param_pack_t *p) {
    free(p->blob);
    memset(p, 0, sizeof(*p));
}

static void jp_init_weights(jp_param_pack_t *p, jp_rng_t *rng) {
    int S = p->obs_dim, A = p->act_dim, D = p->z_dim, H = p->hid;
    float se1 = sqrtf(2.0f / (float)(S + H));
    float se2 = sqrtf(2.0f / (float)(H + D));
    float sp1 = sqrtf(2.0f / (float)(D + A + H));
    /* Near-zero init on residual head so step-0 starts at persistence z_hat ~= z */
    float sp2 = 0.02f / sqrtf((float)H);
    for (int i = 0; i < H * S; i++) p->w.ew1[i] = jp_gauss(rng) * se1;
    for (int i = 0; i < D * H; i++) p->w.ew2[i] = jp_gauss(rng) * se2;
    for (int i = 0; i < H * (D + A); i++) p->w.pw1[i] = jp_gauss(rng) * sp1;
    for (int i = 0; i < D * H; i++) p->w.pw2[i] = jp_gauss(rng) * sp2;
}

static void jp_encode_w(const jp_param_pack_t *p, const float *obs, float *h_out, float *z_out) {
    int S = p->obs_dim, D = p->z_dim, H = p->hid;
    float hbuf[JP_MAX_HID];
    float *h = h_out ? h_out : hbuf;
    for (int j = 0; j < H; j++) {
        float acc = p->w.eb1[j];
        const float *row = p->w.ew1 + (size_t)j * S;
        for (int i = 0; i < S; i++) acc += row[i] * obs[i];
        h[j] = tanhf(acc);
    }
    for (int k = 0; k < D; k++) {
        float acc = p->w.eb2[k];
        const float *row = p->w.ew2 + (size_t)k * H;
        for (int j = 0; j < H; j++) acc += row[j] * h[j];
        z_out[k] = acc;
    }
}

static void jp_predict_w(const jp_param_pack_t *p, const float *z, const float *act, float *h_out, float *z_next) {
    int A = p->act_dim, D = p->z_dim, H = p->hid;
    int in_dim = D + A;
    float hbuf[JP_MAX_HID];
    float *h = h_out ? h_out : hbuf;
    for (int j = 0; j < H; j++) {
        float acc = p->w.pb1[j];
        const float *row = p->w.pw1 + (size_t)j * in_dim;
        for (int i = 0; i < D; i++) acc += row[i] * z[i];
        for (int i = 0; i < A; i++) acc += row[D + i] * act[i];
        h[j] = tanhf(acc);
    }
    for (int k = 0; k < D; k++) {
        float acc = p->w.pb2[k];
        const float *row = p->w.pw2 + (size_t)k * H;
        for (int j = 0; j < H; j++) acc += row[j] * h[j];
        z_next[k] = z[k] + acc; /* residual over persistence */
    }
}

/* Split replay: half recent ring, half high-delta diverse reservoir */
typedef struct {
    int cap, half, obs_dim, act_dim;
    int rec_len, rec_head;
    int div_len;
    uint64_t total_seen;
    float *s, *a, *sn, *delta;
} jp_replay_t;

static int jp_replay_init(jp_replay_t *rb, int cap, int S, int A) {
    memset(rb, 0, sizeof(*rb));
    if (cap < 64) cap = 64;
    if (cap & 1) cap++;
    rb->cap = cap; rb->half = cap / 2;
    rb->obs_dim = S; rb->act_dim = A;
    rb->s  = (float *)calloc((size_t)cap * S, sizeof(float));
    rb->a  = (float *)calloc((size_t)cap * A, sizeof(float));
    rb->sn = (float *)calloc((size_t)cap * S, sizeof(float));
    rb->delta = (float *)calloc((size_t)cap, sizeof(float));
    if (!rb->s || !rb->a || !rb->sn || !rb->delta) return -1;
    return 0;
}

static void jp_replay_free(jp_replay_t *rb) {
    free(rb->s); free(rb->a); free(rb->sn); free(rb->delta);
    memset(rb, 0, sizeof(*rb));
}

static void jp_replay_push(jp_replay_t *rb, const float *s, const float *a, const float *sn, jp_rng_t *rng) {
    int S = rb->obs_dim, A = rb->act_dim;
    float d2 = 0.0f;
    for (int i = 0; i < S; i++) { float d = sn[i] - s[i]; d2 += d * d; }
    d2 /= (float)(S > 0 ? S : 1);

    /* 1. Recent ring [0 .. half-1] */
    int idx = rb->rec_head;
    memcpy(rb->s  + (size_t)idx * S, s,  (size_t)S * sizeof(float));
    memcpy(rb->a  + (size_t)idx * A, a,  (size_t)A * sizeof(float));
    memcpy(rb->sn + (size_t)idx * S, sn, (size_t)S * sizeof(float));
    rb->delta[idx] = d2;
    rb->rec_head = (rb->rec_head + 1) % rb->half;
    if (rb->rec_len < rb->half) rb->rec_len++;
    rb->total_seen++;

    /* 2. Diverse dynamic reservoir [half .. cap-1]: prefers non-still transitions */
    int slot = -1;
    if (rb->div_len < rb->half) {
        slot = rb->half + rb->div_len++;
    } else {
        int cand = rb->half + (int)(jp_next_u64(rng) % (uint64_t)rb->half);
        if (d2 >= rb->delta[cand] * 0.5f || jp_uniform(rng) < 0.05f) {
            slot = cand;
        }
    }
    if (slot >= 0) {
        memcpy(rb->s  + (size_t)slot * S, s,  (size_t)S * sizeof(float));
        memcpy(rb->a  + (size_t)slot * A, a,  (size_t)A * sizeof(float));
        memcpy(rb->sn + (size_t)slot * S, sn, (size_t)S * sizeof(float));
        rb->delta[slot] = d2;
    }
}

struct jp_model {
    int obs_dim, act_dim, z_dim, hid;
    jp_param_pack_t live;   /* inference snapshot */
    jp_param_pack_t train;  /* background trainer weights */
    jp_param_pack_t grad;   /* gradient accumulator */
    float *adam_m, *adam_v;
    uint64_t adam_t;
    jp_replay_t rb;
    jp_rng_t live_rng, train_rng;

    /* Online prequential honesty EMAs */
    float ema_pred, ema_persist, ema_shuffled, last_sigreg;
    int ema_init;
    int has_shuf_ema;
    uint64_t iters;
    uint64_t transitions;

    /* Sync primitives (lock order: train_mu -> rb_mu / w_mu; ctrl_mu leaf) */
    pthread_mutex_t w_mu;
    pthread_mutex_t rb_mu;
    pthread_mutex_t train_mu;
    pthread_mutex_t ctrl_mu;
    pthread_t thread;
    int async_running;
    int async_stop;
    int async_batch;
    float async_lr, async_lam;
    int async_sleep_us;
};

#define JP_NO_EVIDENCE_EPS 1e-5f

static inline int jp_all_finite(const float *v, int n) {
    for (int i = 0; i < n; i++) {
        if (!isfinite(v[i])) return 0;
    }
    return 1;
}

static inline float jp_ratio_gain(float err, float base) {
    if (!isfinite(err) || !isfinite(base) || base <= JP_NO_EVIDENCE_EPS) {
        return 0.0f; /* No evidence (nothing moved / zero baseline signal) */
    }
    return 1.0f - err / base;
}

JP_API jp_model_t *jp_create(int obs_dim, int act_dim, int z_dim, int hid, int cap, uint64_t seed) {
    if (obs_dim <= 0 || obs_dim > JP_MAX_OBS) return NULL;
    if (act_dim <= 0 || act_dim > JP_MAX_ACT) return NULL;
    if (z_dim   <= 0 || z_dim   > JP_MAX_Z)   return NULL;
    if (hid     <= 0 || hid     > JP_MAX_HID) return NULL;

    jp_model_t *m = (jp_model_t *)calloc(1, sizeof(*m));
    if (!m) return NULL;
    m->obs_dim = obs_dim; m->act_dim = act_dim; m->z_dim = z_dim; m->hid = hid;
    m->live_rng.s  = seed ^ 0xA5A5A5A512345678ULL;
    m->train_rng.s = seed ^ 0x5A5A5A5A87654321ULL;

    if (jp_alloc_pack(&m->live,  obs_dim, act_dim, z_dim, hid) != 0 ||
        jp_alloc_pack(&m->train, obs_dim, act_dim, z_dim, hid) != 0 ||
        jp_alloc_pack(&m->grad,  obs_dim, act_dim, z_dim, hid) != 0 ||
        jp_replay_init(&m->rb, cap, obs_dim, act_dim) != 0) {
        jp_destroy(m);
        return NULL;
    }
    m->adam_m = (float *)calloc(m->train.n_params, sizeof(float));
    m->adam_v = (float *)calloc(m->train.n_params, sizeof(float));
    if (!m->adam_m || !m->adam_v) { jp_destroy(m); return NULL; }

    jp_init_weights(&m->train, &m->train_rng);
    memcpy(m->live.blob, m->train.blob, m->train.n_params * sizeof(float));
    pthread_mutex_init(&m->w_mu, NULL);
    pthread_mutex_init(&m->rb_mu, NULL);
    pthread_mutex_init(&m->train_mu, NULL);
    pthread_mutex_init(&m->ctrl_mu, NULL);
    return m;
}

JP_API void jp_destroy(jp_model_t *m) {
    if (!m) return;
    jp_stop_async(m);
    pthread_mutex_destroy(&m->w_mu);
    pthread_mutex_destroy(&m->rb_mu);
    pthread_mutex_destroy(&m->train_mu);
    pthread_mutex_destroy(&m->ctrl_mu);
    jp_free_pack(&m->live);
    jp_free_pack(&m->train);
    jp_free_pack(&m->grad);
    free(m->adam_m);
    free(m->adam_v);
    jp_replay_free(&m->rb);
    free(m);
}

JP_API void jp_encode(jp_model_t *m, const float *obs, float *z_out) {
    if (!m || !obs || !z_out) return;
    pthread_mutex_lock(&m->w_mu);
    jp_encode_w(&m->live, obs, NULL, z_out);
    pthread_mutex_unlock(&m->w_mu);
}

JP_API void jp_predict(jp_model_t *m, const float *z, const float *act, float *z_next_out) {
    if (!m || !z || !act || !z_next_out) return;
    pthread_mutex_lock(&m->w_mu);
    jp_predict_w(&m->live, z, act, NULL, z_next_out);
    pthread_mutex_unlock(&m->w_mu);
}

static float jp_mse_vec(const float *a, const float *b, int n) {
    float s = 0.0f;
    for (int i = 0; i < n; i++) { float d = a[i] - b[i]; s += d * d; }
    return s / (float)(n > 0 ? n : 1);
}

JP_API jp_metrics_t jp_learn(
    jp_model_t *m,
    const float *obs,
    const float *executed_act,
    const float *next_obs,
    int valid
) {
    jp_metrics_t out;
    memset(&out, 0, sizeof(out));
    if (!m || !obs || !executed_act || !next_obs) return out;
    if (!valid ||
        !jp_all_finite(obs, m->obs_dim) ||
        !jp_all_finite(executed_act, m->act_dim) ||
        !jp_all_finite(next_obs, m->obs_dim)) {
        return jp_stats(m);
    }
    int D = m->z_dim, A = m->act_dim;
    float z0[JP_MAX_Z], z1[JP_MAX_Z], zhat[JP_MAX_Z], zshuf[JP_MAX_Z];
    float rand_act[JP_MAX_ACT];
    int has_rand = 0;

    /* 1. Sample a historical random action BEFORE inserting this transition */
    pthread_mutex_lock(&m->rb_mu);
    int total = m->rb.rec_len + m->rb.div_len;
    if (total > 2) {
        int r = (int)(jp_next_u64(&m->live_rng) % (uint64_t)total);
        int idx = (r < m->rb.rec_len) ? r : (m->rb.half + (r - m->rb.rec_len));
        memcpy(rand_act, m->rb.a + (size_t)idx * A, (size_t)A * sizeof(float));
        has_rand = 1;
    }
    pthread_mutex_unlock(&m->rb_mu);

    /* 2. Strict prequential evaluation BEFORE replay insertion & gradient updates */
    pthread_mutex_lock(&m->w_mu);
    jp_encode_w(&m->live, obs, NULL, z0);
    jp_encode_w(&m->live, next_obs, NULL, z1);
    jp_predict_w(&m->live, z0, executed_act, NULL, zhat);
    float pred_mse = jp_mse_vec(zhat, z1, D);
    float persist_mse = jp_mse_vec(z0, z1, D);
    float shuf_mse = 0.0f;
    if (has_rand) {
        jp_predict_w(&m->live, z0, rand_act, NULL, zshuf);
        shuf_mse = jp_mse_vec(zshuf, z1, D);
    }
    if (!isfinite(pred_mse) || !isfinite(persist_mse) || !isfinite(shuf_mse)) {
        pthread_mutex_unlock(&m->w_mu);
        return jp_stats(m);
    }
    float alpha = 0.03f;
    if (!m->ema_init) {
        m->ema_pred = pred_mse;
        m->ema_persist = persist_mse;
        m->ema_init = 1;
    } else {
        m->ema_pred    = (1.0f - alpha) * m->ema_pred    + alpha * pred_mse;
        m->ema_persist = (1.0f - alpha) * m->ema_persist + alpha * persist_mse;
    }
    if (has_rand) {
        if (!m->has_shuf_ema) {
            m->ema_shuffled = shuf_mse;
            m->has_shuf_ema = 1;
        } else {
            m->ema_shuffled = (1.0f - alpha) * m->ema_shuffled + alpha * shuf_mse;
        }
    }
    out.pred_mse     = pred_mse;
    out.persist_mse  = persist_mse;
    out.shuffled_mse = has_rand ? shuf_mse : 0.0f;
    out.surprise     = (m->ema_pred > JP_NO_EVIDENCE_EPS) ? (pred_mse / m->ema_pred) : 0.0f;
    out.competence   = jp_ratio_gain(m->ema_pred, m->ema_persist);
    out.action_gain  = m->has_shuf_ema ? jp_ratio_gain(m->ema_pred, m->ema_shuffled) : 0.0f;
    out.sigreg_loss  = m->last_sigreg;
    out.iters        = m->iters;
    out.valid_accepted = 1;
    pthread_mutex_unlock(&m->w_mu);

    /* 3. Insert into replay ONLY AFTER prequential scoring */
    pthread_mutex_lock(&m->rb_mu);
    jp_replay_push(&m->rb, obs, executed_act, next_obs, &m->live_rng);
    m->transitions++;
    out.transitions = m->transitions;
    pthread_mutex_unlock(&m->rb_mu);
    return out;
}

/* Exact 17-knot sliced Epps-Pulley SIGReg loss & gradient w.r.t. Z[B, D] */
static float jp_sigreg_grad(const float *Z, int B, int D, float *dZ, jp_rng_t *rng) {
    float total_loss = 0.0f;
    float u[JP_MAX_Z], proj[128];
    if (B > 128) B = 128;
    float invB = 1.0f / (float)B;
    float invM = 1.0f / (float)JP_SIG_DIRS;

    for (int dir = 0; dir < JP_SIG_DIRS; dir++) {
        float norm2 = 0.0f;
        for (int d = 0; d < D; d++) { u[d] = jp_gauss(rng); norm2 += u[d] * u[d]; }
        float invN = 1.0f / sqrtf(norm2 + 1e-12f);
        for (int d = 0; d < D; d++) u[d] *= invN;

        for (int b = 0; b < B; b++) {
            float p = 0.0f;
            const float *zb = Z + (size_t)b * D;
            for (int d = 0; d < D; d++) p += zb[d] * u[d];
            proj[b] = p;
        }

        float dir_loss = 0.0f;
        float dproj[128];
        memset(dproj, 0, (size_t)B * sizeof(float));

        for (int k = 0; k < JP_SIG_KNOTS; k++) {
            float t = JP_KNOT_T[k], w = JP_KNOT_W[k], phi = JP_KNOT_PHI[k];
            float re = 0.0f, im = 0.0f;
            for (int b = 0; b < B; b++) {
                float a = t * proj[b];
                re += cosf(a);
                im += sinf(a);
            }
            re *= invB; im *= invB;
            float dre = re - phi;
            dir_loss += w * (dre * dre + im * im);
            float scale = 2.0f * w * t * invB * invM;
            for (int b = 0; b < B; b++) {
                float a = t * proj[b];
                dproj[b] += scale * (-dre * sinf(a) + im * cosf(a));
            }
        }
        total_loss += dir_loss * invM;
        for (int b = 0; b < B; b++) {
            float *dzb = dZ + (size_t)b * D;
            float gp = dproj[b];
            for (int d = 0; d < D; d++) dzb[d] += gp * u[d];
        }
    }
    return total_loss;
}

JP_API float jp_train_step(jp_model_t *m, int batch_size, float lr, float sigreg_lambda) {
    if (!m) return 0.0f;
    if (batch_size < 4) batch_size = 4;
    if (batch_size > 64) batch_size = 64;
    int S = m->obs_dim, A = m->act_dim, D = m->z_dim, H = m->hid;

    pthread_mutex_lock(&m->train_mu);
    float bs[64 * JP_MAX_OBS], ba[64 * JP_MAX_ACT], bsn[64 * JP_MAX_OBS];
    pthread_mutex_lock(&m->rb_mu);
    int n_rec = m->rb.rec_len, n_div = m->rb.div_len;
    if (n_rec + n_div < 4) {
        pthread_mutex_unlock(&m->rb_mu);
        pthread_mutex_unlock(&m->train_mu);
        return 0.0f;
    }
    for (int b = 0; b < batch_size; b++) {
        int idx;
        if (n_div > 0 && (b & 1)) {
            idx = m->rb.half + (int)(jp_next_u64(&m->train_rng) % (uint64_t)n_div);
        } else {
            idx = (int)(jp_next_u64(&m->train_rng) % (uint64_t)n_rec);
        }
        memcpy(bs  + (size_t)b * S, m->rb.s  + (size_t)idx * S, (size_t)S * sizeof(float));
        memcpy(ba  + (size_t)b * A, m->rb.a  + (size_t)idx * A, (size_t)A * sizeof(float));
        memcpy(bsn + (size_t)b * S, m->rb.sn + (size_t)idx * S, (size_t)S * sizeof(float));
    }
    pthread_mutex_unlock(&m->rb_mu);

    memset(m->grad.blob, 0, m->grad.n_params * sizeof(float));

    /* Forward pass on batch */
    float h0[64 * JP_MAX_HID], h1[64 * JP_MAX_HID], hp[64 * JP_MAX_HID];
    float Z0[64 * JP_MAX_Z],   Z1[64 * JP_MAX_Z],   Zhat[64 * JP_MAX_Z];
    float dZ0[64 * JP_MAX_Z],  dZ1[64 * JP_MAX_Z];
    memset(dZ0, 0, (size_t)batch_size * D * sizeof(float));
    memset(dZ1, 0, (size_t)batch_size * D * sizeof(float));

    float pred_loss = 0.0f;
    float invBD = 1.0f / (float)(batch_size * D);
    int in_dim = D + A;

    for (int b = 0; b < batch_size; b++) {
        jp_encode_w(&m->train, bs  + (size_t)b * S, h0 + (size_t)b * H, Z0 + (size_t)b * D);
        jp_encode_w(&m->train, bsn + (size_t)b * S, h1 + (size_t)b * H, Z1 + (size_t)b * D);
        jp_predict_w(&m->train, Z0 + (size_t)b * D, ba + (size_t)b * A, hp + (size_t)b * H, Zhat + (size_t)b * D);
    }

    /* 1. Prediction loss L_pred = ||Zhat - Z1||^2 / (B*D), backprop through pred + both encs */
    for (int b = 0; b < batch_size; b++) {
        const float *z0 = Z0 + (size_t)b * D;
        const float *z1 = Z1 + (size_t)b * D;
        const float *zh = Zhat + (size_t)b * D;
        const float *hpb = hp + (size_t)b * H;
        const float *ab = ba + (size_t)b * A;
        float *dz0 = dZ0 + (size_t)b * D;
        float *dz1 = dZ1 + (size_t)b * D;
        float dhp[JP_MAX_HID];
        memset(dhp, 0, (size_t)H * sizeof(float));

        for (int k = 0; k < D; k++) {
            float err = zh[k] - z1[k];
            pred_loss += err * err * invBD;
            float g = 2.0f * err * invBD;
            dz0[k] += g;   /* residual skip d(z0 + delta)/dz0 */
            dz1[k] -= g;   /* target encoder gradient (end-to-end LeJEPA) */
            m->grad.w.pb2[k] += g;
            float *gpw2 = m->grad.w.pw2 + (size_t)k * H;
            const float *pw2 = m->train.w.pw2 + (size_t)k * H;
            for (int j = 0; j < H; j++) {
                gpw2[j] += g * hpb[j];
                dhp[j]  += g * pw2[j];
            }
        }
        for (int j = 0; j < H; j++) {
            float g = dhp[j] * (1.0f - hpb[j] * hpb[j]);
            m->grad.w.pb1[j] += g;
            float *gpw1 = m->grad.w.pw1 + (size_t)j * in_dim;
            const float *pw1 = m->train.w.pw1 + (size_t)j * in_dim;
            for (int i = 0; i < D; i++) {
                gpw1[i] += g * z0[i];
                dz0[i]  += g * pw1[i];
            }
            for (int i = 0; i < A; i++) {
                gpw1[D + i] += g * ab[i];
            }
        }
    }

    /* 2. SIGReg isotropic Gaussianity on both Z0 and Z1 */
    float dSig0[64 * JP_MAX_Z], dSig1[64 * JP_MAX_Z];
    memset(dSig0, 0, (size_t)batch_size * D * sizeof(float));
    memset(dSig1, 0, (size_t)batch_size * D * sizeof(float));
    float sig0 = jp_sigreg_grad(Z0, batch_size, D, dSig0, &m->train_rng);
    float sig1 = jp_sigreg_grad(Z1, batch_size, D, dSig1, &m->train_rng);
    float sig_loss = 0.5f * (sig0 + sig1);
    float half_lam = 0.5f * sigreg_lambda;
    for (int i = 0; i < batch_size * D; i++) {
        dZ0[i] += half_lam * dSig0[i];
        dZ1[i] += half_lam * dSig1[i];
    }

    /* 3. Backprop through shared encoder for both (bs, h0, dZ0) and (bsn, h1, dZ1) */
    for (int pass = 0; pass < 2; pass++) {
        const float *bx = (pass == 0) ? bs : bsn;
        const float *bh = (pass == 0) ? h0 : h1;
        const float *dZ = (pass == 0) ? dZ0 : dZ1;
        for (int b = 0; b < batch_size; b++) {
            const float *xb = bx + (size_t)b * S;
            const float *hb = bh + (size_t)b * H;
            const float *dz = dZ + (size_t)b * D;
            float dh[JP_MAX_HID];
            memset(dh, 0, (size_t)H * sizeof(float));
            for (int k = 0; k < D; k++) {
                float g = dz[k];
                m->grad.w.eb2[k] += g;
                float *gew2 = m->grad.w.ew2 + (size_t)k * H;
                const float *ew2 = m->train.w.ew2 + (size_t)k * H;
                for (int j = 0; j < H; j++) {
                    gew2[j] += g * hb[j];
                    dh[j]   += g * ew2[j];
                }
            }
            for (int j = 0; j < H; j++) {
                float g = dh[j] * (1.0f - hb[j] * hb[j]);
                m->grad.w.eb1[j] += g;
                float *gew1 = m->grad.w.ew1 + (size_t)j * S;
                for (int i = 0; i < S; i++) gew1[i] += g * xb[i];
            }
        }
    }

    /* 4. Global grad norm clip + AdamW update on train weights */
    float gnorm2 = 0.0f;
    for (size_t i = 0; i < m->train.n_params; i++) gnorm2 += m->grad.blob[i] * m->grad.blob[i];
    float gscale = (gnorm2 > 25.0f) ? (5.0f / sqrtf(gnorm2 + 1e-12f)) : 1.0f;

    m->adam_t++;
    float b1 = 0.9f, b2 = 0.999f, wd = 1e-4f;
    float bc1 = 1.0f - powf(b1, (float)m->adam_t);
    float bc2 = 1.0f - powf(b2, (float)m->adam_t);
    for (size_t i = 0; i < m->train.n_params; i++) {
        float g = m->grad.blob[i] * gscale;
        m->adam_m[i] = b1 * m->adam_m[i] + (1.0f - b1) * g;
        m->adam_v[i] = b2 * m->adam_v[i] + (1.0f - b2) * g * g;
        float mh = m->adam_m[i] / bc1;
        float vh = m->adam_v[i] / bc2;
        m->train.blob[i] -= lr * (mh / (sqrtf(vh) + 1e-8f) + wd * m->train.blob[i]);
    }

    /* Publish snapshot to live inference weights */
    pthread_mutex_lock(&m->w_mu);
    memcpy(m->live.blob, m->train.blob, m->train.n_params * sizeof(float));
    m->last_sigreg = sig_loss;
    m->iters++;
    pthread_mutex_unlock(&m->w_mu);
    pthread_mutex_unlock(&m->train_mu);

    return pred_loss + sigreg_lambda * sig_loss;
}

JP_API jp_metrics_t jp_stats(jp_model_t *m) {
    jp_metrics_t out;
    memset(&out, 0, sizeof(out));
    if (!m) return out;
    pthread_mutex_lock(&m->w_mu);
    out.pred_mse     = m->ema_pred;
    out.persist_mse  = m->ema_persist;
    out.shuffled_mse = m->has_shuf_ema ? m->ema_shuffled : 0.0f;
    out.competence   = m->ema_init ? jp_ratio_gain(m->ema_pred, m->ema_persist) : 0.0f;
    out.action_gain  = m->has_shuf_ema ? jp_ratio_gain(m->ema_pred, m->ema_shuffled) : 0.0f;
    out.sigreg_loss  = m->last_sigreg;
    out.iters        = m->iters;
    pthread_mutex_unlock(&m->w_mu);
    pthread_mutex_lock(&m->rb_mu);
    out.transitions = m->transitions;
    pthread_mutex_unlock(&m->rb_mu);
    return out;
}

static int jp_should_stop(jp_model_t *m) {
    pthread_mutex_lock(&m->ctrl_mu);
    int stop = m->async_stop;
    pthread_mutex_unlock(&m->ctrl_mu);
    return stop;
}

static void *jp_async_worker(void *arg) {
    jp_model_t *m = (jp_model_t *)arg;
    while (!jp_should_stop(m)) {
        jp_train_step(m, m->async_batch, m->async_lr, m->async_lam);
        if (m->async_sleep_us > 0) {
            struct timespec ts;
            ts.tv_sec  = m->async_sleep_us / 1000000;
            ts.tv_nsec = (long)(m->async_sleep_us % 1000000) * 1000L;
            nanosleep(&ts, NULL);
        }
    }
    return NULL;
}

JP_API int jp_start_async(jp_model_t *m, int batch_size, float lr, float sigreg_lambda, int sleep_us) {
    if (!m) return -1;
    pthread_mutex_lock(&m->ctrl_mu);
    if (m->async_running) {
        pthread_mutex_unlock(&m->ctrl_mu);
        return -1;
    }
    m->async_batch = batch_size;
    m->async_lr = lr;
    m->async_lam = sigreg_lambda;
    m->async_sleep_us = sleep_us;
    m->async_stop = 0;
    if (pthread_create(&m->thread, NULL, jp_async_worker, m) != 0) {
        pthread_mutex_unlock(&m->ctrl_mu);
        return -1;
    }
    m->async_running = 1;
    pthread_mutex_unlock(&m->ctrl_mu);
    return 0;
}

JP_API void jp_stop_async(jp_model_t *m) {
    if (!m) return;
    pthread_mutex_lock(&m->ctrl_mu);
    if (!m->async_running) {
        pthread_mutex_unlock(&m->ctrl_mu);
        return;
    }
    m->async_stop = 1;
    pthread_t th = m->thread;
    pthread_mutex_unlock(&m->ctrl_mu);

    pthread_join(th, NULL);

    pthread_mutex_lock(&m->ctrl_mu);
    m->async_running = 0;
    pthread_mutex_unlock(&m->ctrl_mu);
}

JP_API int jp_save(jp_model_t *m, const char *path) {
    if (!m || !path || !path[0]) return -1;
    size_t plen = strlen(path);
    char *tmp_path = (char *)malloc(plen + 16);
    if (!tmp_path) return -1;
    memcpy(tmp_path, path, plen);
    memcpy(tmp_path + plen, ".tmp", 5);

    FILE *f = fopen(tmp_path, "wb");
    if (!f) {
        free(tmp_path);
        return -1;
    }
    uint32_t hdr[6] = {
        JP_MAGIC, JP_VERSION,
        (uint32_t)m->obs_dim, (uint32_t)m->act_dim,
        (uint32_t)m->z_dim, (uint32_t)m->hid
    };
    int ok = (fwrite(hdr, sizeof(uint32_t), 6, f) == 6);
    pthread_mutex_lock(&m->w_mu);
    ok = ok && (fwrite(m->live.blob, sizeof(float), m->live.n_params, f) == m->live.n_params);
    pthread_mutex_unlock(&m->w_mu);
    if (ok && fflush(f) != 0) ok = 0;
    if (fclose(f) != 0) ok = 0;
    if (ok && rename(tmp_path, path) != 0) ok = 0;
    if (!ok) remove(tmp_path);
    free(tmp_path);
    return ok ? 0 : -1;
}

JP_API int jp_load(jp_model_t *m, const char *path) {
    if (!m || !path) return -1;
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    uint32_t hdr[6];
    if (fread(hdr, sizeof(uint32_t), 6, f) != 6 ||
        hdr[0] != JP_MAGIC || hdr[1] != JP_VERSION ||
        (int)hdr[2] != m->obs_dim || (int)hdr[3] != m->act_dim ||
        (int)hdr[4] != m->z_dim   || (int)hdr[5] != m->hid) {
        fclose(f);
        return -1;
    }
    float *tmp = (float *)malloc(m->live.n_params * sizeof(float));
    if (!tmp) { fclose(f); return -1; }
    int ok = (fread(tmp, sizeof(float), m->live.n_params, f) == m->live.n_params);
    fclose(f);
    if (ok && !jp_all_finite(tmp, (int)m->live.n_params)) ok = 0;
    if (ok) {
        pthread_mutex_lock(&m->train_mu);
        pthread_mutex_lock(&m->w_mu);
        memcpy(m->live.blob, tmp, m->live.n_params * sizeof(float));
        memcpy(m->train.blob, tmp, m->train.n_params * sizeof(float));
        memset(m->adam_m, 0, m->train.n_params * sizeof(float));
        memset(m->adam_v, 0, m->train.n_params * sizeof(float));
        m->adam_t = 0;
        pthread_mutex_unlock(&m->w_mu);
        pthread_mutex_unlock(&m->train_mu);
    }
    free(tmp);
    return ok ? 0 : -1;
}

#endif /* JEPAP_IMPLEMENTATION */
#endif /* JEPA_PREDICT_H */
