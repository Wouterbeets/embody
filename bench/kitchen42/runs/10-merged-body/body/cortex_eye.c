/* Visual cortex: keypoints of kitchen fixtures from the 10 Hz head camera (left 320x240 panel of the retina).
 * gcc -O3 -march=x86-64-v3 -ffast-math -shared -fPIC -pthread -o libcortex_eye.so cortex_eye.c -lm
 * A small residual U-Net (weights: cortex_net.bin, trained on rendered frames of ~56 random kitchens) runs in its OWN thread,
 * so the 500 Hz body only copies the newest result. Per peak: class, score, pixel, depth, outward normal in the camera frame,
 * and how much the own body covers that spot; besides, the seen outline of the own hands and arms at a quarter of the resolution. */
#include <fcntl.h>
#include <immintrin.h>
#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#define W 960
#define H 240
#define PW 320
#define HDR 64
#define NC 12      /* 10 fixture parts, own left palm, own right palm */
#define OC 24      /* NC heat maps, 6 regressions, 2 covers (own hands, own arms), 4 spare */
#define MAXK 64
#define NF 9
enum { CONV, RES, UP, LIN };
/* kind, source, k, stride, ci, co, skip source (UP); tensor i is the output of layer i, -1 the image */
static const int NET[15][7] = {
    {CONV, -1, 5, 2, 3, 16, 0}, {CONV, 0, 3, 2, 16, 32, 0}, {RES, 1, 3, 1, 32, 32, 0}, {CONV, 2, 3, 2, 32, 64, 0}, {RES, 3, 3, 1, 64, 64, 0},
    {RES, 4, 3, 1, 64, 64, 0},  {CONV, 5, 3, 2, 64, 96, 0}, {RES, 6, 3, 1, 96, 96, 0}, {RES, 7, 3, 1, 96, 96, 0}, {UP, 8, 1, 1, 96, 64, 5},
    {RES, 9, 3, 1, 64, 64, 0},  {UP, 10, 1, 1, 64, 32, 2},  {CONV, 11, 3, 1, 32, 48, 0}, {RES, 12, 3, 1, 48, 48, 0}, {LIN, 13, 1, 1, 48, OC, 0}};
static const uint8_t *mm = 0;
static float *wt[15], *bi[15], *T[15], *tmp, *inp;
static int th[15], tw[15];
static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
#define GH 60
#define GW 80
static float out[MAXK * NF];
static uint8_t cov[GH * GW];
static int nout = 0;
static uint64_t oseq = 0;
static double ot = 0, oms = 0;

static float *alloc(size_t n) { void *p = 0; if (posix_memalign(&p, 64, n * 4 + 64)) return 0; memset(p, 0, n * 4 + 64); return p; }

/* NHWC convolution; weights [k][k][ci][co] so the inner loop runs over output channels (multiples of 16) */
static void conv(const float *x, int h, int w, int ci, const float *W_, const float *b, int k, int s, int co, float *y, int ho, int wo) {
    int p = k / 2;
    for (int r = 0; r < ho; r++) for (int c = 0; c < wo; c++) {
        __m256 a[12];
        int n = co / 8;
        for (int q = 0; q < n; q++) a[q] = _mm256_loadu_ps(b + 8 * q);
        for (int i = 0; i < k; i++) {
            int yi = r * s + i - p;
            if (yi < 0 || yi >= h) continue;
            for (int j = 0; j < k; j++) {
                int xi = c * s + j - p;
                if (xi < 0 || xi >= w) continue;
                const float *xp = x + ((size_t)yi * w + xi) * ci, *wp = W_ + (size_t)(i * k + j) * ci * co;
                for (int m = 0; m < ci; m++, wp += co) {
                    __m256 v = _mm256_broadcast_ss(xp + m);
                    for (int q = 0; q < n; q++) a[q] = _mm256_fmadd_ps(v, _mm256_loadu_ps(wp + 8 * q), a[q]);
                }
            }
        }
        for (int q = 0; q < n; q++) _mm256_storeu_ps(y + ((size_t)r * wo + c) * co + 8 * q, a[q]);
    }
}
static const float *infer(void) {
    for (int l = 0; l < 15; l++) {
        const int *n = NET[l], src = n[1], co = n[5];
        const float *x = src < 0 ? inp : T[src];
        int h = src < 0 ? H : th[src], w = src < 0 ? PW : tw[src], ho = (h + n[3] - 1) / n[3], wo = (w + n[3] - 1) / n[3];
        float *y = n[0] == UP ? tmp : T[l];
        conv(x, h, w, n[4], wt[l], bi[l], n[2], n[3], co, y, ho, wo);
        size_t N = (size_t)ho * wo * co;
        if (n[0] == CONV || n[0] == RES) for (size_t i = 0; i < N; i++) y[i] = y[i] > 0 ? y[i] : .1f * y[i];
        if (n[0] == RES) for (size_t i = 0; i < N; i++) y[i] += x[i];
        if (n[0] == UP) {
            const float *sk = T[n[6]];
            for (int r = 0; r < 2 * ho; r++) for (int c = 0; c < 2 * wo; c++) {
                float *d = T[l] + ((size_t)r * 2 * wo + c) * co; const float *a = tmp + ((size_t)(r / 2) * wo + c / 2) * co, *b = sk + ((size_t)r * 2 * wo + c) * co;
                for (int q = 0; q < co; q++) d[q] = a[q] + b[q];
            }
        }
    }
    return T[14];
}
static float sig(float v) { return 1 / (1 + expf(-v)); }
static float own(const float *p) { return 1 - (1 - sig(p[NC + 6])) * (1 - sig(p[NC + 7])); }
static int peaks(const float *o, float thr, float *r) {
    int n = 0, h = th[14], w = tw[14];
    float lt = logf(thr / (1 - thr));
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) for (int c = 0; c < NC; c++) {
        const float *p = o + ((size_t)y * w + x) * OC; float v = p[c];
        if (v < lt || n >= MAXK) continue;
        int top = 1;
        for (int i = -1; i <= 1 && top; i++) for (int j = -1; j <= 1; j++) {
            int a = y + i, b = x + j;
            if ((i || j) && a >= 0 && b >= 0 && a < h && b < w) { float q = o[((size_t)a * w + b) * OC + c]; if (q > v || (q == v && (i < 0 || (i == 0 && j < 0)))) { top = 0; break; } }
        }
        if (!top) continue;
        float *e = r + NF * n++;
        e[0] = c; p += NC; e[1] = sig(v); e[2] = 4 * (x + .5f + p[0]); e[3] = 4 * (y + .5f + p[1]); e[4] = expf(p[2]); e[5] = p[3]; e[6] = p[4]; e[7] = p[5]; e[8] = own(p - NC);
    }
    return n;
}
static uint64_t grab(double *t) {
    uint64_t s = *(volatile const uint64_t *)(mm + 8);
    if (s >> 63) return 0;
    for (int v = 0; v < H; v++) {
        const uint8_t *q = mm + HDR + (size_t)v * W * 3; float *d = inp + (size_t)v * PW * 3;
        for (int i = 0; i < PW * 3; i++) d[i] = q[i] * (4.f / 255.f) - 1.8f;
    }
    __sync_synchronize();
    *t = (double)*(const uint64_t *)(mm + 32);
    return *(volatile const uint64_t *)(mm + 8) == s ? s : 0;
}
static int step(void) {      /* one new frame through the net; 0 = nothing new */
    double t; uint64_t s = grab(&t);
    if (!s || s == oseq) return 0;
    struct timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
    float r[MAXK * NF]; uint8_t m[GH * GW]; const float *o = infer(); int n = peaks(o, .30f, r);
    for (int i = 0; i < GH * GW; i++) m[i] = (uint8_t)(255 * own(o + (size_t)i * OC));
    clock_gettime(CLOCK_MONOTONIC, &b);
    pthread_mutex_lock(&mu);
    memcpy(out, r, sizeof r); memcpy(cov, m, sizeof m); nout = n; oseq = s; ot = t; oms = (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) * 1e-6;
    pthread_mutex_unlock(&mu);
    return 1;
}
static void *run(void *u) { (void)u; if (nice(5)) {} for (;;) if (!step()) usleep(4000); return 0; }

