/* Scan-to-map matching for a head lidar: 10 cm voxels that remember the plane they hold, a 6-DOF Gauss-Newton step with the
   prior from legs and IMU, and the eight waist beams read off the latest points. No allocation after lm_new.
   gcc -O3 -march=x86-64-v3 -ffast-math -shared -fPIC -o liblidar_map.so lidar_map.c -lm */
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define CELL 0.10f
#define SLOTS (1 << 17)
#define FULL 400.0f             /* points a voxel counts at most: old ones fade, so moved things are forgotten */
#define RECENT 24000            /* world points kept for the beams */

typedef struct { int k[3]; float n, s[3], q[6], m[3], u[3]; int plane, fresh; } Vox;
typedef struct { Vox *v; int used, head, count; float recent[RECENT][3]; } Map;

Map *lm_new(void) { Map *m = calloc(1, sizeof *m); m->v = calloc(SLOTS, sizeof(Vox)); return m; }
void lm_free(Map *m) { free(m->v); free(m); }
void lm_clear(Map *m) { memset(m->v, 0, SLOTS * sizeof(Vox)); m->used = m->head = m->count = 0; }

static unsigned hash(const int *k) { return ((unsigned)k[0] * 73856093u ^ (unsigned)k[1] * 19349663u ^ (unsigned)k[2] * 83492791u) & (SLOTS - 1); }

static Vox *at(Map *m, const int *k, int make) {
    for (unsigned h = hash(k), i = 0; i < 64; i++, h = (h + 1) & (SLOTS - 1)) {
        Vox *v = m->v + h;
        if (v->n == 0.0f) {
            if (!make || m->used > SLOTS * 3 / 4) return 0;
            m->used++;
            memcpy(v->k, k, sizeof v->k);
            return v;
        }
        if (v->k[0] == k[0] && v->k[1] == k[1] && v->k[2] == k[2]) return v;
    }
    return 0;
}

/* smallest eigenvector of a symmetric 3x3 by Jacobi; e gets the eigenvalues */
static void eig(const float *q, float *e, float V[3][3]) {
    float A[3][3] = {{q[0], q[1], q[2]}, {q[1], q[3], q[4]}, {q[2], q[4], q[5]}};
    for (int i = 0; i < 3; i++) for (int j = 0; j < 3; j++) V[i][j] = i == j;
    for (int it = 0; it < 12; it++) for (int p = 0; p < 2; p++) for (int r = p + 1; r < 3; r++) {
        if (fabsf(A[p][r]) < 1e-12f) continue;
        float t = 0.5f * atan2f(2 * A[p][r], A[r][r] - A[p][p]), c = cosf(t), s = sinf(t);
        for (int k = 0; k < 3; k++) { float a = A[k][p], b = A[k][r]; A[k][p] = c * a - s * b; A[k][r] = s * a + c * b; }
        for (int k = 0; k < 3; k++) { float a = A[p][k], b = A[r][k]; A[p][k] = c * a - s * b; A[r][k] = s * a + c * b; }
        for (int k = 0; k < 3; k++) { float a = V[k][p], b = V[k][r]; V[k][p] = c * a - s * b; V[k][r] = s * a + c * b; }
    }
    for (int i = 0; i < 3; i++) e[i] = A[i][i];
}

static void fit(Vox *v) {
    float c[6], e[3], V[3][3], w = 1.0f / v->n;
    for (int i = 0; i < 3; i++) v->m[i] = v->s[i] * w;
    int k = 0;
    for (int i = 0; i < 3; i++) for (int j = i; j < 3; j++, k++) c[k] = v->q[k] * w - v->m[i] * v->m[j];
    eig(c, e, V);
    int lo = e[0] < e[1] ? (e[0] < e[2] ? 0 : 2) : (e[1] < e[2] ? 1 : 2);
    float mid = 1e9f, big = 0;
    for (int i = 0; i < 3; i++) if (i != lo) { if (e[i] < mid) mid = e[i]; if (e[i] > big) big = e[i]; }
    /* range noise is 3 cm, a full 10 cm voxel spreads 2.9 cm along its plane: what tells them apart is size, so neighbours are pooled first */
    v->plane = v->n >= 8 && e[lo] < 0.0016f && e[lo] < 0.55f * mid;
    for (int i = 0; i < 3; i++) v->u[i] = V[i][lo];
    v->fresh = 1;
}

