#define _POSIX_C_SOURCE 200809L
#include "embody_vision.h"
#include <inttypes.h>
#include <stdio.h>
#include <time.h>

enum { WIDTH = 480, HEIGHT = 360, N = WIDTH * HEIGHT };
static uint8_t rgb[3 * N];
static ev_frame frame;
static int reset;
static const char *field(const char *obj, const char *key) {
    if (!obj || *obj != '{')
        return NULL;
    int depth = 0;
    for (const char *p = obj; *p; p++) {
        if (*p == '{' || *p == '[')
            depth++;
        else if (*p == '}' || *p == ']') {
            if (!--depth)
                break;
        } else if (*p == '"') {
            const char *start = ++p;
            while (*p && *p != '"') {
                if (*p == '\\' && p[1])
                    p++;
                p++;
            }
            if (!*p)
                break;
            if (depth == 1 && (size_t)(p - start) == strlen(key) &&
                !memcmp(start, key, p - start)) {
                const char *v = p + 1;
                v += strspn(v, " \t");
                if (*v == ':')
                    return v + 1 + strspn(v + 1, " \t");
            }
        }
    }
    return NULL;
}
static inline int setting(const char *obj, const char *key, int fallback, int max) {
    const char *v = field(obj, key);
    if (!v)
        return fallback;
    char *end;
    long n = strtol(v, &end, 10);
    return end != v && n >= 0 && n <= max ? (int)n : fallback;
}
static uint64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * UINT64_C(1000000000) + ts.tv_nsec;
}
static int snapshot(const char *line, ev_map *map) {
    static char path[4096];
    const char *p = field(line, "retina");
    if (!p || *p != '"')
        return 0;
    p++;
    size_t len = strcspn(p, "\"\\");
    if (!len || len >= sizeof path || p[len] != '"')
        return 0;
    if (strlen(path) != len || memcmp(p, path, len)) {
        ev_close(map);
        memcpy(path, p, len);
        path[len] = 0;
        frame = (ev_frame){0};
    }
    if (!map->p && !ev_open(map, path))
        return 0;
    uint32_t w = map->p->width, h = map->p->height;
    if (!w || !h)
        return 0;
    int sx = (w - 1) / WIDTH + 1, sy = (h - 1) / HEIGHT + 1;
    ev_frame next;
    if (!ev_read(*map, sx > sy ? sx : sy, rgb, sizeof rgb, &next) || next.w > WIDTH ||
        next.h > HEIGHT)
        return 0;
    reset = next.w != frame.w || next.h != frame.h || next.seq < frame.seq;
    frame = next;
    return 1;
}
static void sense(const char *line);
int main(void) {
    char *line = NULL;
    size_t cap = 0;
    ev_map map = {0};
    while (getline(&line, &cap, stdin) >= 0) {
        uint64_t start = now_ns();
        if (snapshot(line + strspn(line, " \t"), &map)) {
            printf("{\"%s\":{\"seq\":%" PRIu64 ",\"scale\":%d,", LAYER, frame.seq, frame.scale);
            sense(line);
            printf(",\"us\":%.3f}}\n", (now_ns() - start) / 1000.0);
        } else
            puts("{}");
        fflush(stdout);
    }
    ev_close(&map);
    free(line);
    return 0;
}
