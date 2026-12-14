#define _POSIX_C_SOURCE 200809L
#include "embody_vision.h"
#include <assert.h>
#include <stdio.h>

enum { W = 72, H = 56, N = W * H };
static uint8_t rgb[N * 3], g[N], other[N];
static ev_pair ii[(W + 1) * (H + 1)];

static void retina(void) {
    char path[] = "retina-XXXXXX";
    int fd = mkstemp(path);
    assert(fd >= 0);
    size_t bytes = 64 + N * 3;
    assert(ftruncate(fd, bytes) == 0);
    ev_retina *p = mmap(NULL, bytes, PROT_WRITE | PROT_READ, MAP_SHARED, fd, 0);
    assert(p != MAP_FAILED);
    close(fd);
    ev_map m = {0};
    assert(ev_open(&m, path));
    unlink(path);
    *p = (ev_retina){.magic = EV_MAGIC,
                     .version = 1,
                     .width = W,
                     .height = H,
                     .channels = 3,
                     .seq = 4,
                     .t_ms = 123};
    ev_frame f;
    ev_begin_write(p, 5);
    assert(!ev_read(m, 1, rgb, sizeof rgb, &f));
    for (int i = 0; i < 3 * N; i++)
        p->pixels[i] = i % 251;
    ev_end_write(p, 5);
    assert(ev_read(m, 1, rgb, sizeof rgb, &f) && f.seq == 5 && f.t_ms == 123 &&
           !memcmp(rgb, p->pixels, sizeof rgb));
    assert(ev_read(m, 3, rgb, sizeof rgb, &f) && f.w == 24 && f.h == 19);
    assert(!memcmp(rgb + (f.w + 2) * 3, p->pixels + (3 * W + 6) * 3, 3));
    assert(!ev_read(m, 1, rgb, sizeof rgb - 1, &f));
    p->width++;
    assert(!ev_read(m, 1, rgb, sizeof rgb, &f));
    p->width--;
    p->magic = 0;
    assert(!ev_read(m, 1, rgb, sizeof rgb, &f));
    ev_close(&m);
    munmap(p, bytes);
}
static void edges(void) {
    memset(rgb, 0, sizeof rgb);
    memset(rgb + 3 * N / 2, 255, 3 * N / 2);
    ev_gray(rgb, g, N);
    ev_integral(g, W, H, ii);
    ev_stats s = ev_box(ii, W + 1, 7, H / 2 - 3, 19, 6);
    assert(s.mean == 127.5 && s.var == 127.5 * 127.5);
    assert(ev_box(ii, W + 1, 0, H / 2, W, H / 2).mean == 255);
    uint16_t mag[N];
    uint32_t rows[H], cols[W];
    ev_hog grid[4];
    ev_edges(g, W, H, mag, rows, cols, grid, 2, 2);
    assert(mag[N / 2 + 1] == 1020 && mag[0] == 0 && rows[H / 2] == 1020 * (W - 2) &&
           !rows[H / 2 + 1]);
    assert(grid[0].bin[4] == 1020 * (W / 2 - 1) && !grid[0].bin[0] && !cols[5]);
    for (int i = 0; i < N; i++)
        g[i] = i % W >= 30 ? 100 : 0;
    ev_edges(g, W, H, NULL, rows, cols, grid, 2, 2);
    assert(cols[29] == 400 * (H - 2) && !cols[28] && !rows[3] &&
           grid[0].bin[0] == 800 * (H / 2 - 1));
    for (int i = 0; i < N; i++)
        g[i] = 128 + i % W - i / W;
    ev_edges(g, W, H, NULL, rows, cols, grid, 2, 2);
    assert(grid[3].bin[6] == 16 * (H / 2 - 1) * (W / 2 - 1));
}
static void motion(void) {
    ev_motion s = {0};
    memset(g, 40, N);
    memset(other, 60, N);
    ev_update(&s, g, other, N, .25, 1);
    assert(s.diff == 20 && s.ema == 5 && !s.still_n);
    ev_update(&s, g, g, N, .25, 1);
    assert(!s.diff && s.ema == 3.75 && s.still_n == 1);
    ev_vector grid[12];
    assert(!ev_track(g, g, W, H, 4, 3, 4, grid).count);
    uint32_t seed = 91;
    for (int i = 0; i < N; i++) {
        seed = 1664525 * seed + 1013904223;
        memset(rgb + 3 * i, seed >> 24, 3);
    }
    ev_gray(rgb, g, N);
    for (int y = 2; y < H; y++)
        memcpy(other + (y - 2) * W + 3, g + y * W, W - 3);
    ev_flow f = ev_track(g, other, W, H, 4, 3, 4, grid);
    assert(f.count == 12 && f.flow_x == 3 && f.flow_y == -2);
    for (int i = 0; i < 12; i++)
        assert(grid[i].x == 3 && grid[i].y == -2);
}
static void blobs(void) {
    ev_hsv a = ev_color(127, 255, 127);
    assert(a.h == 120 && a.s == 128 && a.v == 255);
    assert(ev_color(0, 0, 255).h == 240 && !ev_color(0, 0, 0).s);
    memset(rgb, 0, sizeof rgb);
    for (int y = 4; y < 10; y++)
        for (int x = 2; x < 10; x++)
            rgb[3 * (y * W + x)] = 255;
    for (int x = 0; x < 6; x++) {
        rgb[3 * x] = 255;
        rgb[3 * x + 2] = 42;
    }
    rgb[3 * (W - 1)] = 255;
    rgb[3 * W] = 255;
    ev_mask(rgb, N, (ev_hsv){345, 128, 64}, (ev_hsv){15, 255, 255}, g);
    ev_gray(rgb, other, 1);
    assert(other[0] == 81);
    int q[N];
    ev_blob top[2];
    assert(ev_blobs(g, W, H, q, top, 2) == 2);
    assert(top[0].area == 48 && top[0].left == 2 && top[0].right == 9 && top[0].top == 4 &&
           top[0].bottom == 9);
    assert(top[0].cx == 5.5 && top[0].cy == 6.5 && top[1].area == 7);
}
static void templates(void) {
    uint8_t t[] = {10, 100, 90, 25, 60, 40, 80, 20, 70};
    memset(g, 0, N);
    for (int i = 0; i < 9; i++)
        g[(H - 3 + i / 3) * W + W - 3 + i % 3] = t[i] * 2 + 11;
    ev_integral(g, W, H, ii);
    ev_match a = ev_find(g, W, H, ii, t, 3, 3, EV_ZNCC);
    assert(a.x == W - 3 && a.y == H - 3 && fabs(a.score - 1) < 1e-9);
    for (int i = 0; i < 3; i++)
        memcpy(g + (i + 5) * W + 17, t + 3 * i, 3);
    ev_integral(g, W, H, ii);
    a = ev_find(g, W, H, ii, t, 3, 3, EV_SAD);
    assert(a.x == 17 && a.y == 5 && a.score == 1);
    memset(t, 1, sizeof t);
    assert(ev_find(g, W, H, ii, t, 3, 3, EV_ZNCC).x == -1);
}
static void novelty(void) {
    ev_bank bank = {0};
    memset(g, 0, N);
    ev_scene dark = ev_hash(g, W, H);
    memset(g, 255, N);
    ev_scene light = ev_hash(g, W, H);
    assert(!dark.hash && !light.hash && !ev_scene_cut(&bank, dark, 18, 50));
    assert(ev_scene_cut(&bank, light, 18, 50) && !ev_scene_cut(&bank, dark, 18, 50));
    for (int i = 0; i < N; i++)
        g[i] = W - i % W;
    ev_scene ramp = ev_hash(g, W, H);
    assert(ramp.hash == UINT64_MAX && ev_scene_cut(&bank, ramp, 18, 50));
    for (int i = 0; i < 8; i++)
        assert(!ev_scene_cut(&bank, ramp, 18, 50));
    assert(ev_scene_cut(&bank, dark, 18, 50));
}
int main(void) {
    retina();
    edges();
    motion();
    blobs();
    templates();
    novelty();
    puts("vision primitives: ok");
}
