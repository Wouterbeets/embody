#ifndef EMBODY_VISION_H
#define EMBODY_VISION_H
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#define EV_MAGIC 0x41544552u
#define EV_BUSY (UINT64_C(1) << 63)
typedef struct {
    uint32_t magic, version;
    uint64_t seq;
    uint32_t width, height, channels, reserved;
    uint64_t t_ms;
    uint8_t pad[24], pixels[];
} ev_retina;
typedef char ev_header_size[sizeof(ev_retina) == 64 ? 1 : -1];

static inline void ev_begin_write(ev_retina *p, uint64_t next) {
    __atomic_store_n(&p->seq, next | EV_BUSY, __ATOMIC_RELAXED);
    __atomic_thread_fence(__ATOMIC_RELEASE);
}

static inline void ev_end_write(ev_retina *p, uint64_t next) {
    __atomic_store_n(&p->seq, next, __ATOMIC_RELEASE);
}

typedef struct {
    const ev_retina *p;
    size_t bytes;
} ev_map;
typedef struct {
    int w, h, scale;
    uint64_t seq, t_ms;
} ev_frame;

static inline int ev_open(ev_map *m, const char *path) {
    int fd = open(path, O_RDONLY);
    if (fd < 0)
        return 0;
    struct stat st;
    void *p = MAP_FAILED;
    if (!fstat(fd, &st) && st.st_size >= 64)
        p = mmap(NULL, st.st_size, PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (p == MAP_FAILED)
        return 0;
    *m = (ev_map){p, st.st_size};
    return 1;
}
static inline void ev_close(ev_map *m) {
    if (m->p)
        munmap((void *)m->p, m->bytes);
    *m = (ev_map){0};
}

static inline int ev_read(ev_map m, int scale, uint8_t *rgb, size_t capacity, ev_frame *out) {
    const ev_retina *p = m.p;
    if (!p || scale < 1 || m.bytes < 64)
        return 0;
    for (int attempt = 0; attempt < 4; attempt++) {
        uint64_t seq = __atomic_load_n(&p->seq, __ATOMIC_ACQUIRE);
        if (!seq || (seq & EV_BUSY))
            continue;
        uint32_t w = p->width, h = p->height;
        if (p->magic != EV_MAGIC || p->version != 1 || p->channels != 3 || !w || !h || w > 65535 ||
            h > 65535 || (uint64_t)w * h > (m.bytes - 64) / 3)
            return 0;
        int nx = (w - 1) / scale + 1, ny = (h - 1) / scale + 1;
        if ((uint64_t)nx * ny > capacity / 3)
            return 0;
        ev_frame f = {nx, ny, scale, seq, p->t_ms};
        if (scale == 1)
            memcpy(rgb, p->pixels, (size_t)w * h * 3);
        else
            for (int y = 0; y < ny; y++)
                for (int x = 0; x < nx; x++)
                    memcpy(rgb + 3 * ((size_t)y * nx + x),
                           p->pixels + 3 * ((size_t)y * w + x) * scale, 3);
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        if (seq == __atomic_load_n(&p->seq, __ATOMIC_RELAXED)) {
            *out = f;
            return 1;
        }
    }
    return 0;
}

static inline void ev_gray(const uint8_t *rgb, uint8_t *gray, int n) {
    for (int i = 0; i < n; i++, rgb += 3)
        gray[i] = (77 * rgb[0] + 150 * rgb[1] + 29 * rgb[2] + 128) >> 8;
}
typedef struct {
    uint64_t sum, sq;
} ev_pair;
typedef struct {
    double mean, var;
} ev_stats;
static inline void ev_integral(const uint8_t *g, int w, int h, ev_pair *ii) {
    int stride = w + 1;
    memset(ii, 0, stride * sizeof(*ii));
    for (int y = 1; y <= h; y++) {
        ev_pair row = {0};
        ii[y * stride] = row;
        for (int x = 1; x <= w; x++) {
            int i = y * stride + x, v = *g++;
            row.sum += v;
            row.sq += v * v;
            ii[i] = (ev_pair){ii[i - stride].sum + row.sum, ii[i - stride].sq + row.sq};
        }
    }
}
static inline ev_stats ev_box(const ev_pair *ii, int stride, int x, int y, int w, int h) {
    const ev_pair *a = ii + y * stride + x, *b = a + h * stride;
    double n = (double)w * h, mean = (b[w].sum - b->sum - (a[w].sum - a->sum)) / n;
    double var = (b[w].sq - b->sq - (a[w].sq - a->sq)) / n - mean * mean;
    return (ev_stats){mean, var > 0 ? var : 0};
}

typedef struct {
    uint64_t bin[8];
} ev_hog;
static inline void ev_edges(const uint8_t *g, int w, int h, uint16_t *mag, uint32_t *rows,
                            uint32_t *cols, ev_hog *grid, int nx, int ny) {
    memset(rows, 0, h * sizeof(*rows));
    memset(cols, 0, w * sizeof(*cols));
    memset(grid, 0, nx * ny * sizeof(*grid));
    if (mag)
        memset(mag, 0, w * h * sizeof(*mag));
    for (int y = 1; y < h - 1; y++)
        for (int x = 1; x < w - 1; x++) {
            int i = y * w + x;
            const uint8_t *p = g + i, *a = p - w, *b = p + w;
            int dx = a[1] - a[-1] + 2 * (p[1] - p[-1]) + b[1] - b[-1];
            int dy = b[-1] - a[-1] + 2 * (b[0] - a[0]) + b[1] - a[1];
            int u = abs(dx), v = abs(dy), m = u + v;
            if (!m)
                continue;
            if (mag)
                mag[i] = m;
            rows[y] += v;
            cols[x] += u;
            int bin = v * 1000 < 199 * u    ? 0
                      : v * 1000 < 668 * u  ? 1
                      : v * 1000 < 1497 * u ? 2
                      : v * 1000 < 5027 * u ? 3
                                            : 4;
            if ((dx < 0) != (dy < 0))
                bin = (8 - bin) % 8;
            grid[(y * ny / h) * nx + x * nx / w].bin[bin] += m;
        }
}

typedef struct {
    double diff, ema;
    unsigned still_n;
} ev_motion;
static inline void ev_update(ev_motion *s, const uint8_t *prev, const uint8_t *cur, int n,
                             double alpha, double threshold) {
    uint64_t sad = 0;
    for (int i = 0; i < n; i++)
        sad += abs(cur[i] - prev[i]);
    s->diff = (double)sad / n;
    s->ema += alpha * (s->diff - s->ema);
    s->still_n = s->diff <= threshold ? s->still_n + 1 : 0;
}
typedef struct {
    int x, y;
} ev_vector;
typedef struct {
    double flow_x, flow_y;
    int count;
} ev_flow;
static inline ev_flow ev_track(const uint8_t *prev, const uint8_t *cur, int w, int h, int nx,
                               int ny, int radius, ev_vector *grid) {
    ev_flow f = {0};
    for (int j = 0; j < ny; j++)
        for (int i = 0; i < nx; i++) {
            int x = (2 * i + 1) * w / (2 * nx), y = (2 * j + 1) * h / (2 * ny);
            ev_vector *v = &grid[j * nx + i];
            *v = (ev_vector){0};
            if (x < radius + 3 || y < radius + 3 || x + radius + 3 >= w || y + radius + 3 >= h)
                continue;
            int best = 49 * 256, second = best;
            for (int dy = -radius; dy <= radius; dy++)
                for (int dx = -radius; dx <= radius; dx++) {
                    int sad = 0;
                    for (int r = -3; r <= 3; r++)
                        for (int c = -3; c <= 3; c++) {
                            int k = (y + r) * w + x + c;
                            sad += abs(prev[k] - cur[k + dy * w + dx]);
                        }
                    if (sad < best) {
                        second = best;
                        best = sad;
                        *v = (ev_vector){dx, dy};
                    } else if (sad < second)
                        second = sad;
                }
            if (best == second) {
                *v = (ev_vector){0};
                continue;
            }
            f.flow_x += v->x;
            f.flow_y += v->y;
            f.count++;
        }
    if (f.count) {
        f.flow_x /= f.count;
        f.flow_y /= f.count;
    }
    return f;
}

typedef struct {
    int h, s, v;
} ev_hsv;
static inline ev_hsv ev_color(int r, int g, int b) {
    int hi = r > g ? r : g, lo = r < g ? r : g;
    if (b > hi)
        hi = b;
    if (b < lo)
        lo = b;
    int d = hi - lo;
    if (!d)
        return (ev_hsv){0, 0, hi};
    int h = hi == r ? 60 * (g - b) / d : hi == g ? 120 + 60 * (b - r) / d : 240 + 60 * (r - g) / d;
    return (ev_hsv){(h + 360) % 360, 255 * d / hi, hi};
}
static inline void ev_mask(const uint8_t *rgb, int n, ev_hsv lo, ev_hsv hi, uint8_t *mask) {
    for (int i = 0; i < n; i++, rgb += 3) {
        ev_hsv a = ev_color(rgb[0], rgb[1], rgb[2]);
        int hue = lo.h <= hi.h ? (a.h >= lo.h && a.h <= hi.h) : (a.h >= lo.h || a.h <= hi.h);
        mask[i] = hue && a.s >= lo.s && a.s <= hi.s && a.v >= lo.v && a.v <= hi.v;
    }
}
typedef struct {
    int left, top, right, bottom, area;
    double cx, cy;
} ev_blob;
static inline int ev_blobs(uint8_t *mask, int w, int h, int *queue, ev_blob *out, int k) {
    int count = 0;
    for (int i = 0; i < w * h; i++)
        if (mask[i]) {
            ev_blob b = {w, h, 0, 0, 1, 0, 0};
            mask[i] = 0;
            queue[0] = i;
            for (int head = 0; head < b.area; head++) {
                int p = queue[head], x = p % w, y = p / w;
                if (x < b.left)
                    b.left = x;
                if (x > b.right)
                    b.right = x;
                if (y < b.top)
                    b.top = y;
                if (y > b.bottom)
                    b.bottom = y;
                b.cx += x;
                b.cy += y;
                int nb[] = {x ? p - 1 : p, x + 1 < w ? p + 1 : p, y ? p - w : p,
                            y + 1 < h ? p + w : p};
                for (int j = 0; j < 4; j++)
                    if (mask[nb[j]]) {
                        mask[nb[j]] = 0;
                        queue[b.area++] = nb[j];
                    }
            }
            b.cx /= b.area;
            b.cy /= b.area;
            int pos = count;
            while (pos && out[pos - 1].area < b.area) {
                if (pos < k)
                    out[pos] = out[pos - 1];
                pos--;
            }
            if (pos < k) {
                out[pos] = b;
                if (count < k)
                    count++;
            }
        }
    return count;
}

typedef enum { EV_ZNCC, EV_SAD } ev_metric;
typedef struct {
    int x, y;
    double score;
} ev_match;
static inline ev_match ev_find(const uint8_t *g, int w, int h, const ev_pair *ii, const uint8_t *t,
                               int tw, int th, ev_metric metric) {
    ev_match best = {-1, -1, -2};
    if (tw < 1 || th < 1 || tw > w || th > h)
        return best;
    double sum = 0, sq = 0, n = tw * th;
    for (int i = 0; i < tw * th; i++) {
        sum += t[i];
        sq += t[i] * t[i];
    }
    double var = sq / n - (sum / n) * (sum / n);
    for (int y = 0; y <= h - th; y++)
        for (int x = 0; x <= w - tw; x++) {
            ev_stats s = ev_box(ii, w + 1, x, y, tw, th);
            if (metric == EV_ZNCC && (!s.var || var <= 0))
                continue;
            double val = 0;
            for (int j = 0; j < th; j++)
                for (int i = 0; i < tw; i++) {
                    int a = g[(y + j) * w + x + i], b = t[j * tw + i];
                    val += metric == EV_SAD ? abs(a - b) : a * b;
                }
            double score = metric == EV_SAD ? 1 - val / (255 * n)
                                            : (val - s.mean * sum) / (n * sqrt(var * s.var));
            if (score > best.score)
                best = (ev_match){x, y, score};
        }
    return best;
}

typedef struct {
    uint64_t hash;
    uint8_t tiny[64];
} ev_scene;
typedef struct {
    ev_scene recent[8];
    int next, count;
} ev_bank;
static inline ev_scene ev_hash(const uint8_t *g, int w, int h) {
    ev_scene scene = {0};
    for (int y = 0; y < 8; y++)
        for (int x = 0; x < 8; x++) {
            const uint8_t *row = g + ((2 * y + 1) * h / 16) * w;
            int i = y * 8 + x;
            scene.tiny[i] = row[(2 * x + 1) * w / 18];
            if (scene.tiny[i] > row[(2 * x + 3) * w / 18])
                scene.hash |= UINT64_C(1) << i;
        }
    return scene;
}
static inline int ev_scene_cut(ev_bank *bank, ev_scene scene, int bits, int delta) {
    int novel = bank->count > 0;
    for (int i = 0; i < bank->count; i++) {
        const ev_scene *old = bank->recent + i;
        int d = 0;
        for (int j = 0; j < 64; j++)
            d += abs(old->tiny[j] - scene.tiny[j]);
        if (__builtin_popcountll(old->hash ^ scene.hash) < bits && d < delta * 64)
            novel = 0;
    }
    bank->recent[bank->next] = scene;
    bank->next = (bank->next + 1) % 8;
    if (bank->count < 8)
        bank->count++;
    return novel;
}
#endif