int cortex_open(const char *retina, const char *net, int thread) {
    struct stat st; int fd = open(retina, O_RDONLY);
    if (fd < 0) return 0;
    if (fstat(fd, &st) || st.st_size < HDR + W * H * 3) { close(fd); return 0; }
    void *p = mmap(0, HDR + W * H * 3, PROT_READ, MAP_SHARED, fd, 0); close(fd);
    if (p == MAP_FAILED) return 0;
    mm = p;
    FILE *f = fopen(net, "rb"); if (!f) return 0;
    inp = alloc((size_t)H * PW * 3); tmp = alloc((size_t)60 * 80 * 64);
    for (int l = 0; l < 15; l++) {
        const int *n = NET[l]; size_t k = (size_t)n[2] * n[2] * n[4] * n[5]; int src = n[1], h = src < 0 ? H : th[src], w = src < 0 ? PW : tw[src];
        wt[l] = alloc(k); bi[l] = alloc(n[5]);
        if (fread(wt[l], 4, k, f) != k || fread(bi[l], 4, n[5], f) != (size_t)n[5]) { fclose(f); return 0; }
        th[l] = (h + n[3] - 1) / n[3] * (n[0] == UP ? 2 : 1); tw[l] = (w + n[3] - 1) / n[3] * (n[0] == UP ? 2 : 1);
        T[l] = alloc((size_t)th[l] * tw[l] * n[5]);
    }
    fclose(f);
    oseq = 0;
    if (!thread) return 1;
    pthread_t id; pthread_attr_t at; pthread_attr_init(&at); pthread_attr_setdetachstate(&at, PTHREAD_CREATE_DETACHED);
    return pthread_create(&id, &at, run, 0) == 0;
}
/* frame on the retina right now (0 = busy) and its time: lets the caller relate the two clocks without the inference delay */
uint64_t cortex_peek(double *t_ms) {
    uint64_t s = *(volatile const uint64_t *)(mm + 8);
    if (s >> 63) return 0;
    *t_ms = (double)*(const uint64_t *)(mm + 32);
    return s;
}
int cortex_step(void) { return step(); }
/* newest result: n peaks of NF floats, the 60x80 own-body cover (0..255), frame sequence, frame time ms, inference ms; returns -1 when nothing newer than last */
int cortex_get(uint64_t last, float *dst, uint8_t *cover, uint64_t *seq, double *t_ms, double *ms) {
    int n = -1;
    if (pthread_mutex_trylock(&mu)) return -1;
    if (oseq != last) { n = nout; memcpy(dst, out, sizeof(float) * NF * n); memcpy(cover, cov, sizeof cov); *seq = oseq; *t_ms = ot; *ms = oms; }
    pthread_mutex_unlock(&mu);
    return n;
}