/* the plane through a voxel, fitted to it and its 26 neighbours: 30 cm of surface against 3 cm of noise */
static int plane_at(Map *m, const float *p, float *mean, float *u) {
    int k[3] = {(int)floorf(p[0] / CELL), (int)floorf(p[1] / CELL), (int)floorf(p[2] / CELL)}, q[3];
    Vox *c = at(m, k, 0);
    if (!c) {                                       /* just beside the surface: take the fullest face neighbour */
        for (int a = 0; a < 3; a++) for (int s = -1; s < 2; s += 2) {
            memcpy(q, k, sizeof q); q[a] += s;
            Vox *o = at(m, q, 0);
            if (o && (!c || o->n > c->n)) c = o;
        }
        if (!c) return 0;
        memcpy(k, c->k, sizeof k);
    }
    if (!c->fresh) {
        Vox t = {0};
        for (int x = -1; x < 2; x++) for (int y = -1; y < 2; y++) for (int z = -1; z < 2; z++) {
            q[0] = k[0] + x; q[1] = k[1] + y; q[2] = k[2] + z;
            Vox *o = at(m, q, 0);
            if (!o) continue;
            t.n += o->n;
            for (int i = 0; i < 3; i++) t.s[i] += o->s[i] - o->n * (k[i] + 0.5f) * CELL;    /* near the origin floats stay exact */
            float g[3] = {(k[0] + 0.5f) * CELL, (k[1] + 0.5f) * CELL, (k[2] + 0.5f) * CELL};
            int j = 0;
            for (int i = 0; i < 3; i++) for (int l = i; l < 3; l++, j++) t.q[j] += o->q[j] - g[i] * o->s[l] - g[l] * o->s[i] + o->n * g[i] * g[l];
        }
        fit(&t);
        for (int i = 0; i < 3; i++) { c->m[i] = t.m[i] + (k[i] + 0.5f) * CELL; c->u[i] = t.u[i]; }
        c->plane = t.plane; c->fresh = 1;
    }
    memcpy(mean, c->m, 12); memcpy(u, c->u, 12);
    return c->plane;
}

static void rotate(const float *T, const float *p, float *o) {
    for (int i = 0; i < 3; i++) o[i] = T[4 * i] * p[0] + T[4 * i + 1] * p[1] + T[4 * i + 2] * p[2] + T[4 * i + 3];
}

/* Points of one frame -> world with the pose of their own slice; the robot's own limbs are left out.
   poses: nk row-major 3x4, slice 0 is the newest; seg: ns * (ax ay az bx by bz r) */
int lm_world(const float *pts, int n, const float *poses, int nk, float ms, const float *seg, int ns, float *out) {
    int m = 0;
    for (int i = 0; i < n; i++) {
        int k = (int)(pts[4 * i + 3] / ms + 0.5f), own = 0;
        if (k < 0 || k >= nk) continue;
        float p[3];
        rotate(poses + 12 * k, pts + 4 * i, p);
        for (int s = 0; s < ns && !own; s++) {
            const float *g = seg + 7 * s;
            float d[3], a[3], dd = 0, ad = 0, r2 = 0;
            for (int j = 0; j < 3; j++) { d[j] = g[3 + j] - g[j]; a[j] = p[j] - g[j]; dd += d[j] * d[j]; ad += a[j] * d[j]; }
            float t = dd > 1e-9f ? ad / dd : 0; t = t < 0 ? 0 : t > 1 ? 1 : t;
            for (int j = 0; j < 3; j++) { float e = a[j] - t * d[j]; r2 += e * e; }
            own = r2 < g[6] * g[6];
        }
        if (!own) memcpy(out + 3 * m++, p, 12);
    }
    return m;
}

void lm_add(Map *m, const float *w, int n) {
    for (int i = 0; i < n; i++) {
        const float *p = w + 3 * i;
        if (fabsf(p[0]) > 30 || fabsf(p[1]) > 30) continue;
        memcpy(m->recent[m->head], p, 12);
        m->head = (m->head + 1) % RECENT;
        if (m->count < RECENT) m->count++;
        int k[3] = {(int)floorf(p[0] / CELL), (int)floorf(p[1] / CELL), (int)floorf(p[2] / CELL)};
        Vox *v = at(m, k, 1);
        if (!v) continue;
        if (v->n >= FULL) { float f = (FULL - 1) / v->n; v->n *= f; for (int j = 0; j < 3; j++) v->s[j] *= f; for (int j = 0; j < 6; j++) v->q[j] *= f; }
        v->n += 1;
        for (int j = 0; j < 3; j++) v->s[j] += p[j];
        for (int a = 0, j = 0; a < 3; a++) for (int b = a; b < 3; b++, j++) v->q[j] += p[a] * p[b];
        if (((int)v->n & 7) == 0) v->fresh = 0;
    }
}

