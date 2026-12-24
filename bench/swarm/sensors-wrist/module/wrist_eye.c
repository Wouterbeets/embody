/* wrist_eye.c: depth picture of a wrist camera -> what stands on the worktop, as a small height map built up over many pictures.
 * gcc -O3 -march=x86-64-v3 -ffast-math -fno-finite-math-only -shared -fPIC wrist_eye.c -o libwrist_eye.so -lm
 * One picture takes about 0.1 ms, or 0.5 ms while the camera's own seat is being measured, so there is no thread: call it from the 500 Hz loop when a new picture is due.
 *
 * The map is a square of N x N cells on the counter, its axes those of the fixture (x along the counter, y into it), its origin the place
 * the hand was sent to. Each cell counts how often it was seen flat and how often something stood there. The thumb hides part of every
 * picture; the hand moves, so over several pictures the hidden part shows. */
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

enum { N = 112, HB = 200, MAXPIX = 640 * 480, HDR = 64 };
#define CELL 0.005f          /* m */
#define ZLO 0.70f            /* m, lowest worktop the histogram of heights can hold */
#define ZBIN 0.0025f
#define RISE 0.012f          /* m above the worktop that counts as a thing: 2 to 4 sigma of the depth noise at this range */
#define TALLEST 0.40f
#define BUSY (1ull << 63)
#define MAGIC 0x534E5345u

typedef struct {
    const uint8_t *mm; size_t len;
    uint16_t z[MAXPIX];
    float up[N * N], flat[N * N], top[N * N], hist[HB];
    float table;             /* worktop height in the world, 0 while unknown */
    int16_t mark[N * N];
    float sit[12];           /* 3x4: camera as it sits -> camera as drawn; see wrist_fit */
    int hidden[8];           /* per thing found: the sides on which it runs into what no picture showed; bits x low, x high, y low, y high */
} eye;

