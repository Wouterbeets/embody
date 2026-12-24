/* eye_net.c — keypoint U-Net on the head panel of the RETA retina, on its own thread.
 * gcc -O3 -march=x86-64-v3 -ffast-math -fno-finite-math-only -shared -fPIC -pthread eye_net.c -o libeye_net.so -lm
 * The 500 Hz loop only calls eye_get(), which never blocks. One handle, joinable, checksummed weights. */
#include <fcntl.h>
#include <immintrin.h>
#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { IW = 320, IH = 240, GW = 80, GH = 60, NL = 15, MAXK = 48, REC = 9, HDR = 64 };
#define BUSY (1ull << 63)
typedef float v8 __attribute__((vector_size(32)));
typedef float v8u __attribute__((vector_size(32), aligned(4)));

typedef struct { int in, out, k, stride; float *w, *b; } layer; /* w: [block of 8 out][ky][kx][in][8] */

typedef struct {
    layer l[NL];
    int nc, oc;
    float *buf[8];
    const uint8_t *mm; size_t mlen;
    pthread_t th; atomic_int stop; int running;
    pthread_mutex_t mu;
    int n; float rec[MAXK * REC]; uint8_t own[GW * GH]; uint64_t seq; float ms;
} eye;

static void *amem(size_t n) { void *p = NULL; return posix_memalign(&p, 64, n + 64) ? NULL : memset(p, 0, n + 64); }

static uint32_t crc32_(const uint8_t *p, size_t n) {
    uint32_t c = ~0u;
    while (n--) { c ^= *p++; for (int i = 0; i < 8; i++) c = (c >> 1) ^ (0xEDB88320u & -(c & 1)); }
    return ~c;
}

/* NB output blocks of 8 channels at once: x is padded-free, borders clamp the kernel (zero padding) */
#define KERNEL(NB)                                                                                     \
static void ker##NB(const float *x, int xs, int ci, const float *w, size_t ws, int y0, int y1, int x0, \
                    int x1, const float *b, float *o, int act) {                                       \
    v8 a[NB]; for (int j = 0; j < NB; j++) a[j] = *(const v8u *)(b + 8 * j);                            \
    for (int y = y0; y < y1; y++) for (int q = x0; q < x1; q++) {                                      \
        const float *s = x + ((ptrdiff_t)y * xs + q) * ci, *k = w + (size_t)(y * 3 + q) * ci * 8;      \
        for (int c = 0; c < ci; c++) { float f = s[c];                                                 \
            for (int j = 0; j < NB; j++) a[j] += *(const v8u *)(k + ws * j + 8 * c) * f; } }            \
    for (int j = 0; j < NB; j++) { if (act) a[j] = (v8)_mm256_max_ps((__m256)a[j], (__m256)(a[j] * .1f)); *(v8u *)(o + 8 * j) = a[j]; } }
KERNEL(1) KERNEL(2) KERNEL(3) KERNEL(4) KERNEL(5) KERNEL(6)

static void conv(const layer *l, const float *x, int h, int w, float *o, int act) {
    int s = l->stride, H = h / s, W = w / s, B = (l->out + 7) / 8, r = l->k / 2;
    size_t ws = (size_t)l->k * l->k * l->in * 8;
    for (int y = 0; y < H; y++) for (int b = 0; b < B;) {
        int nb = B - b >= 6 ? 6 : B - b;
        for (int q = 0; q < W; q++) {
            int cy = y * s, cx = q * s; float *d = o + ((size_t)y * W + q) * B * 8 + 8 * b;
            const float *in = x + ((size_t)cy * w + cx) * l->in - (ptrdiff_t)(r * w + r) * l->in, *kw = l->w + ws * b, *kb = l->b + 8 * b;
            int y0 = cy < r ? r - cy : 0, x0 = cx < r ? r - cx : 0, y1 = cy + r >= h ? r + h - cy : l->k, x1 = cx + r >= w ? r + w - cx : l->k;
#define GO(N) case N: ker##N(in, w, l->in, kw, ws, y0, y1, x0, x1, kb, d, act); break;
            switch (nb) { GO(1) GO(2) GO(3) GO(4) GO(5) GO(6) }
        }
        b += nb;
    }
}

static void up_add(float *a, const float *s, int h, int w, int c) { /* a (h,w) += nearest2x(s) */
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        float *d = a + ((size_t)y * w + x) * c; const float *q = s + ((size_t)(y / 2) * (w / 2) + x / 2) * c;
        for (int k = 0; k < c; k++) d[k] += q[k]; }
}
static void add(float *a, const float *b, size_t n) { for (size_t i = 0; i < n; i++) a[i] += b[i]; }

