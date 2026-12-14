#define LAYER "edges"
#include "sense.h"

static int peak(const uint32_t *a, int n) {
    int best = 0;
    for (int i = 1; i < n; i++)
        if (a[i] > a[best])
            best = i;
    return a[best] ? best : -1;
}
static void sense(const char *line) {
    (void)line;
    static uint8_t gray[N];
    uint32_t rows[HEIGHT], cols[WIDTH];
    ev_hog grid[12];
    ev_gray(rgb, gray, frame.w * frame.h);
    ev_edges(gray, frame.w, frame.h, NULL, rows, cols, grid, 4, 3);
    printf("\"horizon\":%d,\"vertical\":%d,\"hog\":[", peak(rows, frame.h), peak(cols, frame.w));
    for (int i = 0; i < 12; i++) {
        int best = 0;
        for (int j = 1; j < 8; j++)
            if (grid[i].bin[j] > grid[i].bin[best])
                best = j;
        printf("%s%d", i ? "," : "", grid[i].bin[best] ? best : -1);
    }
    putchar(']');
}