/* D: 3x4 correction about `c`, p' = R (p - c) + c + t. prior: 1-sigma of (x y z rx ry rz). -> matched points, D and rms filled in */
int lm_match(Map *m, const float *w, int n, const float *c, const float *prior, float sigma, float share, float *D, float *rms) {
    double R[9] = {1, 0, 0, 0, 1, 0, 0, 0, 1}, t[3] = {0}, x[6] = {0};
    int hit = 0;
    double e2 = 0;
    for (int it = 0; it < 8; it++) {
        double H[6][7] = {{0}};
        float gate = it < 2 ? 0.25f : it < 4 ? 0.15f : 0.10f;
        hit = 0; e2 = 0;
        for (int i = 0; i < n; i++) {
            float r[3], p[3], mu[3], u[3];
            for (int j = 0; j < 3; j++) r[j] = w[3 * i + j] - c[j];
            for (int j = 0; j < 3; j++) p[j] = (float)(R[3 * j] * r[0] + R[3 * j + 1] * r[1] + R[3 * j + 2] * r[2] + t[j]) + c[j];
            if (!plane_at(m, p, mu, u)) continue;
            double e = u[0] * (p[0] - mu[0]) + u[1] * (p[1] - mu[1]) + u[2] * (p[2] - mu[2]);
            if (fabs(e) > gate) continue;
            double a[3] = {p[0] - c[0] - t[0], p[1] - c[1] - t[1], p[2] - c[2] - t[2]};
            double J[6] = {u[0], u[1], u[2], a[1] * u[2] - a[2] * u[1], a[2] * u[0] - a[0] * u[2], a[0] * u[1] - a[1] * u[0]};
            double k = share / (sigma * sigma) * (fabs(e) > 1.5 * sigma ? 1.5 * sigma / fabs(e) : 1.0);
            for (int j = 0; j < 6; j++) { for (int l = 0; l < 6; l++) H[j][l] += k * J[j] * J[l]; H[j][6] -= k * J[j] * e; }
            hit++; e2 += e * e;
        }
        for (int j = 0; j < 6; j++) { double v = 1.0 / (prior[j] * prior[j]); H[j][j] += v; H[j][6] -= v * x[j]; }
        for (int j = 0; j < 6; j++) {
            int b = j;
            for (int l = j + 1; l < 6; l++) if (fabs(H[l][j]) > fabs(H[b][j])) b = l;
            if (b != j) for (int l = 0; l < 7; l++) { double s = H[j][l]; H[j][l] = H[b][l]; H[b][l] = s; }
            for (int l = 0; l < 6; l++) if (l != j) { double f = H[l][j] / H[j][j]; for (int o = j; o < 7; o++) H[l][o] -= f * H[j][o]; }
        }
        double s[6], big = 0;
        for (int j = 0; j < 6; j++) { s[j] = H[j][6] / H[j][j]; x[j] += s[j]; if (fabs(s[j]) > big) big = fabs(s[j]); }
        for (int j = 0; j < 3; j++) t[j] += s[j];
        double an = sqrt(s[3] * s[3] + s[4] * s[4] + s[5] * s[5]);
        if (an > 1e-9) {
            double X = s[3] / an, Y = s[4] / an, Z = s[5] / an, C = cos(an), S = sin(an), V = 1 - C, N[9];
            double E[9] = {C + X * X * V, X * Y * V - Z * S, X * Z * V + Y * S, Y * X * V + Z * S, C + Y * Y * V, Y * Z * V - X * S, Z * X * V - Y * S, Z * Y * V + X * S, C + Z * Z * V};
            for (int a = 0; a < 3; a++) for (int b = 0; b < 3; b++) N[3 * a + b] = E[3 * a] * R[b] + E[3 * a + 1] * R[3 + b] + E[3 * a + 2] * R[6 + b];
            memcpy(R, N, sizeof R);
        }
        if (it > 4 && big < 2e-5) break;
    }
    for (int j = 0; j < 3; j++) { for (int l = 0; l < 3; l++) D[4 * j + l] = (float)R[3 * j + l]; D[4 * j + 3] = (float)t[j]; }
    *rms = hit ? (float)sqrt(e2 / hit) : 9.0f;
    return hit;
}

