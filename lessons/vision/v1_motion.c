#define LAYER "motion"
#include "sense.h"

static void sense(const char *line) {
    (void)line;
    static uint8_t prev[N], gray[N];
    static uint64_t last;
    static ev_bank bank;
    static ev_motion m;
    static ev_flow f;
    int cut = 0, n = frame.w * frame.h;
    if (reset) {
        last = 0;
        bank = (ev_bank){0};
        m = (ev_motion){0};
        f = (ev_flow){0};
    }
    if (last != frame.seq) {
        ev_gray(rgb, gray, n);
        if (last) {
            ev_vector grid[48];
            ev_update(&m, prev, gray, n, 0.2, 1);
            f = ev_track(prev, gray, frame.w, frame.h, 8, 6, 4, grid);
        }
        cut = ev_scene_cut(&bank, ev_hash(gray, frame.w, frame.h), 22, 48);
        memcpy(prev, gray, n);
        last = frame.seq;
    }
    printf("\"diff\":%.4f,\"ema\":%.4f,\"flow_x\":%.3f,\"flow_y\":%.3f,\"votes\":%d,\"still_n\":%u,"
           "\"scene_cut\":%d",
           m.diff, m.ema, f.flow_x, f.flow_y, f.count, m.still_n, cut);
}
