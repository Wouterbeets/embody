/* Visual cortex: find a small neutral object (ice cube) on a white counter in the head panel of the live retina.
 * gcc -O2 -shared -fPIC -o libcortex_eye.so cortex_eye.c -lm
 * eye_look(): lock-free coherent read (seqlock), classify pixels whose ray meets the counter plane inside the ROI,
 * connected components, size-vs-distance and white-surround tests; out = {x, y, score, area (< 0: on the dark basin rim), u, v}. */
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#define W 960
#define H 240
#define PW 320
#define HDR 64
static const uint8_t *mm = 0;
static uint8_t im[H][PW][3];
static uint8_t cls[H][PW], rim[H][PW], blk[H][PW];
static int stk[H * PW];

int eye_open(const char *path) {
    struct stat st;
    int fd = open(path, O_RDONLY);
    if (fd < 0) return 0;
    if (fstat(fd, &st) || st.st_size < HDR + W * H * 3) { close(fd); return 0; }
    void *p = mmap(0, HDR + W * H * 3, PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (p == MAP_FAILED) return 0;
    mm = p;
    return 1;
}
/* newest frame sequence (0 = busy / none) and its time in ms */
uint64_t eye_seq(double *t_ms) {
    if (!mm) return 0;
    uint64_t s = *(volatile const uint64_t *)(mm + 8);
    if (s >> 63) return 0;
    *t_ms = (double)*(const uint64_t *)(mm + 32);
    return s;
}
static const double DRAIN[2][3] = {{1.035, -.244, .717}, {1.493, -.283, .775}};
static int bu0, bu1, bv0, bv1;   /* image window of the ROI */
static int scan(uint8_t (*c)[PW], int mode, int n, const double *cam, const double *R, double f, double zc, const double *cut, double size, double *out, int maxn) {
    for (int v = bv0 + 1; v < bv1 - 1; v++) for (int u = bu0 + 1; u < bu1 - 1; u++) if (c[v][u] == 2) {
        int sp = 0, area = 0, u0 = u, u1 = u, v0 = v, v1 = v; double su = 0, sv = 0;
        stk[sp++] = v * PW + u; c[v][u] = 4;
        while (sp) {
            int k = stk[--sp], a = k % PW, b = k / PW; area++; su += a; sv += b;
            if (a < u0) u0 = a; if (a > u1) u1 = a; if (b < v0) v0 = b; if (b > v1) v1 = b;
            for (int d = 0; d < 4; d++) {
                int p = a + (d == 0) - (d == 1), q = b + (d == 2) - (d == 3);
                if (p > 0 && q > 0 && p < PW - 1 && q < H - 1 && c[q][p] == 2) { c[q][p] = 4; stk[sp++] = q * PW + p; }
            }
        }
        if (area < 12) continue;
        double cu = su / area + .5, cv = sv / area + .5;
        double a = (cu - PW / 2.) / f, b = -(cv - H / 2.) / f;
        double dz = R[6] * a + R[7] * b - R[8], t = (zc - cam[2]) / dz;
        double ex = f * size / t; ex = 1.35 * ex * ex;                       /* expected pixels at this depth */
        double q = area / ex;
        int w = u1 - u0 + 1, h = v1 - v0 + 1;
        if (q < .45 || q > 1.9 || w > 2.4 * h || h > 2.4 * w || area < .5 * w * h) continue;
        int white = 0, dark = 0, tot = 0;   /* ring: counter, or the dark rim when the cube sits at the basin edge */
        for (int p = u0 - 2; p <= u1 + 2; p++) for (int e = 0; e < 2; e++) { int y = e ? v1 + 2 : v0 - 2; if (p >= 0 && p < PW && y >= 0 && y < H) { tot++; white += c[y][p] == 1; dark += c[y][p] == 3; } }
        for (int y = v0 - 1; y <= v1 + 1; y++) for (int e = 0; e < 2; e++) { int p = e ? u1 + 2 : u0 - 2; if (p >= 0 && p < PW && y >= 0 && y < H) { tot++; white += c[y][p] == 1; dark += c[y][p] == 3; } }
        double wf = tot && white >= .25 * tot ? (double)(white + .8 * dark) / tot : 0;
        double wx = cam[0] + t * (R[0] * a + R[1] * b - R[2]), wy = cam[1] + t * (R[3] * a + R[4] * b - R[5]);
        if (mode) {                                                     /* only the flush steel rim, 5 cm around the cut-out edge */
            int in = wx > cut[0] - .028 && wx < cut[1] + .028 && wy > cut[2] - .028 && wy < cut[3] + .01;
            int deep = wx > cut[0] + .05 && wx < cut[1] - .05 && wy > cut[2] + .05 && wy < cut[3] - .05;
            int drain = 0;                                                /* the bright drains lie on the basin floors, seen through the plane */
            for (int k = 0; k < 2; k++) {
                double tf = (DRAIN[k][2] - cam[2]) / dz, fx = cam[0] + tf * (R[0] * a + R[1] * b - R[2]), fy = cam[1] + tf * (R[3] * a + R[4] * b - R[5]);
                drain |= hypot(fx - DRAIN[k][0], fy - DRAIN[k][1]) < .06;
            }
            if (!in || deep || drain || q < .4 || dark < .4 * tot) continue;
            wf = (double)(white + dark) / tot;
        }
        if (wf < .7 || n >= maxn) continue;
        double *o = out + 6 * n++;
        o[0] = cam[0] + t * (R[0] * a + R[1] * b - R[2]); o[1] = cam[1] + t * (R[3] * a + R[4] * b - R[5]);
        o[2] = wf * (q < 1 ? q : 1 / q); o[3] = mode ? -area : area;   /* negative = seen on the rim */  o[4] = cu; o[5] = cv;
    }
    return n;
}
/* cam: world position; R: row-major camera->world (camera looks along -z, x right, y up); f: focal px; roi: x0 x1 y0 y1 */
int eye_look(const double *cam, const double *R, double f, double zc, const double *roi, const double *cut, double size, double *out, int maxn) {
    if (!mm) return -1;
    uint64_t s0 = *(volatile const uint64_t *)(mm + 8);
    if (s0 >> 63) return -1;
    for (int v = 0; v < H; v++) memcpy(im[v], mm + HDR + (size_t)v * W * 3, PW * 3);
    __sync_synchronize();
    if (*(volatile const uint64_t *)(mm + 8) != s0) return -1;
    bu0 = bv0 = 0; bu1 = PW; bv1 = H;
    double um = 1e9, uM = -1e9, vm = 1e9, vM = -1e9; int ok = 1;
    for (int k = 0; k < 4; k++) {
        double d[3] = {roi[k & 1] - cam[0], roi[2 + (k >> 1)] - cam[1], zc - cam[2]}, q[3];
        for (int c = 0; c < 3; c++) q[c] = R[c] * d[0] + R[3 + c] * d[1] + R[6 + c] * d[2];
        if (q[2] > -.05) { ok = 0; break; }
        double u = PW / 2. + f * q[0] / -q[2], v = H / 2. - f * q[1] / -q[2];
        um = fmin(um, u); uM = fmax(uM, u); vm = fmin(vm, v); vM = fmax(vM, v);
    }
    if (ok) {
        bu0 = um < 3 ? 0 : (um > PW ? PW : (int)um - 3); bu1 = uM > PW - 3 ? PW : (uM < 0 ? 0 : (int)uM + 3);
        bv0 = vm < 3 ? 0 : (vm > H ? H : (int)vm - 3); bv1 = vM > H - 3 ? H : (vM < 0 ? 0 : (int)vM + 3);
        if (bu1 - bu0 < 4 || bv1 - bv0 < 4) return 0;
    }
    memset(cls, 0, sizeof cls); memset(rim, 0, sizeof rim);
    for (int v = bv0; v < bv1; v++) for (int u = bu0; u < bu1; u++) {
        cls[v][u] = rim[v][u] = 0;
        double a = (u + .5 - PW / 2.) / f, b = -(v + .5 - H / 2.) / f;
        double dz = R[6] * a + R[7] * b - R[8];
        if (dz > -1e-3) continue;
        double t = (zc - cam[2]) / dz;
        double x = cam[0] + t * (R[0] * a + R[1] * b - R[2]), y = cam[1] + t * (R[3] * a + R[4] * b - R[5]);
        if (t <= 0 || x < roi[0] || x > roi[1] || y < roi[2] || y > roi[3]) continue;
        int r = im[v][u][0], g = im[v][u][1], bl = im[v][u][2], m = (r + g + bl) / 3;
        int hi = r > g ? (r > bl ? r : bl) : (g > bl ? g : bl), lo = r < g ? (r < bl ? r : bl) : (g < bl ? g : bl);
        cls[v][u] = (hi - lo > 16) ? 3 : (m > 230 ? 1 : (m > 140 ? 2 : 3));   /* 1 counter, 2 candidate, 3 other */
        rim[v][u] = (hi - lo > 22) ? 3 : (m > 225 ? 1 : (m > 77 ? 2 : 3));        /* on the dark rim: 2 = lighter than the basin steel */
    }
    /* opening of the rim mask with a 2x2 block: cuts the 1 px anti-aliased line where marble meets steel off the cube */
    memset(blk, 0, sizeof blk);
    for (int v = bv0; v < bv1 - 1; v++) for (int u = bu0; u < bu1 - 1; u++)
        if (rim[v][u] == 2 && rim[v][u + 1] == 2 && rim[v + 1][u] == 2 && rim[v + 1][u + 1] == 2) blk[v][u] = blk[v][u + 1] = blk[v + 1][u] = blk[v + 1][u + 1] = 1;
    for (int v = bv0; v < bv1; v++) for (int u = bu0; u < bu1; u++) if (rim[v][u] == 2 && !blk[v][u]) rim[v][u] = 3;
    int n = scan(cls, 0, 0, cam, R, f, zc, cut, size, out, maxn);
    return scan(rim, 1, n, cam, R, f, zc, cut, size, out, maxn);
}
/* Small bright neutral object on the darker concrete floor (plane zc): blob brighter than >= 6 of 8 surround samples by 14 grey levels, of the
 * size and compactness a `size` m cube has at that depth. out = {x, y, score, area, u, v}, best first is up to the caller. */
int eye_floor(const double *cam, const double *R, double f, double zc, const double *roi, double size, double *out, int maxn) {
    if (!mm) return -1;
    uint64_t s0 = *(volatile const uint64_t *)(mm + 8);
    if (s0 >> 63) return -1;
    for (int v = 0; v < H; v++) memcpy(im[v], mm + HDR + (size_t)v * W * 3, PW * 3);
    __sync_synchronize();
    if (*(volatile const uint64_t *)(mm + 8) != s0) return -1;
    static short g[H][PW]; static uint8_t c[H][PW];
    for (int v = 0; v < H; v++) for (int u = 0; u < PW; u++) {
        int r = im[v][u][0], q = im[v][u][1], b = im[v][u][2], hi = r > q ? (r > b ? r : b) : (q > b ? q : b), lo = r < q ? (r < b ? r : b) : (q < b ? q : b);
        g[v][u] = hi - lo > 24 ? 0 : (r + q + b) / 3; c[v][u] = 0;
    }
    for (int v = 6; v < H - 6; v++) for (int u = 6; u < PW - 6; u++) {
        double a = (u + .5 - PW / 2.) / f, b = -(v + .5 - H / 2.) / f, dz = R[6] * a + R[7] * b - R[8];
        if (dz > -.05) continue;
        double t = (zc - cam[2]) / dz, x = cam[0] + t * (R[0] * a + R[1] * b - R[2]), y = cam[1] + t * (R[3] * a + R[4] * b - R[5]);
        if (x < roi[0] || x > roi[1] || y < roi[2] || y > roi[3]) continue;
        int rr = (int)(.7 * f * size / t + 2.0), m = 0;
        if (rr > 6) rr = 6;
        for (int k = 0; k < 8; k++) {
            static const int dx[8] = {1, 1, 0, -1, -1, -1, 0, 1}, dy[8] = {0, 1, 1, 1, 0, -1, -1, -1};
            int q = g[v + rr * dy[k]][u + rr * dx[k]]; m += q < g[v][u] - 14;
        }
        c[v][u] = m >= (g[v][u] > 126 ? 5 : 6) ? 2 : 0;   /* brighter than nearly everything around it: not an edge, bar or limb (a drawer handle may be close on one side) */
    }
    int n = 0;
    for (int v = 6; v < H - 6; v++) for (int u = 6; u < PW - 6; u++) if (c[v][u] == 2) {
        int sp = 0, area = 0, u0 = u, u1 = u, v0 = v, v1 = v, pk = 0; double su = 0, sv = 0, sw = 0;
        stk[sp++] = v * PW + u; c[v][u] = 4;
        while (sp) {
            int k = stk[--sp], a = k % PW, b = k / PW, w = g[b][a]; area++; su += (double)w * a; sv += (double)w * b; sw += w; if (w > pk) pk = w;
            if (a < u0) u0 = a; if (a > u1) u1 = a; if (b < v0) v0 = b; if (b > v1) v1 = b;
            for (int dv = -1; dv <= 1; dv++) for (int du = -1; du <= 1; du++) if (c[b + dv][a + du] == 2) { c[b + dv][a + du] = 4; stk[sp++] = (b + dv) * PW + a + du; }
        }
        double cu = su / sw + .5, cv = sv / sw + .5, a = (cu - PW / 2.) / f, b = -(cv - H / 2.) / f, dz = R[6] * a + R[7] * b - R[8], t = (zc - cam[2]) / dz;
        double ex = f * size / t; ex = 1.2 * ex * ex;
        double q = area / ex; int w = u1 - u0 + 1, h = v1 - v0 + 1;
        if (pk < 126 || area < 2 || q < .15 || q > 2.2 || w > 2 * h + 1 || h > 2 * w + 1 || n >= maxn) continue;
        double ring = 0; int nr = 0;        /* mean of the frame 3 px outside the blob: a light patch of concrete fades out, a cube does not */
        for (int y = v0 - 3; y <= v1 + 3; y++) for (int x = u0 - 3; x <= u1 + 3; x++)
            if ((y == v0 - 3 || y == v1 + 3 || x == u0 - 3 || x == u1 + 3) && y >= 0 && y < H && x >= 0 && x < PW && g[y][x] > 0) ring += g[y][x], nr++;
        double con = pk - (nr ? ring / nr : pk);
        double *o = out + 6 * n++;
        o[0] = cam[0] + t * (R[0] * a + R[1] * b - R[2]); o[1] = cam[1] + t * (R[3] * a + R[4] * b - R[5]);
        o[2] = q < 1 ? q : 1 / q; o[3] = area; o[4] = con; o[5] = pk;
    }
    return n;
}