/* rgb: 240 rows with `pitch` bytes between rows; returns 60x80x24 (oc rounded up to a multiple of 8) */
static const float *infer(eye *e, const uint8_t *rgb, size_t pitch) {
    float **t = e->buf, *in = t[0]; const layer *l = e->l;
    for (int y = 0; y < IH; y++) for (int i = 0; i < IW * 3; i++) in[(size_t)y * IW * 3 + i] = rgb[y * pitch + i] * (4.f / 255) - 1.8f;
    conv(l, in, 240, 320, t[1], 1); conv(l + 1, t[1], 120, 160, t[6], 1); conv(l + 2, t[6], 60, 80, t[2], 1);
    conv(l + 3, t[2], 60, 80, t[6], 1); conv(l + 4, t[6], 30, 40, t[3], 1);
    conv(l + 5, t[3], 30, 40, t[4], 1);
    size_t n = 15 * 20 * (size_t)l[5].out;
    conv(l + 6, t[4], 15, 20, t[6], 1); conv(l + 7, t[6], 15, 20, t[7], 1); add(t[4], t[7], n);
    conv(l + 8, t[4], 15, 20, t[6], 1); conv(l + 9, t[6], 15, 20, t[7], 1); add(t[4], t[7], n);
    conv(l + 10, t[4], 15, 20, t[6], 1); up_add(t[3], t[6], 30, 40, l[10].out); conv(l + 11, t[3], 30, 40, t[7], 1);
    conv(l + 12, t[7], 30, 40, t[6], 1); up_add(t[2], t[6], 60, 80, l[12].out); conv(l + 13, t[2], 60, 80, t[7], 1);
    conv(l + 14, t[7], 60, 80, t[5], 0);
    return t[5];
}

static int peaks(eye *e, const float *o, float thr, float *rec, uint8_t *own) {
    int S = (e->oc + 7) / 8 * 8, nc = e->nc, n = 0; float lt = logf(thr / (1 - thr));
    for (int i = 0; i < GW * GH; i++) own[i] = o[(size_t)i * S + nc + 6] > 0;
    for (int y = 0; y < GH; y++) for (int x = 0; x < GW; x++) for (int c = 0; c < nc; c++) {
        const float *p = o + ((size_t)y * GW + x) * S; float v = p[c]; if (!(v > lt)) continue;
        int ok = 1;
        for (int j = -1; j <= 1 && ok; j++) for (int i = -1; i <= 1; i++) {
            int Y = y + j, X = x + i; if ((!i && !j) || Y < 0 || X < 0 || Y >= GH || X >= GW) continue;
            float q = o[((size_t)Y * GW + X) * S + c]; if (q > v || (q == v && (j < 0 || (!j && i < 0)))) { ok = 0; break; } }
        if (!ok) continue;
        float sc = 1 / (1 + expf(-v)); int at = n;                     /* insertion sort, best first */
        while (at > 0 && rec[(at - 1) * REC + 1] < sc) at--;
        if (at >= MAXK) continue;
        int last = n < MAXK ? n++ : MAXK - 1;
        memmove(rec + (at + 1) * REC, rec + at * REC, sizeof(float) * REC * (size_t)(last - at));
        const float *r = p + nc; float lz = r[2] < -3 ? -3 : r[2] > 2 ? 2 : r[2];
        float z[REC] = {(float)c, sc, (x + .5f + r[0]) * 4, (y + .5f + r[1]) * 4, expf(lz), r[3], r[4], r[5], own[y * GW + x]};
        memcpy(rec + at * REC, z, sizeof z);
    }
    return n;
}

static uint64_t seq_at(const eye *e) { return atomic_load_explicit((_Atomic uint64_t *)(uintptr_t)(e->mm + 8), memory_order_acquire); }

static void *work(void *arg) {
    eye *e = arg; uint64_t last = 0; float rec[MAXK * REC]; uint8_t own[GW * GH], *img = malloc(IW * IH * 3);
    while (img && !atomic_load(&e->stop)) {
        uint64_t s = seq_at(e); uint32_t w; memcpy(&w, e->mm + 16, 4);
        if (s == last || (s & BUSY) || !s || w < IW || HDR + (size_t)w * IH * 3 > e->mlen) { struct timespec z = {0, 1000000}; nanosleep(&z, NULL); continue; }
        for (int y = 0; y < IH; y++) memcpy(img + y * IW * 3, e->mm + HDR + (size_t)y * w * 3, IW * 3);
        atomic_thread_fence(memory_order_acquire);
        if (seq_at(e) != s) continue;
        struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
        int n = peaks(e, infer(e, img, IW * 3), .30f, rec, own);
        clock_gettime(CLOCK_MONOTONIC, &b);
        pthread_mutex_lock(&e->mu);
        e->n = n; memcpy(e->rec, rec, sizeof rec); memcpy(e->own, own, sizeof own); e->seq = s; last = s;
        e->ms = (b.tv_sec - a.tv_sec) * 1e3f + (b.tv_nsec - a.tv_nsec) * 1e-6f;
        pthread_mutex_unlock(&e->mu);
    }
    free(img); return NULL;
}

void eye_destroy(eye *e) {
    if (!e) return;
    if (e->running) { atomic_store(&e->stop, 1); pthread_join(e->th, NULL); }
    if (e->mm) munmap((void *)(uintptr_t)e->mm, e->mlen);
    for (int i = 0; i < NL; i++) { free(e->l[i].w); free(e->l[i].b); }
    for (int i = 0; i < 8; i++) free(e->buf[i]);
    pthread_mutex_destroy(&e->mu); free(e);
}

