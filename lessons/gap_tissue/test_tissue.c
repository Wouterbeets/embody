/*
 * test_tissue.c — Unit, unbroken-life control, Platonic gap-junction orthogonality,
 * surprise-gated conductance, async pthread plasticity, and G1-scale latency tests
 * for gap_tissue.h.
 */
#define _POSIX_C_SOURCE 200809L
#include "gap_tissue.h"
#include <assert.h>
#include <time.h>

static double now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e6 + (double)ts.tv_nsec * 1e-3;
}

static void step_2d(const float s[4], const float a[2], float sn[4]) {
    sn[1] = gt_clampf(0.85f * s[1] + 0.25f * a[0], -2.0f, 2.0f);
    sn[3] = gt_clampf(0.85f * s[3] + 0.25f * a[1], -2.0f, 2.0f);
    sn[0] = gt_clampf(s[0] + 0.2f * sn[1], -1.5f, 1.5f);
    sn[2] = gt_clampf(s[2] + 0.2f * sn[3], -1.5f, 1.5f);
}

int main(void) {
    /* 1. Multi-cell unbroken-life 2D control (ZERO resets, ZERO scripted priors!) */
    gt_tissue_t *t = gt_tissue_create(4, 2, 4, 12, 24, 2048, 42ULL);
    assert(t != NULL);

    float s[4] = {0.0f, 0.0f, 0.0f, 0.0f}, sn[4], a[2];
    const float gx = 0.8f, gy = -0.5f;

    /* Warm exploratory crawl */
    for (int step = 0; step < 600; step++) {
        float dx = s[0] - gx, dy = s[2] - gy;
        float val = -(dx * dx + dy * dy);
        gt_tissue_step(t, s, val, 0.85f, a);
        step_2d(s, a, sn);
        memcpy(s, sn, sizeof(s));
    }

    float l0 = gt_tissue_plasticity_step(t, 24, 2.5e-3f, 0.05f, 4, 1);
    float l1 = l0;
    for (int round = 0; round < 8; round++) {
        for (int u = 0; u < 25; u++) {
            l1 = gt_tissue_plasticity_step(t, 24, 2.5e-3f, 0.05f, 4, (u % 5 == 0));
            assert(isfinite(l1));
        }
        for (int step = 0; step < 100; step++) {
            float dx = s[0] - gx, dy = s[2] - gy;
            gt_tissue_step(t, s, -(dx * dx + dy * dy), 0.20f, a);
            step_2d(s, a, sn);
            memcpy(s, sn, sizeof(s));
        }
    }
    for (int u = 0; u < 30; u++) {
        l1 = gt_tissue_plasticity_step(t, 24, 2e-3f, 0.05f, 4, (u % 5 == 0));
    }

    /* Check Platonic orthogonality of gap junctions: ||R^T R - I||_max < 0.15 */
    float max_orth_err = 0.0f;
    for (int j = 0; j < t->n_junc; j++) {
        const float *R = t->juncs[j].R;
        const int D = t->z_dim;
        for (int r = 0; r < D; r++) {
            for (int c = 0; c < D; c++) {
                float dot = 0.0f;
                for (int k = 0; k < D; k++) dot += R[k * D + r] * R[k * D + c];
                float e = fabsf(dot - ((r == c) ? 1.0f : 0.0f));
                if (e > max_orth_err) max_orth_err = e;
            }
        }
    }

    /* Evaluate closed-loop multi-cell tissue from far start (-0.7, +0.6) -> (+0.8, -0.5) */
    float eval_s[4] = {-0.7f, 0.0f, 0.6f, 0.0f};
    float dist0 = sqrtf((eval_s[0] - gx) * (eval_s[0] - gx) + (eval_s[2] - gy) * (eval_s[2] - gy));
    for (int step = 0; step < 60; step++) {
        float dx = eval_s[0] - gx, dy = eval_s[2] - gy;
        gt_tissue_step(t, eval_s, -(dx * dx + dy * dy), 0.0f, a);
        step_2d(eval_s, a, sn);
        memcpy(eval_s, sn, sizeof(eval_s));
    }
    float dist1 = sqrtf((eval_s[0] - gx) * (eval_s[0] - gx) + (eval_s[2] - gy) * (eval_s[2] - gy));

    /* Check surprise-gated gap-junction conductance opens on an implausible teleport shock */
    float st0, c0, p0, sg0;
    uint64_t it0;
    int buf0;
    gt_tissue_stats(t, &st0, &c0, &p0, &sg0, &it0, &buf0);
    float shock_s[4] = {1.4f, -1.9f, 1.4f, 1.9f};
    float st_shock = 0.0f;
    for (int k = 0; k < 4; k++) {
        st_shock = gt_tissue_step(t, (k % 2 == 0) ? shock_s : eval_s, -5.0f, 0.0f, a);
    }
    float st1, c1;
    gt_tissue_stats(t, &st1, &c1, NULL, NULL, NULL, NULL);
    printf("GapTissue 4-cell control: loss %.3f -> %.3f | dist %.3f -> %.3f | orth_err=%.4f | shock stress=%.2f cond %.3f->%.3f\n",
           l0, l1, dist0, dist1, max_orth_err, st_shock, c0, c1);
    assert(max_orth_err < 0.15f);
    assert(dist1 < dist0 * 0.55f);
    assert(c1 > c0);

    /* 2. Atomic save/load round-trip */
    const char *path = "/tmp/test_gap_tissue.bin";
    assert(gt_tissue_save(t, path) == 0);
    gt_tissue_t *t2 = gt_tissue_create(4, 2, 4, 12, 24, 128, 999ULL);
    assert(gt_tissue_load(t2, path) == 0);
    remove(path);
    gt_tissue_destroy(t2);

    /* 3. Concurrent background pthread plasticity test */
    assert(gt_tissue_start_plasticity(t, 16, 1.5e-3f, 0.05f, 4, 1000) == 0);
    for (int step = 0; step < 300; step++) {
        gt_tissue_step(t, eval_s, -0.5f, 0.05f, a);
        struct timespec ts = {0, 200000L}; /* 0.2 ms */
        nanosleep(&ts, NULL);
    }
    gt_tissue_stop_plasticity(t);
    uint64_t it_after = 0;
    gt_tissue_stats(t, NULL, NULL, NULL, NULL, &it_after, NULL);
    printf("Async pthread plasticity: iters %llu -> %llu (delta=%llu)\n",
           (unsigned long long)it0, (unsigned long long)it_after,
           (unsigned long long)(it_after - it0));
    assert(it_after > it0);
    gt_tissue_destroy(t);

    /* 4. G1-scale latency benchmark (s_dim=64, a_dim=29, 4 cells, z_dim=16, hid=32) */
    gt_tissue_t *g1 = gt_tissue_create(64, 29, 4, 16, 32, 2048, 42ULL);
    assert(g1 != NULL);
    float gs[64] = {0}, ga[29] = {0};
    for (int step = 0; step < 128; step++) {
        gs[0] = (float)step * 0.002f;
        gt_tissue_step(g1, gs, gs[0], 0.0f, ga);
    }
    double t0_us = now_us();
    for (int i = 0; i < 1000; i++) gt_tissue_step(g1, gs, 0.5f, 0.0f, ga);
    double step_us = (now_us() - t0_us) / 1000.0;

    t0_us = now_us();
    gt_tissue_plasticity_step(g1, 24, 1.5e-3f, 0.05f, 4, 1);
    double plast_ms = (now_us() - t0_us) / 1000.0;

    printf("G1-scale (64->4x16->29, hid=32): live_step=%.1f us | bg_plasticity_cycle(4 cells + 6 juncs + H=4 BPTT)=%.2f ms\n",
           step_us, plast_ms);
    assert(step_us < 250.0);
    gt_tissue_destroy(g1);
    printf("ALL GAP-JUNCTION TISSUE TESTS PASSED\n");
    return 0;
}