void lm_shift(float *w, int n, const float *c, const float *D) {
    for (int i = 0; i < n; i++) {
        float *p = w + 3 * i, r[3] = {p[0] - c[0], p[1] - c[1], p[2] - c[2]};
        for (int j = 0; j < 3; j++) p[j] = D[4 * j] * r[0] + D[4 * j + 1] * r[1] + D[4 * j + 2] * r[2] + c[j] + D[4 * j + 3];
    }
}

/* Before there is a map: which way the walls run (rad, within +-45 deg) and how high the floor lies. -> votes behind the direction */
float lm_level(Map *m, const float *w, int n, float *yaw, float *floor_z) {
    double c = 0, s = 0, k = 0;
    for (int i = 0; i < SLOTS; i++) {
        Vox *v = m->v + i;
        if (v->n < 3) continue;
        float mu[3], u[3], p[3] = {v->s[0] / v->n, v->s[1] / v->n, v->s[2] / v->n};
        if (!plane_at(m, p, mu, u) || fabsf(u[2]) > 0.25f) continue;
        double a = 4 * atan2(u[1], u[0]);
        c += v->n * cos(a); s += v->n * sin(a); k += v->n;
    }
    *yaw = (float)(atan2(s, c) / 4);
    int bins[200] = {0}, best = -1;
    for (int i = 0; i < n; i++) { int b = (int)((w[3 * i + 2] + 2.0f) / 0.02f); if (b >= 0 && b < 200) bins[b]++; }
    for (int b = 2; b < 198 && best < 0; b++) {      /* the lowest layer that holds a fair share of all points */
        int near = bins[b - 2] + bins[b - 1] + bins[b] + bins[b + 1] + bins[b + 2];
        if (near > 0.03 * n && near > 25) { best = b; for (int q = b; q < b + 5 && q < 198; q++) if (bins[q - 1] + bins[q] + bins[q + 1] > bins[best - 1] + bins[best] + bins[best + 1]) best = q; }
    }
    double z = best < 0 ? 0 : best * 0.02 - 1.99;
    for (int it = 0; it < 4 && best >= 0; it++) {
        double sum = 0; int h = 0;
        for (int i = 0; i < n; i++) if (fabs(w[3 * i + 2] - z) < 0.07) { sum += w[3 * i + 2]; h++; }
        if (h) z = sum / h;
    }
    *floor_z = (float)z;
    return best < 0 || k == 0 ? 0.0f : (float)(sqrt(c * c + s * s) / k);
}

static int up(const void *a, const void *b) { float d = *(const float *)a - *(const float *)b; return (d > 0) - (d < 0); }

/* eight beams from (x, y), 45 deg apart in the world: metres to the first thing between zlo and zhi, `far` when nothing is there */
void lm_beams(const Map *m, float x, float y, float zlo, float zhi, float half, float share, float far, float *out) {
    static __thread float hit[RECENT];
    for (int k = 0; k < 8; k++) {
        float c = cosf(k * (float)M_PI / 4), s = sinf(k * (float)M_PI / 4);
        int n = 0;
        for (int i = 0; i < m->count; i++) {
            const float *p = m->recent[i];
            float a = (p[0] - x) * c + (p[1] - y) * s;
            if (p[2] < zlo || p[2] > zhi || a < 0.12f || a > far + 0.1f || fabsf((p[1] - y) * c - (p[0] - x) * s) > half) continue;
            hit[n++] = a;
        }
        out[k] = far;
        if (n < 4) continue;
        qsort(hit, n, sizeof(float), up);
        /* the nearest surface, not the nearest speck: the first window of 8 cm that holds enough, and its middle */
        int need = n / 12 > 4 ? n / 12 : 4;
        for (int i = 0, j = 0; i < n; i++) {
            while (j < n && hit[j] - hit[i] < 0.08f) j++;
            if (j - i >= need) { int q = i + (int)(share * (j - i)); out[k] = hit[q] < far ? hit[q] : far; break; }
        }
    }
}