/* retina may be NULL: then only eye_run() on caller-provided frames works */
eye *eye_create(const char *weights, const char *retina) {
    eye *e = calloc(1, sizeof *e); if (!e) return NULL;
    pthread_mutex_init(&e->mu, NULL);
    FILE *f = fopen(weights, "rb"); uint32_t h[16]; uint8_t *raw = NULL;
    if (!f) goto bad;
    if (fread(h, 4, 16, f) != 16 || h[0] != 0x4E455945 || h[1] != 1 || h[3] != h[2] + 7) goto bad;
    int W0 = h[4], W1 = h[5], W2 = h[6], W3 = h[7]; e->nc = h[2]; e->oc = h[3];
    int spec[NL][4] = {{3, W0, 3, 2}, {W0, W1, 3, 2}, {W1, W1, 3, 1}, {W1, W2, 3, 2}, {W2, W2, 3, 1}, {W2, W3, 3, 2}, {W3, W3, 3, 1}, {W3, W3, 3, 1},
        {W3, W3, 3, 1}, {W3, W3, 3, 1}, {W3, W2, 3, 1}, {W2, W2, 3, 1}, {W2, W1, 3, 1}, {W1, W1, 3, 1}, {W1, e->oc, 1, 1}};
    size_t need = 0;
    for (int i = 0; i < NL; i++) { if (i < 14 && (spec[i][1] & 7 || spec[i][1] <= 0 || spec[i][1] > 512)) goto bad; need += 4 * (size_t)spec[i][1] * (spec[i][2] * spec[i][2] * spec[i][0] + 1); }
    raw = malloc(need);
    if (h[8] != need || !raw || fread(raw, 1, need, f) != need || crc32_(raw, need) != h[9]) goto bad;
    const float *p = (const float *)raw;
    for (int i = 0; i < NL; i++) {
        layer *l = e->l + i; l->in = spec[i][0]; l->out = spec[i][1]; l->k = spec[i][2]; l->stride = spec[i][3];
        int B = (l->out + 7) / 8, kk = l->k * l->k; l->w = amem(4 * (size_t)B * 8 * kk * l->in); l->b = amem(4 * (size_t)B * 8); if (!l->w || !l->b) goto bad;
        for (int k = 0; k < kk; k++) for (int c = 0; c < l->in; c++) for (int o = 0; o < l->out; o++) l->w[((size_t)(o / 8) * kk * l->in + (size_t)k * l->in + c) * 8 + o % 8] = *p++;
        for (int o = 0; o < l->out; o++) l->b[o] = *p++;
    }
    size_t sz[8] = {IW * IH * 3, 120 * 160 * W0, 60 * 80 * W1, 30 * 40 * W2, 15 * 20 * W3, 60 * 80 * ((e->oc + 7) / 8 * 8), 60 * 80 * W1, 60 * 80 * W1};
    size_t scratch = 30 * 40 * (size_t)W2 > sz[6] ? 30 * 40 * (size_t)W2 : sz[6]; sz[6] = sz[7] = scratch;
    for (int i = 0; i < 8; i++) if (!(e->buf[i] = amem(4 * sz[i]))) goto bad;
    free(raw); raw = NULL; fclose(f); f = NULL;
    if (retina) {
        int fd = open(retina, O_RDONLY); struct stat st; if (fd < 0) goto bad;
        if (fstat(fd, &st) || st.st_size < HDR + IW * IH * 3) { close(fd); goto bad; }
        void *m = mmap(NULL, st.st_size, PROT_READ, MAP_SHARED, fd, 0); close(fd); if (m == MAP_FAILED) goto bad;
        e->mm = m; e->mlen = st.st_size; uint32_t mg; memcpy(&mg, e->mm, 4); if (mg != 0x41544552) goto bad;
        if (pthread_create(&e->th, NULL, work, e)) goto bad;
        e->running = 1;
    }
    return e;
bad:
    if (f) fclose(f);
    free(raw); eye_destroy(e); return NULL;
}

/* newest result if newer than `after`: returns seq (0 = nothing new / busy). rec: MAXK*9 floats, own: 4800 bytes */
uint64_t eye_get(eye *e, uint64_t after, int *n, float *rec, uint8_t *own, float *ms) {
    if (pthread_mutex_trylock(&e->mu)) return 0;
    uint64_t s = e->seq == after ? 0 : e->seq;
    if (s) { *n = e->n; *ms = e->ms; memcpy(rec, e->rec, sizeof e->rec); memcpy(own, e->own, sizeof e->own); }
    pthread_mutex_unlock(&e->mu); return s;
}

/* synchronous path for tests: raw=1 copies the 60x80x24 map into out, else peaks into out */
int eye_run(eye *e, const uint8_t *rgb, int pitch, float *out, uint8_t *own, int raw) {
    const float *o = infer(e, rgb, pitch); int S = (e->oc + 7) / 8 * 8;
    if (raw) { memcpy(out, o, sizeof(float) * GW * GH * S); return S; }
    return peaks(e, o, .30f, out, own);
}
