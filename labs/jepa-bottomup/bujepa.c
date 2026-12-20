#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define KN 17
#define MAXK 5
#define NCELL 16
#define MAXH 8

static const float KT[KN] = {-3.0f, -2.625f, -2.25f, -1.875f, -1.5f, -1.125f, -0.75f, -0.375f, 0.0f,
                             0.375f, 0.75f, 1.125f, 1.5f, 1.875f, 2.25f, 2.625f, 3.0f};
static const float KW[KN] = {0.00208106f, 0.01195559f, 0.02988062f, 0.06480279f, 0.12194923f, 0.19918075f,
                             0.28238451f, 0.34740038f, 0.37209480f, 0.34740038f, 0.28238451f, 0.19918075f,
                             0.12194923f, 0.06480279f, 0.02988062f, 0.01195559f, 0.00208106f};
static const float KPHI[KN] = {0.01110900f, 0.03188055f, 0.07955951f, 0.17242162f, 0.32465247f, 0.53109467f,
                               0.75483960f, 0.93210221f, 1.00000000f, 0.93210221f, 0.75483960f, 0.53109467f,
                               0.32465247f, 0.17242162f, 0.07955951f, 0.03188055f, 0.01110900f};

typedef struct { uint64_t s; } rng_t;

static uint64_t rnext(rng_t *r) {
    uint64_t z = (r->s += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}
static float runif(rng_t *r) { return (float)((rnext(r) >> 40) * (1.0 / 16777216.0)); }
static float rgauss(rng_t *r) {
    float u1 = runif(r);
    if (u1 < 1e-7f) u1 = 1e-7f;
    return sqrtf(-2.0f * logf(u1)) * cosf(6.28318530718f * runif(r));
}
static int rint_(rng_t *r, int n) { return (int)(rnext(r) % (uint64_t)n); }

typedef struct {
    int n;
    float *p, *g, *m, *v;
    long t;
} blob_t;

static int blob_alloc(blob_t *b, int n) {
    b->n = n;
    b->t = 0;
    b->p = calloc(n, sizeof(float));
    b->g = calloc(n, sizeof(float));
    b->m = calloc(n, sizeof(float));
    b->v = calloc(n, sizeof(float));
    return (b->p && b->g && b->m && b->v) ? 0 : -1;
}
static void blob_free(blob_t *b) { free(b->p); free(b->g); free(b->m); free(b->v); }

static float adam(blob_t *b, float lr, float clip) {
    double nn = 0;
    for (int i = 0; i < b->n; i++) nn += (double)b->g[i] * b->g[i];
    float gn = (float)sqrt(nn), sc = gn > clip ? clip / (gn + 1e-12f) : 1.0f;
    b->t++;
    float b1 = 0.9f, b2 = 0.999f;
    float c1 = 1.0f - powf(b1, (float)b->t), c2 = 1.0f - powf(b2, (float)b->t);
    for (int i = 0; i < b->n; i++) {
        float g = b->g[i] * sc;
        if (!isfinite(g)) g = 0.0f;
        b->m[i] = b1 * b->m[i] + (1 - b1) * g;
        b->v[i] = b2 * b->v[i] + (1 - b2) * g * g;
        b->p[i] -= lr * (b->m[i] / c1) / (sqrtf(b->v[i] / c2) + 1e-8f);
        b->g[i] = 0.0f;
    }
    return gn;
}

typedef struct {
    float pred_mse, persist_mse, shuffled_mse, disagree;
    float competence, action_gain, surprise, lp;
    float ema_pred, ema_persist, ema_shuffled, sigreg;
    double n_learned, n_rejected;
} bj_metrics_t;

typedef struct {
    int S, A, D, H, K, F, P, cap, ecap, stride;
    blob_t w, a;
    int oW1, ob1, oW2, ob2, oP1[MAXK], oc1[MAXK], oP2[MAXK], oc2[MAXK];
    int aL, ab, aW1, ab1, aW2;
    float *R, *c, *wr, *wv;
    float *rb, *eb;
    int rn, rpos, en, epos;
    double ema_pred, ema_pers, ema_shuf, ema_dis, ema_sur;
    float lp_fast[NCELL], lp_slow[NCELL];
    float last_sig;
    double n_learned, n_rejected;
    rng_t rng;
} bj_t;

static void enc_fwd(const bj_t *m, const float *W, const float *s, float *h, float *z) {
    int S = m->S, H = m->H, D = m->D;
    const float *W1 = W + m->oW1, *b1 = W + m->ob1, *W2 = W + m->oW2, *b2 = W + m->ob2;
    for (int j = 0; j < H; j++) {
        float acc = b1[j];
        const float *row = W1 + (size_t)j * S;
        for (int i = 0; i < S; i++) acc += row[i] * s[i];
        h[j] = tanhf(acc);
    }
    for (int k = 0; k < D; k++) {
        float acc = b2[k];
        const float *row = W2 + (size_t)k * H;
        for (int j = 0; j < H; j++) acc += row[j] * h[j];
        z[k] = acc;
    }
}

static void enc_bwd(const bj_t *m, const float *W, float *G, const float *s, const float *h, const float *dz) {
    int S = m->S, H = m->H, D = m->D;
    const float *W2 = W + m->oW2;
    float *gW1 = G + m->oW1, *gb1 = G + m->ob1, *gW2 = G + m->oW2, *gb2 = G + m->ob2;
    float dh[256];
    for (int j = 0; j < H; j++) dh[j] = 0.0f;
    for (int k = 0; k < D; k++) {
        float d = dz[k];
        gb2[k] += d;
        float *grow = gW2 + (size_t)k * H;
        const float *row = W2 + (size_t)k * H;
        for (int j = 0; j < H; j++) { grow[j] += d * h[j]; dh[j] += d * row[j]; }
    }
    for (int j = 0; j < H; j++) {
        float d = dh[j] * (1.0f - h[j] * h[j]);
        gb1[j] += d;
        float *grow = gW1 + (size_t)j * S;
        for (int i = 0; i < S; i++) grow[i] += d * s[i];
    }
}

static void pred_fwd(const bj_t *m, int k, const float *z, const float *a, float *g, float *out) {
    int D = m->D, A = m->A, H = m->H, X = D + A;
    const float *W = m->w.p;
    const float *P1 = W + m->oP1[k], *c1 = W + m->oc1[k], *P2 = W + m->oP2[k], *c2 = W + m->oc2[k];
    for (int j = 0; j < H; j++) {
        const float *row = P1 + (size_t)j * X;
        float acc = c1[j];
        for (int i = 0; i < D; i++) acc += row[i] * z[i];
        for (int i = 0; i < A; i++) acc += row[D + i] * a[i];
        g[j] = tanhf(acc);
    }
    for (int d = 0; d < D; d++) {
        const float *row = P2 + (size_t)d * H;
        float acc = c2[d];
        for (int j = 0; j < H; j++) acc += row[j] * g[j];
        out[d] = z[d] + acc;
    }
}

static void pred_bwd(const bj_t *m, int k, float *G, const float *z, const float *a, const float *g,
                     const float *dout, float *dz, float *da) {
    int D = m->D, A = m->A, H = m->H, X = D + A;
    const float *W = m->w.p;
    const float *P1 = W + m->oP1[k], *P2 = W + m->oP2[k];
    float dg[256], dx[256];
    for (int j = 0; j < H; j++) dg[j] = 0.0f;
    for (int i = 0; i < X; i++) dx[i] = 0.0f;
    for (int d = 0; d < D; d++) {
        const float *row = P2 + (size_t)d * H;
        float o = dout[d];
        if (G) {
            float *grow = G + m->oP2[k] + (size_t)d * H;
            G[m->oc2[k] + d] += o;
            for (int j = 0; j < H; j++) grow[j] += o * g[j];
        }
        for (int j = 0; j < H; j++) dg[j] += o * row[j];
    }
    for (int j = 0; j < H; j++) {
        float dp = dg[j] * (1.0f - g[j] * g[j]);
        const float *row = P1 + (size_t)j * X;
        if (G) {
            float *grow = G + m->oP1[k] + (size_t)j * X;
            G[m->oc1[k] + j] += dp;
            for (int i = 0; i < D; i++) grow[i] += dp * z[i];
            for (int i = 0; i < A; i++) grow[D + i] += dp * a[i];
        }
        for (int i = 0; i < X; i++) dx[i] += dp * row[i];
    }
    if (dz) for (int i = 0; i < D; i++) dz[i] += dout[i] + dx[i];
    if (da) for (int i = 0; i < A; i++) da[i] += dx[D + i];
}

static void feat(const bj_t *m, const float *z, float *phi) {
    int D = m->D, F = m->F;
    for (int i = 0; i < D; i++) phi[i] = z[i];
    for (int f = 0; f < F; f++) {
        float acc = m->c[f];
        const float *row = m->R + (size_t)f * D;
        for (int i = 0; i < D; i++) acc += row[i] * z[i];
        phi[D + f] = tanhf(acc);
    }
    phi[D + F] = 1.0f;
}

static float dotp(const float *a, const float *b, int n) {
    float s = 0.0f;
    for (int i = 0; i < n; i++) s += a[i] * b[i];
    return s;
}

static float rv_grad(const bj_t *m, const float *z, float gamma, float *dz) {
    int D = m->D, F = m->F, P = m->P;
    float phi[512];
    feat(m, z, phi);
    float q = 0.0f;
    for (int i = 0; i < P; i++) q += (m->wr[i] + gamma * m->wv[i]) * phi[i];
    if (dz) {
        for (int i = 0; i < D; i++) dz[i] = m->wr[i] + gamma * m->wv[i];
        for (int f = 0; f < F; f++) {
            float wf = (m->wr[D + f] + gamma * m->wv[D + f]) * (1.0f - phi[D + f] * phi[D + f]);
            const float *row = m->R + (size_t)f * D;
            for (int i = 0; i < D; i++) dz[i] += wf * row[i];
        }
    }
    return q;
}

static int cell_of(const bj_t *m, const float *z) {
    int c = 0;
    for (int i = 0; i < 4 && i < m->D; i++) c |= (z[i] > 0.0f) << i;
    return c;
}

static float lp_of(const bj_t *m, int c) {
    float s = m->lp_slow[c], f = m->lp_fast[c];
    if (s <= 1e-9f) return 1.0f;
    float v = (s - f) / s;
    if (v < 0.0f) v = 0.0f;
    if (v > 1.0f) v = 1.0f;
    return 0.1f + 0.9f * v;
}

bj_t *bj_create(int S, int A, int D, int H, int K, int F, int cap, int ecap, uint64_t seed) {
    if (K > MAXK || H > 256 || S + A > 256 || D + A > 256 || D + F + 1 > 512) return NULL;
    bj_t *m = calloc(1, sizeof(bj_t));
    m->S = S; m->A = A; m->D = D; m->H = H; m->K = K; m->F = F; m->P = D + F + 1;
    m->cap = cap; m->ecap = ecap; m->stride = 2 * S + A + 2;
    m->rng.s = seed * 0x2545F4914F6CDD1DULL + 77;
    int o = 0;
    m->oW1 = o; o += H * S; m->ob1 = o; o += H; m->oW2 = o; o += D * H; m->ob2 = o; o += D;
    for (int k = 0; k < K; k++) {
        m->oP1[k] = o; o += H * (D + A); m->oc1[k] = o; o += H; m->oP2[k] = o; o += D * H; m->oc2[k] = o; o += D;
    }
    blob_alloc(&m->w, o);
    int q = 0;
    m->aL = q; q += A * S; m->ab = q; q += A; m->aW1 = q; q += H * S; m->ab1 = q; q += H; m->aW2 = q; q += A * H;
    blob_alloc(&m->a, q);
    float *W = m->w.p;
    float se1 = sqrtf(2.0f / (S + H)), se2 = sqrtf(2.0f / (H + D)), sp1 = sqrtf(2.0f / (D + A + H));
    for (int i = 0; i < H * S; i++) W[m->oW1 + i] = rgauss(&m->rng) * se1;
    for (int i = 0; i < D * H; i++) W[m->oW2 + i] = rgauss(&m->rng) * se2;
    for (int k = 0; k < K; k++) {
        for (int i = 0; i < H * (D + A); i++) W[m->oP1[k] + i] = rgauss(&m->rng) * sp1;
        for (int i = 0; i < D * H; i++) W[m->oP2[k] + i] = rgauss(&m->rng) * 0.02f / sqrtf((float)H);
    }
    float *Ap = m->a.p;
    float sa1 = sqrtf(2.0f / (S + H));
    for (int i = 0; i < H * S; i++) Ap[m->aW1 + i] = rgauss(&m->rng) * sa1;
    for (int i = 0; i < A * H; i++) Ap[m->aW2 + i] = rgauss(&m->rng) * 0.01f;
    m->R = calloc((size_t)F * D, sizeof(float));
    m->c = calloc(F, sizeof(float));
    m->wr = calloc(m->P, sizeof(float));
    m->wv = calloc(m->P, sizeof(float));
    for (int i = 0; i < F * D; i++) m->R[i] = rgauss(&m->rng) / sqrtf((float)D);
    for (int f = 0; f < F; f++) m->c[f] = (runif(&m->rng) * 2.0f - 1.0f) * 1.5f;
    m->rb = calloc((size_t)cap * m->stride, sizeof(float));
    m->eb = calloc((size_t)ecap * m->stride, sizeof(float));
    return m;
}

void bj_destroy(bj_t *m) {
    if (!m) return;
    blob_free(&m->w); blob_free(&m->a);
    free(m->R); free(m->c); free(m->wr); free(m->wv); free(m->rb); free(m->eb);
    free(m);
}

void bj_encode(bj_t *m, const float *s, float *z) {
    float h[256];
    enc_fwd(m, m->w.p, s, h, z);
}

void bj_ensemble(bj_t *m, const float *s, const float *a, float *mean, float *var) {
    int D = m->D, K = m->K;
    float h[256], z[256], g[256], out[MAXK][256];
    enc_fwd(m, m->w.p, s, h, z);
    for (int k = 0; k < K; k++) pred_fwd(m, k, z, a, g, out[k]);
    for (int d = 0; d < D; d++) {
        float mu = 0.0f, v = 0.0f;
        for (int k = 0; k < K; k++) mu += out[k][d];
        mu /= K;
        for (int k = 0; k < K; k++) v += (out[k][d] - mu) * (out[k][d] - mu);
        mean[d] = mu;
        if (var) var[d] = v / K;
    }
}

static float *row_of(float *buf, int stride, int i) { return buf + (size_t)i * stride; }

static int finite_all(const float *x, int n) {
    for (int i = 0; i < n; i++) if (!isfinite(x[i])) return 0;
    return 1;
}

static void push(float *buf, int stride, int cap, int *pos, int *n, const float *s, const float *a,
                 const float *s2, float r, float done, int S, int A) {
    float *row = row_of(buf, stride, *pos);
    memcpy(row, s, S * sizeof(float));
    memcpy(row + S, a, A * sizeof(float));
    memcpy(row + S + A, s2, S * sizeof(float));
    row[2 * S + A] = r;
    row[2 * S + A + 1] = done;
    *pos = (*pos + 1) % cap;
    if (*n < cap) (*n)++;
}

bj_metrics_t bj_learn(bj_t *m, const float *s, const float *a, const float *s2, float r, float done, int valid) {
    bj_metrics_t o;
    memset(&o, 0, sizeof(o));
    int S = m->S, A = m->A, D = m->D, K = m->K;
    if (!valid || !finite_all(s, S) || !finite_all(a, A) || !finite_all(s2, S) || !isfinite(r)) {
        m->n_rejected += 1;
        o.n_rejected = m->n_rejected;
        o.n_learned = m->n_learned;
        return o;
    }
    float h[256], z[256], z2[256], g[256], out[MAXK][256], mu[256], mus[256];
    enc_fwd(m, m->w.p, s, h, z);
    enc_fwd(m, m->w.p, s2, h, z2);
    for (int k = 0; k < K; k++) pred_fwd(m, k, z, a, g, out[k]);
    float pe = 0, pp = 0, ps = 0, dis = 0;
    for (int d = 0; d < D; d++) {
        float x = 0, v = 0;
        for (int k = 0; k < K; k++) x += out[k][d];
        x /= K;
        for (int k = 0; k < K; k++) v += (out[k][d] - x) * (out[k][d] - x);
        mu[d] = x;
        dis += v / K;
        pe += (x - z2[d]) * (x - z2[d]);
        pp += (z[d] - z2[d]) * (z[d] - z2[d]);
    }
    if (m->rn > 0) {
        const float *ar = row_of(m->rb, m->stride, rint_(&m->rng, m->rn)) + S;
        for (int d = 0; d < D; d++) mus[d] = 0.0f;
        for (int k = 0; k < K; k++) {
            pred_fwd(m, k, z, ar, g, out[k]);
            for (int d = 0; d < D; d++) mus[d] += out[k][d] / K;
        }
        for (int d = 0; d < D; d++) ps += (mus[d] - z2[d]) * (mus[d] - z2[d]);
    } else {
        ps = pe;
    }
    pe /= D; pp /= D; ps /= D; dis /= D;
    double al = m->n_learned < 100 ? 1.0 / (m->n_learned + 1.0) : 0.01;
    m->ema_pred += al * (pe - m->ema_pred);
    m->ema_pers += al * (pp - m->ema_pers);
    m->ema_shuf += al * (ps - m->ema_shuf);
    m->ema_dis += al * (dis - m->ema_dis);
    int c = cell_of(m, z);
    if (m->lp_slow[c] <= 0.0f) { m->lp_slow[c] = pe; m->lp_fast[c] = pe; }
    m->lp_fast[c] += 0.05f * (pe - m->lp_fast[c]);
    m->lp_slow[c] += 0.005f * (pe - m->lp_slow[c]);
    o.pred_mse = pe; o.persist_mse = pp; o.shuffled_mse = ps; o.disagree = dis;
    o.ema_pred = (float)m->ema_pred; o.ema_persist = (float)m->ema_pers; o.ema_shuffled = (float)m->ema_shuf;
    o.competence = m->ema_pers > 1e-9 ? (float)(1.0 - m->ema_pred / m->ema_pers) : 0.0f;
    o.action_gain = m->ema_shuf > 1e-9 ? (float)(1.0 - m->ema_pred / m->ema_shuf) : 0.0f;
    o.surprise = m->ema_pred > 1e-9 ? (float)(pe / m->ema_pred) : 0.0f;
    o.lp = lp_of(m, c);
    o.sigreg = m->last_sig;
    push(m->rb, m->stride, m->cap, &m->rpos, &m->rn, s, a, s2, r, done, S, A);
    m->n_learned += 1;
    o.n_learned = m->n_learned;
    o.n_rejected = m->n_rejected;
    return o;
}

void bj_push_elite(bj_t *m, const float *s, const float *a, const float *s2, float r, float done) {
    if (!finite_all(s, m->S) || !finite_all(a, m->A) || !finite_all(s2, m->S)) return;
    push(m->eb, m->stride, m->ecap, &m->epos, &m->en, s, a, s2, r, done, m->S, m->A);
}

void bj_push_replay(bj_t *m, const float *s, const float *a, const float *s2, float r, float done) {
    if (!finite_all(s, m->S) || !finite_all(a, m->A) || !finite_all(s2, m->S) || !isfinite(r)) return;
    push(m->rb, m->stride, m->cap, &m->rpos, &m->rn, s, a, s2, r, done, m->S, m->A);
}

void bj_clear_elite(bj_t *m) { m->en = 0; m->epos = 0; }

float bj_train_world(bj_t *m, int B, float lr, float lam, int M, float *out_sig) {
    if (m->rn < B) return -1.0f;
    int S = m->S, A = m->A, D = m->D, K = m->K, H = m->H, N = 2 * B;
    float *hs = malloc(sizeof(float) * N * H), *zs = malloc(sizeof(float) * N * D);
    float *dzs = calloc((size_t)N * D, sizeof(float));
    int *idx = malloc(sizeof(int) * B);
    float *W = m->w.p, *G = m->w.g;
    for (int b = 0; b < B; b++) {
        idx[b] = rint_(&m->rng, m->rn);
        const float *row = row_of(m->rb, m->stride, idx[b]);
        enc_fwd(m, W, row, hs + (size_t)b * H, zs + (size_t)b * D);
        enc_fwd(m, W, row + S + A, hs + (size_t)(B + b) * H, zs + (size_t)(B + b) * D);
    }
    float lpred = 0.0f, g[256], out[256], dout[256];
    for (int b = 0; b < B; b++) {
        const float *row = row_of(m->rb, m->stride, idx[b]);
        const float *a = row + S;
        float *z = zs + (size_t)b * D, *z2 = zs + (size_t)(B + b) * D;
        for (int k = 0; k < K; k++) {
            if (K > 1 && runif(&m->rng) < 0.2f) continue;
            pred_fwd(m, k, z, a, g, out);
            float sc = 2.0f / (D * B * K);
            for (int d = 0; d < D; d++) {
                float e = out[d] - z2[d];
                lpred += e * e / (D * B * K);
                dout[d] = sc * e;
                dzs[(size_t)(B + b) * D + d] -= dout[d];
            }
            pred_bwd(m, k, G, z, a, g, dout, dzs + (size_t)b * D, NULL);
        }
    }
    float lsig = 0.0f;
    if (lam > 0.0f && M > 0) {
        float u[256];
        float *p = malloc(sizeof(float) * N), *dp = malloc(sizeof(float) * N);
        for (int mm = 0; mm < M; mm++) {
            float nn = 0.0f;
            for (int d = 0; d < D; d++) { u[d] = rgauss(&m->rng); nn += u[d] * u[d]; }
            nn = 1.0f / sqrtf(nn + 1e-12f);
            for (int d = 0; d < D; d++) u[d] *= nn;
            for (int n = 0; n < N; n++) { p[n] = dotp(zs + (size_t)n * D, u, D); dp[n] = 0.0f; }
            for (int j = 0; j < KN; j++) {
                float t = KT[j];
                double cs = 0, sn = 0;
                for (int n = 0; n < N; n++) { cs += cosf(t * p[n]); sn += sinf(t * p[n]); }
                float cm = (float)(cs / N), sm = (float)(sn / N);
                lsig += KW[j] * ((cm - KPHI[j]) * (cm - KPHI[j]) + sm * sm) / M;
                float a1 = 2.0f * KW[j] * (cm - KPHI[j]) / N, a2 = 2.0f * KW[j] * sm / N;
                for (int n = 0; n < N; n++) dp[n] += -a1 * t * sinf(t * p[n]) + a2 * t * cosf(t * p[n]);
            }
            for (int n = 0; n < N; n++) {
                float s_ = lam * dp[n] / M;
                for (int d = 0; d < D; d++) dzs[(size_t)n * D + d] += s_ * u[d];
            }
        }
        free(p); free(dp);
    }
    for (int b = 0; b < B; b++) {
        const float *row = row_of(m->rb, m->stride, idx[b]);
        enc_bwd(m, W, G, row, hs + (size_t)b * H, dzs + (size_t)b * D);
        enc_bwd(m, W, G, row + S + A, hs + (size_t)(B + b) * H, dzs + (size_t)(B + b) * D);
    }
    adam(&m->w, lr, 5.0f);
    m->last_sig = lsig;
    if (out_sig) *out_sig = lsig;
    free(hs); free(zs); free(dzs); free(idx);
    return lpred;
}

static int chol(float *Am, int P) {
    for (int j = 0; j < P; j++) {
        double s = Am[j * P + j];
        for (int k = 0; k < j; k++) s -= (double)Am[j * P + k] * Am[j * P + k];
        if (s <= 1e-12) return -1;
        float l = (float)sqrt(s);
        Am[j * P + j] = l;
        for (int i = j + 1; i < P; i++) {
            double t = Am[i * P + j];
            for (int k = 0; k < j; k++) t -= (double)Am[i * P + k] * Am[j * P + k];
            Am[i * P + j] = (float)(t / l);
        }
    }
    return 0;
}

static void chol_solve(const float *L, int P, const float *b, float *x) {
    float y[512];
    for (int i = 0; i < P; i++) {
        double s = b[i];
        for (int k = 0; k < i; k++) s -= (double)L[i * P + k] * y[k];
        y[i] = (float)(s / L[i * P + i]);
    }
    for (int i = P - 1; i >= 0; i--) {
        double s = y[i];
        for (int k = i + 1; k < P; k++) s -= (double)L[k * P + i] * x[k];
        x[i] = (float)(s / L[i * P + i]);
    }
}

float bj_fit_value(bj_t *m, int n, float gamma, float ridge, int iters, float *out_rfit) {
    if (m->rn < 64) return -1.0f;
    if (n > m->rn) n = m->rn;
    int S = m->S, A = m->A, D = m->D, P = m->P;
    float *Ph = malloc(sizeof(float) * n * P), *Ph2 = malloc(sizeof(float) * n * P);
    float *rr = malloc(sizeof(float) * n), *dd = malloc(sizeof(float) * n);
    float *Am = calloc((size_t)P * P, sizeof(float)), *A2 = calloc((size_t)P * P, sizeof(float));
    float h[256], z[256], rhs[512];
    for (int i = 0; i < n; i++) {
        const float *row = row_of(m->rb, m->stride, rint_(&m->rng, m->rn));
        enc_fwd(m, m->w.p, row, h, z);
        feat(m, z, Ph + (size_t)i * P);
        enc_fwd(m, m->w.p, row + S + A, h, z);
        feat(m, z, Ph2 + (size_t)i * P);
        rr[i] = row[2 * S + A];
        dd[i] = row[2 * S + A + 1];
    }
    for (int i = 0; i < n; i++) {
        const float *p = Ph + (size_t)i * P, *p2 = Ph2 + (size_t)i * P;
        for (int a = 0; a < P; a++) {
            float pa = p[a], qa = p2[a];
            for (int b = 0; b <= a; b++) { Am[a * P + b] += pa * p[b]; A2[a * P + b] += qa * p2[b]; }
        }
    }
    for (int a = 0; a < P; a++) {
        for (int b = 0; b < a; b++) { Am[b * P + a] = Am[a * P + b]; A2[b * P + a] = A2[a * P + b]; }
        Am[a * P + a] += ridge * n;
        A2[a * P + a] += ridge * n;
    }
    if (chol(Am, P) || chol(A2, P)) {
        free(Ph); free(Ph2); free(rr); free(dd); free(Am); free(A2);
        return -2.0f;
    }
    for (int a = 0; a < P; a++) {
        double s = 0;
        for (int i = 0; i < n; i++) s += Ph2[(size_t)i * P + a] * rr[i];
        rhs[a] = (float)s;
    }
    chol_solve(A2, P, rhs, m->wr);
    double rres = 0;
    for (int i = 0; i < n; i++) {
        float e = dotp(m->wr, Ph2 + (size_t)i * P, P) - rr[i];
        rres += e * e;
    }
    float *y = malloc(sizeof(float) * n);
    double vres = 0;
    for (int it = 0; it < iters; it++) {
        for (int i = 0; i < n; i++) y[i] = rr[i] + gamma * (1.0f - dd[i]) * dotp(m->wv, Ph2 + (size_t)i * P, P);
        for (int a = 0; a < P; a++) {
            double s = 0;
            for (int i = 0; i < n; i++) s += Ph[(size_t)i * P + a] * y[i];
            rhs[a] = (float)s;
        }
        chol_solve(Am, P, rhs, m->wv);
    }
    for (int i = 0; i < n; i++) {
        float e = dotp(m->wv, Ph + (size_t)i * P, P) - y[i];
        vres += e * e;
    }
    if (out_rfit) *out_rfit = (float)(rres / n);
    free(Ph); free(Ph2); free(rr); free(dd); free(Am); free(A2); free(y);
    return (float)(vres / n);
}

float bj_value(bj_t *m, const float *s) {
    float h[256], z[256], phi[512];
    enc_fwd(m, m->w.p, s, h, z);
    feat(m, z, phi);
    return dotp(m->wv, phi, m->P);
}

float bj_reward_hat(bj_t *m, const float *s) {
    float h[256], z[256], phi[512];
    enc_fwd(m, m->w.p, s, h, z);
    feat(m, z, phi);
    return dotp(m->wr, phi, m->P);
}

static void actor_fwd(const bj_t *m, const float *Ap, const float *s, float *h, float *a) {
    int S = m->S, A = m->A, H = m->H;
    for (int j = 0; j < H; j++) {
        const float *row = Ap + m->aW1 + (size_t)j * S;
        float acc = Ap[m->ab1 + j];
        for (int i = 0; i < S; i++) acc += row[i] * s[i];
        h[j] = tanhf(acc);
    }
    for (int k = 0; k < A; k++) {
        const float *L = Ap + m->aL + (size_t)k * S, *W2 = Ap + m->aW2 + (size_t)k * H;
        float acc = Ap[m->ab + k];
        for (int i = 0; i < S; i++) acc += L[i] * s[i];
        for (int j = 0; j < H; j++) acc += W2[j] * h[j];
        a[k] = tanhf(acc);
    }
}

static void actor_bwd(const bj_t *m, float *G, const float *s, const float *h, const float *a, const float *da) {
    int S = m->S, A = m->A, H = m->H;
    const float *Ap = m->a.p;
    float dh[256];
    for (int j = 0; j < H; j++) dh[j] = 0.0f;
    for (int k = 0; k < A; k++) {
        float d = da[k] * (1.0f - a[k] * a[k]);
        G[m->ab + k] += d;
        float *gL = G + m->aL + (size_t)k * S, *gW2 = G + m->aW2 + (size_t)k * H;
        const float *W2 = Ap + m->aW2 + (size_t)k * H;
        for (int i = 0; i < S; i++) gL[i] += d * s[i];
        for (int j = 0; j < H; j++) { gW2[j] += d * h[j]; dh[j] += d * W2[j]; }
    }
    for (int j = 0; j < H; j++) {
        float d = dh[j] * (1.0f - h[j] * h[j]);
        G[m->ab1 + j] += d;
        float *g = G + m->aW1 + (size_t)j * S;
        for (int i = 0; i < S; i++) g[i] += d * s[i];
    }
}

void bj_act(bj_t *m, const float *s, float *a) {
    float h[256];
    actor_fwd(m, m->a.p, s, h, a);
}

int bj_actor_size(bj_t *m) { return m->a.n; }
void bj_get_actor(bj_t *m, float *out) { memcpy(out, m->a.p, sizeof(float) * m->a.n); }
void bj_set_actor(bj_t *m, const float *in) { memcpy(m->a.p, in, sizeof(float) * m->a.n); }
int bj_world_size(bj_t *m) { return m->w.n; }
void bj_get_world(bj_t *m, float *out) { memcpy(out, m->w.p, sizeof(float) * m->w.n); }
void bj_set_world(bj_t *m, const float *in) { memcpy(m->w.p, in, sizeof(float) * m->w.n); }
int bj_counts(bj_t *m, int *out) { out[0] = m->rn; out[1] = m->en; return 0; }

static float qens(const bj_t *m, const float *z, const float *a, float gamma, float beta, float *da) {
    int K = m->K, D = m->D, A = m->A;
    float g[MAXK][256], out[MAXK][256], dq[256], qk[MAXK], dak[MAXK][256];
    float mu = 0.0f;
    for (int k = 0; k < K; k++) {
        pred_fwd(m, k, z, a, g[k], out[k]);
        qk[k] = rv_grad(m, out[k], gamma, da ? dq : NULL);
        mu += qk[k] / K;
        if (da) {
            for (int i = 0; i < A; i++) dak[k][i] = 0.0f;
            pred_bwd(m, k, NULL, z, a, g[k], dq, NULL, dak[k]);
        }
    }
    float var = 0.0f;
    for (int k = 0; k < K; k++) var += (qk[k] - mu) * (qk[k] - mu) / K;
    float sd = sqrtf(var + 1e-12f);
    if (da) {
        for (int i = 0; i < A; i++) da[i] = 0.0f;
        for (int k = 0; k < K; k++) {
            float wk = 1.0f / K - beta * (qk[k] - mu) / (K * sd + 1e-6f);
            for (int i = 0; i < A; i++) da[i] += wk * dak[k][i];
        }
    }
    (void)D;
    return mu - beta * sd;
}

float bj_train_actor(bj_t *m, int B, float lr, float gamma, float beta, float qw, float bcw, float elite_frac,
                     float *out_q) {
    if (m->rn < B) return -1.0f;
    int S = m->S, A = m->A, D = m->D, H = m->H;
    float *G = m->a.g;
    float *hs = malloc(sizeof(float) * B * H), *as = malloc(sizeof(float) * B * A);
    float *qs = malloc(sizeof(float) * B), *das = malloc(sizeof(float) * B * A), *adv = malloc(sizeof(float) * B);
    const float **rows = malloc(sizeof(float *) * B);
    int *is_el = malloc(sizeof(int) * B);
    float he[256], z[256], z2[256], phi[512];
    double qabs = 0, am = 0, as2 = 0;
    for (int b = 0; b < B; b++) {
        int el = m->en > 0 && runif(&m->rng) < elite_frac;
        is_el[b] = el;
        rows[b] = el ? row_of(m->eb, m->stride, rint_(&m->rng, m->en)) : row_of(m->rb, m->stride, rint_(&m->rng, m->rn));
        const float *s = rows[b];
        actor_fwd(m, m->a.p, s, hs + (size_t)b * H, as + (size_t)b * A);
        enc_fwd(m, m->w.p, s, he, z);
        qs[b] = qens(m, z, as + (size_t)b * A, gamma, beta, das + (size_t)b * A);
        qabs += fabsf(qs[b]);
        feat(m, z, phi);
        float v = dotp(m->wv, phi, m->P);
        enc_fwd(m, m->w.p, s + S + A, he, z2);
        feat(m, z2, phi);
        float v2 = dotp(m->wv, phi, m->P);
        adv[b] = s[2 * S + A] + gamma * (1.0f - s[2 * S + A + 1]) * v2 - v;
        am += adv[b] / B;
        as2 += (double)adv[b] * adv[b] / B;
    }
    float asd = sqrtf(fmaxf((float)(as2 - am * am), 1e-12f));
    float lam = qw / (float)(qabs / B + 1e-3);
    float loss = 0.0f, da[256];
    double qm = 0;
    for (int b = 0; b < B; b++) {
        const float *s = rows[b], *ad = s + S;
        float *a = as + (size_t)b * A;
        float wz = (adv[b] - (float)am) / asd;
        if (wz > 3.0f) wz = 3.0f;
        if (wz < -3.0f) wz = -3.0f;
        float w = is_el[b] ? 1.0f : expf(wz) / 20.0f;
        for (int i = 0; i < A; i++) {
            float e = a[i] - ad[i];
            loss += bcw * w * e * e / (A * B);
            da[i] = (-lam * das[(size_t)b * A + i] + bcw * w * 2.0f * e / A) / B;
        }
        loss -= lam * qs[b] / B;
        qm += qs[b] / B;
        actor_bwd(m, G, s, hs + (size_t)b * H, a, da);
    }
    adam(&m->a, lr, 1.0f);
    if (out_q) *out_q = (float)qm;
    free(hs); free(as); free(qs); free(das); free(adv); free(rows); free(is_el);
    (void)D;
    return loss;
}

float bj_plan(bj_t *m, const float *s, const float *prior, float *a_out, int Hh, int N, int iters, float gamma,
              float beta, float eta, const float *goal, float goal_w, float sigma0, float *info) {
    int A = m->A, D = m->D, K = m->K;
    if (Hh > MAXH) Hh = MAXH;
    float h[256], z0[256];
    enc_fwd(m, m->w.p, s, h, z0);
    int L = Hh * A;
    float *mean = malloc(sizeof(float) * L), *sd = malloc(sizeof(float) * L);
    float *seqs = malloc(sizeof(float) * N * L), *score = malloc(sizeof(float) * N);
    float *aux = malloc(sizeof(float) * N * 3);
    int *ord = malloc(sizeof(int) * N);
    for (int t = 0; t < Hh; t++)
        for (int i = 0; i < A; i++) { mean[t * A + i] = prior[i]; sd[t * A + i] = sigma0; }
    int ne = N / 6 < 2 ? 2 : N / 6;
    float best_score = -1e30f, zk[MAXK][256], g[256], out[256], phi[512];
    for (int it = 0; it < iters; it++) {
        for (int n = 0; n < N; n++) {
            float *q = seqs + (size_t)n * L;
            for (int j = 0; j < L; j++) {
                float v = mean[j] + (n == 0 ? 0.0f : sd[j] * rgauss(&m->rng));
                q[j] = v > 1.0f ? 1.0f : (v < -1.0f ? -1.0f : v);
            }
            float Rk[MAXK], bonus = 0.0f, disg = 0.0f;
            for (int k = 0; k < K; k++) { memcpy(zk[k], z0, sizeof(float) * D); Rk[k] = 0.0f; }
            float disc = 1.0f;
            for (int t = 0; t < Hh; t++) {
                const float *a = q + t * A;
                for (int k = 0; k < K; k++) {
                    pred_fwd(m, k, zk[k], a, g, out);
                    memcpy(zk[k], out, sizeof(float) * D);
                    feat(m, zk[k], phi);
                    Rk[k] += disc * dotp(m->wr, phi, m->P);
                }
                float dis = 0.0f, zm[256];
                for (int d = 0; d < D; d++) {
                    float mu = 0.0f, v = 0.0f;
                    for (int k = 0; k < K; k++) mu += zk[k][d] / K;
                    for (int k = 0; k < K; k++) v += (zk[k][d] - mu) * (zk[k][d] - mu) / K;
                    zm[d] = mu;
                    dis += v / D;
                }
                disg += disc * dis;
                bonus += disc * dis * lp_of(m, cell_of(m, zm));
                disc *= gamma;
            }
            float mu = 0.0f, var = 0.0f, gd = 0.0f;
            for (int k = 0; k < K; k++) {
                feat(m, zk[k], phi);
                Rk[k] += disc * dotp(m->wv, phi, m->P);
                mu += Rk[k] / K;
            }
            for (int k = 0; k < K; k++) var += (Rk[k] - mu) * (Rk[k] - mu) / K;
            if (goal && goal_w > 0.0f) {
                for (int d = 0; d < D; d++) {
                    float zm = 0.0f;
                    for (int k = 0; k < K; k++) zm += zk[k][d] / K;
                    gd += (zm - goal[d]) * (zm - goal[d]) / D;
                }
            }
            float sdv = sqrtf(var);
            score[n] = mu - beta * sdv + eta * bonus - goal_w * gd;
            aux[n * 3 + 0] = mu;
            aux[n * 3 + 1] = sdv;
            aux[n * 3 + 2] = disg;
            ord[n] = n;
        }
        for (int i = 0; i < ne; i++) {
            int bi = i;
            for (int j = i + 1; j < N; j++) if (score[ord[j]] > score[ord[bi]]) bi = j;
            int t = ord[i]; ord[i] = ord[bi]; ord[bi] = t;
        }
        for (int j = 0; j < L; j++) {
            float mu = 0.0f, v = 0.0f;
            for (int e = 0; e < ne; e++) mu += seqs[(size_t)ord[e] * L + j] / ne;
            for (int e = 0; e < ne; e++) { float d = seqs[(size_t)ord[e] * L + j] - mu; v += d * d / ne; }
            mean[j] = mu;
            sd[j] = sqrtf(v) + 0.02f;
        }
        if (score[ord[0]] > best_score) {
            best_score = score[ord[0]];
            if (info) { info[0] = aux[ord[0] * 3]; info[1] = aux[ord[0] * 3 + 1]; info[2] = aux[ord[0] * 3 + 2]; info[3] = score[0]; }
        }
    }
    for (int i = 0; i < A; i++) a_out[i] = mean[i];
    free(mean); free(sd); free(seqs); free(score); free(aux); free(ord);
    return best_score;
}
