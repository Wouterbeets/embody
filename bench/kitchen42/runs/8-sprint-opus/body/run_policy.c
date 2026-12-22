/* Dense ELU policy for l1_run: weights are row-major [in][out] blocks each followed by its bias. */
#include <math.h>
#define MAXW 1024
void policy(const float *w, const int *dims, int layers, const float *x, float *out) {
    float a[MAXW], b[MAXW], *p = a, *q = b;
    for (int i = 0; i < dims[0]; i++) p[i] = x[i];
    for (int l = 0; l < layers; l++) {
        int n = dims[l], m = dims[l + 1];
        const float *bias = w + n * m;
        for (int j = 0; j < m; j++) q[j] = bias[j];
        for (int i = 0; i < n; i++) { const float v = p[i], *r = w + i * m; for (int j = 0; j < m; j++) q[j] += v * r[j]; }
        if (l < layers - 1) for (int j = 0; j < m; j++) if (q[j] < 0.f) q[j] = expm1f(q[j]);
        w = bias + m;
        float *t = p; p = q; q = t;
    }
    for (int j = 0; j < dims[layers]; j++) out[j] = p[j];
}