void *wrist_open(const char *path) {
    int fd = open(path, O_RDONLY);
    struct stat st;
    if (fd < 0) return 0;
    if (fstat(fd, &st) || st.st_size <= HDR) { close(fd); return 0; }
    void *p = mmap(0, st.st_size, PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (p == MAP_FAILED) return 0;
    eye *e = calloc(1, sizeof *e);
    if (!e) { munmap(p, st.st_size); return 0; }
    e->mm = p; e->len = st.st_size;
    e->sit[0] = e->sit[5] = e->sit[10] = 1;
    return e;
}

void wrist_close(void *h) {
    eye *e = h;
    if (!e) return;
    munmap((void *)e->mm, e->len);
    free(e);
}

void wrist_clear(void *h) {
    eye *e = h;
    memset(e->up, 0, sizeof e->up); memset(e->flat, 0, sizeof e->flat); memset(e->top, 0, sizeof e->top);
    memset(e->hist, 0, sizeof e->hist);
    e->table = 0;
}

/* The tick a whole picture was taken at, or -1. */
int64_t wrist_tick(void *h) {
    const eye *e = h;
    uint64_t seq = __atomic_load_n((const uint64_t *)(e->mm + 8), __ATOMIC_ACQUIRE), tick;
    memcpy(&tick, e->mm + 16, 8);
    if (!seq || seq & BUSY || *(const uint32_t *)e->mm != MAGIC || __atomic_load_n((const uint64_t *)(e->mm + 8), __ATOMIC_ACQUIRE) != seq) return -1;
    return (int64_t)tick;
}

/* Is the map blank for 3 cm beyond cell (x, y) in this direction? Less is the seam that stereo leaves around everything. */
static int blank(const eye *e, int x, int y, int dx, int dy) {
    for (int k = 1; k <= 6; k++) {
        int a = x + k * dx, b = y + k * dy;
        if (a < 0 || b < 0 || a >= N || b >= N) return 1;
        if (e->up[b * N + a] || e->flat[b * N + a]) return 0;
    }
    return 1;
}

static void find_table(eye *e) {
    int best = -1; float most = 0, sum = 0, w = 0;
    for (int i = 2; i < HB - 2; i++) {
        float s = e->hist[i - 2] + e->hist[i - 1] + e->hist[i] + e->hist[i + 1] + e->hist[i + 2];
        if (s > most) { most = s; best = i; }
    }
    if (best < 0 || most < 300) return;
    for (int i = best - 2; i <= best + 2; i++) { sum += e->hist[i] * (ZLO + (i + 0.5f) * ZBIN); w += e->hist[i]; }
    float t = sum / w;
    if (e->table && fabsf(t - e->table) > 0.006f) {     /* the first guess was another level: what was counted against it is void */
        memset(e->up, 0, sizeof e->up); memset(e->flat, 0, sizeof e->flat); memset(e->top, 0, sizeof e->top);
    }
    e->table = t;
}

/* Copies the depth of the picture taken at `tick`. -> pixels, 0: it is torn or not that one. */
static size_t fetch(eye *e, int64_t tick, uint32_t *rows, uint32_t *cols) {
    uint64_t seq = __atomic_load_n((const uint64_t *)(e->mm + 8), __ATOMIC_ACQUIRE);
    if (!seq || seq & BUSY || wrist_tick(e) != tick) return 0;
    memcpy(rows, e->mm + 24, 4); memcpy(cols, e->mm + 28, 4);
    size_t n = (size_t)*rows * *cols;
    if (!n || n > MAXPIX || HDR + n * 5 > e->len) return 0;
    memcpy(e->z, e->mm + HDR + n * 3, n * 2);
    __atomic_thread_fence(__ATOMIC_ACQUIRE);
    return __atomic_load_n((const uint64_t *)(e->mm + 8), __ATOMIC_ACQUIRE) == seq ? n : 0;
}

/* Solves A x = b for a symmetric positive 6 x 6. -> 0 when some direction is not determined. */
static int solve6(double A[6][7]) {
    for (int i = 0; i < 6; i++) {
        if (A[i][i] < 1e-9) return 0;
        for (int j = 0; j < 6; j++) {
            if (j == i) continue;
            double k = A[j][i] / A[i][i];
            for (int c = i; c < 7; c++) A[j][c] -= k * A[i][c];
        }
    }
    for (int i = 0; i < 6; i++) A[i][6] /= A[i][i];
    return 1;
}

/* Where does the camera really sit? It sees its own hand, whose shape is known: `as_drawn` is the depth picture (0.1 mm, 0: no hand) it would take if it sat
 * where the drawing says. Finds the turn and shift that lay the hand of the present picture onto that one, each point against the plane it falls on,
 * and starts from the last answer, so call it with a few pictures in a row. out: 3x4, camera as it sits -> camera as drawn, then the rms distance
 * of the points that fit (m) and their share of the points seen on the hand. gate: m, farther off a point is something else.
 * -> points that fit, -1: the picture is torn or not that one. */
int wrist_fit(void *h, int64_t tick, const uint16_t *as_drawn, float f, float far, float gate, int rounds, float *out) {
    eye *e = h;
    uint32_t rows, cols;
    size_t n = fetch(e, tick, &rows, &cols);
    if (!n) return -1;
    float *S = e->sit, cx = cols * 0.5f, cy = rows * 0.5f;
    int fits = 0, seen = 0;
    double sum = 0;
#define AT(z, u, v, p) do { float d_ = (z) * 1e-4f; p[0] = d_ * ((u) + 0.5f - cx) / f; p[1] = d_ * (cy - (v) - 0.5f) / f; p[2] = -d_; } while (0)
    for (int r = 0; r <= rounds; r++) {                      /* the last round only counts */
        double A[6][7] = {{0}};
        fits = seen = 0; sum = 0;
        for (uint32_t v = 0; v < rows; v++) for (uint32_t u = v & 1; u < cols; u += 2) {      /* every other point is plenty */
            uint16_t raw = e->z[v * cols + u];
            if (!raw || raw * 1e-4f > far) continue;
            float c[3], p[3], q[3], a[3], b[3], N_[3];
            AT(raw, u, v, c);
            for (int i = 0; i < 3; i++) p[i] = S[4 * i] * c[0] + S[4 * i + 1] * c[1] + S[4 * i + 2] * c[2] + S[4 * i + 3];
            seen++;
            if (p[2] > -0.03f) continue;
            int x = (int)floorf(cx - f * p[0] / p[2]), y = (int)floorf(cy + f * p[1] / p[2]);
            if (x < 1 || y < 1 || x >= (int)cols - 1 || y >= (int)rows - 1) continue;
            const uint16_t *k = as_drawn + y * cols + x;
            if (!k[0] || !k[1] || !k[-1] || !k[cols] || !k[-(int)cols]) continue;
            if (abs(k[1] - 2 * k[0] + k[-1]) > 20 || abs(k[cols] - 2 * k[0] + k[-(int)cols]) > 20) continue;   /* an edge has no plane */
            AT(k[0], x, y, q);
            { float l[3], m[3]; AT(k[1], x + 1, y, l); AT(k[-1], x - 1, y, m); for (int i = 0; i < 3; i++) a[i] = l[i] - m[i]; }
            { float l[3], m[3]; AT(k[-(int)cols], x, y - 1, l); AT(k[cols], x, y + 1, m); for (int i = 0; i < 3; i++) b[i] = l[i] - m[i]; }
            N_[0] = a[1] * b[2] - a[2] * b[1]; N_[1] = a[2] * b[0] - a[0] * b[2]; N_[2] = a[0] * b[1] - a[1] * b[0];
            float len = sqrtf(N_[0] * N_[0] + N_[1] * N_[1] + N_[2] * N_[2]);
            if (len < 1e-12f) continue;
            float off = 0;
            for (int i = 0; i < 3; i++) { N_[i] /= len; off += N_[i] * (q[i] - p[i]); }
            if (fabsf(off) > gate) continue;
            fits++; sum += off * off;
            float J[7] = {p[1] * N_[2] - p[2] * N_[1], p[2] * N_[0] - p[0] * N_[2], p[0] * N_[1] - p[1] * N_[0], N_[0], N_[1], N_[2], off};
            float w = off / (0.3f * gate); w = 1 / (1 + w * w);
            for (int i = 0; i < 6; i++) for (int j = 0; j < 7; j++) A[i][j] += w * J[i] * J[j];
        }
        if (r == rounds || fits < 300) break;
        for (int i = 0; i < 6; i++) A[i][i] += i < 3 ? 1e-4 : 1e-2;      /* what the hand does not tell stays as it was */
        if (!solve6(A)) break;
        double t = sqrt(A[0][6] * A[0][6] + A[1][6] * A[1][6] + A[2][6] * A[2][6]), s = t > 1e-9 ? sin(t) / t : 1, k = t > 1e-9 ? (1 - cos(t)) / (t * t) : 0.5;
        double x = A[0][6], y = A[1][6], z = A[2][6], R[3][3] = {{1 - k * (y * y + z * z), k * x * y - s * z, k * x * z + s * y},
            {k * x * y + s * z, 1 - k * (x * x + z * z), k * y * z - s * x}, {k * x * z - s * y, k * y * z + s * x, 1 - k * (x * x + y * y)}};
        float T[12];
        for (int i = 0; i < 3; i++) for (int j = 0; j < 4; j++)
            T[4 * i + j] = R[i][0] * S[j] + R[i][1] * S[4 + j] + R[i][2] * S[8 + j] + (j == 3 ? A[3 + i][6] : 0);
        memcpy(S, T, sizeof T);
    }
#undef AT
    memcpy(out, S, sizeof e->sit);
    out[12] = fits ? sqrt(sum / fits) : 1; out[13] = seen ? (float)fits / seen : 0;
    return fits;
}

/* Forget what wrist_fit found and start anew from a camera shifted by x (right) and y (up), m. */
void wrist_unfit(void *h, float x, float y) {
    eye *e = h;
    memset(e->sit, 0, sizeof e->sit);
    e->sit[0] = e->sit[5] = e->sit[10] = 1;
    e->sit[3] = x; e->sit[7] = y;
}

/* Add the present picture if it was taken at `tick`. cam: 3x4 row-major, camera (x right, y up, looks along -z) -> fixture axes around the map's
 * origin, heights being world heights. hand: 3x4, the same for the wrist link; own: box in that link (lo xyz, hi xyz) that holds the hand itself.
 * f: focal length in pixels. -> points used, -1: the picture is torn or not that one. */
int wrist_add(void *h, int64_t tick, const float *cam, const float *hand, const float *own, float f) {
    eye *e = h;
    uint32_t rows, cols;
    if (!fetch(e, tick, &rows, &cols)) return -1;
    static __thread float P[MAXPIX][3];
    int m = 0;
    for (uint32_t v = 0; v < rows; v++)
        for (uint32_t u = 0; u < cols; u++) {
            uint16_t raw = e->z[v * cols + u];
            if (!raw) continue;
            float d = raw * 1e-4f, c[3] = {d * (u + 0.5f - cols * 0.5f) / f, d * (rows * 0.5f - v - 0.5f) / f, -d}, p[3], q[3];
            for (int i = 0; i < 3; i++) p[i] = cam[4 * i] * c[0] + cam[4 * i + 1] * c[1] + cam[4 * i + 2] * c[2] + cam[4 * i + 3];
            if (fabsf(p[0]) >= N * CELL * 0.5f || fabsf(p[1]) >= N * CELL * 0.5f) continue;
            for (int i = 0; i < 3; i++) q[i] = hand[i] * (p[0] - hand[3]) + hand[4 + i] * (p[1] - hand[7]) + hand[8 + i] * (p[2] - hand[11]);
            if (q[0] > own[0] && q[0] < own[3] && q[1] > own[1] && q[1] < own[4] && q[2] > own[2] && q[2] < own[5]) continue;
            memcpy(P[m++], p, sizeof p);
            int b = (int)floorf((p[2] - ZLO) / ZBIN);
            if (b >= 0 && b < HB) e->hist[b] += 1;
        }
    find_table(e);
    if (!e->table) return 0;
    for (int i = 0; i < m; i++) {
        float up = P[i][2] - e->table;
        int c = (int)((P[i][1] + N * CELL * 0.5f) / CELL) * N + (int)((P[i][0] + N * CELL * 0.5f) / CELL);
        if (up > RISE && up < TALLEST) { e->up[c] += 1; if (up > e->top[c]) e->top[c] = up; }
        else if (fabsf(up) <= RISE) e->flat[c] += 1;
    }
    return m;
}

float wrist_table(void *h) { return ((eye *)h)->table; }

/* Things standing on the worktop: 8 floats each (box x0 x1 y0 y1 in m from the map's origin, mean x, mean y, height above the worktop, cells);
 * cells is negative when the thing runs off the map. -> how many. */
int wrist_things(void *h, float *out, int most) {
    eye *e = h;
    static __thread int stack[N * N];
    int found = 0;
    for (int i = 0; i < N * N; i++) e->mark[i] = e->up[i] >= 2 && e->up[i] > e->flat[i];
    for (int s = 0; s < N * N && found < most; s++) {
        if (e->mark[s] != 1) continue;
        int top = 0, x0 = N, x1 = 0, y0 = N, y1 = 0, cells = 0, edge = 0;
        float sx = 0, sy = 0, high = 0;
        stack[top++] = s; e->mark[s] = 2;
        while (top) {
            int c = stack[--top], x = c % N, y = c / N;
            cells++; sx += x; sy += y;
            if (e->top[c] > high) high = e->top[c];
            if (x < x0) x0 = x;
            if (x > x1) x1 = x;
            if (y < y0) y0 = y;
            if (y > y1) y1 = y;
            if (!x || !y || x == N - 1 || y == N - 1) edge = 1;
            for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) {        /* a gap of one cell does not split a thing */
                int a = x + i, b = y + j;
                if (a >= 0 && b >= 0 && a < N && b < N && e->mark[b * N + a] == 1) { e->mark[b * N + a] = 2; stack[top++] = b * N + a; }
            }
        }
        if (cells < 12) continue;
        if (found < 8) {
            int bits = 0;
            for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) {
                if (e->mark[y * N + x] != 2) continue;
                if (x == x0 && blank(e, x, y, -1, 0)) bits |= 1;
                if (x == x1 && blank(e, x, y, 1, 0)) bits |= 2;
                if (y == y0 && blank(e, x, y, 0, -1)) bits |= 4;
                if (y == y1 && blank(e, x, y, 0, 1)) bits |= 8;
            }
            e->hidden[found] = bits;
        }
        float o = -N * CELL * 0.5f, *r = out + 8 * found++;
        r[0] = o + x0 * CELL; r[1] = o + (x1 + 1) * CELL; r[2] = o + y0 * CELL; r[3] = o + (y1 + 1) * CELL;
        r[4] = o + (sx / cells + 0.5f) * CELL; r[5] = o + (sy / cells + 0.5f) * CELL; r[6] = high; r[7] = edge ? -cells : cells;
    }
    return found;
}

/* The hidden sides of the i-th thing of the last wrist_things (i < 8). */
int wrist_hidden(void *h, int i) { return ((eye *)h)->hidden[i & 7]; }
