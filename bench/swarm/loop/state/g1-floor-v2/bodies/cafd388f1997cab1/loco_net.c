// Dense ELU MLP with baked observation normalisation. Weights: mu, 1/sd, then (W row-major, b) per layer.
#include <math.h>
#define MAXW 1024
int loco_mlp(const float *w, const int *dims, int layers, const float *x, float *y) {
    float a[MAXW], b[MAXW];
    int n = dims[0];
    if (n > MAXW) return -1;
    for (int i = 0; i < n; i++) {
        float v = (x[i] - w[i]) * w[n + i];
        a[i] = v > 8.f ? 8.f : v < -8.f ? -8.f : v;
    }
    w += 2 * n;
    for (int l = 0; l < layers; l++) {
        int m = dims[l + 1];
        if (m > MAXW) return -1;
        const float *bias = w + (long)m * n;
        for (int i = 0; i < m; i++) {
            const float *r = w + (long)i * n;
            float s = 0.f;
            for (int j = 0; j < n; j++) s += r[j] * a[j];
            s += bias[i];
            b[i] = (l + 1 < layers && s < 0.f) ? expm1f(s) : s;
        }
        for (int i = 0; i < m; i++) a[i] = b[i];
        w = bias + m;
        n = m;
    }
    for (int i = 0; i < n; i++) y[i] = a[i];
    return 0;
}
