#define LAYER "blobs"
#include "sense.h"

static void sense(const char *line) {
    static uint8_t mask[N];
    static int queue[N];
    ev_blob top[4];
    const char *t = field(line, "vision_tune");
    if (!t)
        t = field(line, "tune");
    ev_hsv lo = {setting(t, "h_min", 345, 359), setting(t, "s_min", 100, 255),
                 setting(t, "v_min", 64, 255)};
    ev_hsv hi = {setting(t, "h_max", 15, 359), setting(t, "s_max", 255, 255),
                 setting(t, "v_max", 255, 255)};
    ev_mask(rgb, frame.w * frame.h, lo, hi, mask);
    int n = ev_blobs(mask, frame.w, frame.h, queue, top, 4);
    printf("\"n\":%d,\"top\":[", n);
    for (int i = 0; i < n; i++) {
        ev_blob b = top[i];
        printf("%s{\"box\":[%d,%d,%d,%d],\"cx\":%.2f,\"cy\":%.2f,\"area\":%d}", i ? "," : "",
               b.left, b.top, b.right, b.bottom, b.cx, b.cy, b.area);
    }
    putchar(']');
}
