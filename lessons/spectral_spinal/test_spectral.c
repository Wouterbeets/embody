/*
 * test_spectral.c — Unit tests + latency benchmarks + continuous-control learning check
 * for spectral_spinal.h.
 */
#define _POSIX_C_SOURCE 200809L
#include "spectral_spinal.h"
#include <assert.h>
#include <time.h>

static double now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e6 + (double)ts.tv_nsec * 1e-3;
}

int main(void) {
    /* 1. Continuous 2D double-integrator reaching test (no resets!)
     *    s = [x, vx, y, vy], a = [ax, ay] in [-1, 1]
     *    Goal: drive (x, y) toward (+0.8, -0.5) using ONLY learned spectral phi(s,a),
     *    linear Q(s,a) = <phi, eta>, and analytical PG spinal actor! */
    sp_agent_t *ag = sp_agent_create(4, 2, 32, 24, 2048, 1.0f, 12345ULL);
    assert(ag != NULL);

    float s[4] = {0.0f, 0.0f, 0.0f, 0.0f};
    float sn[4], a[2];
    const float gx = 0.8f, gy = -0.5f;

    /* Collect 600 exploratory transitions in ONE unbroken trajectory */
    for (int t = 0; t < 600; t++) {
        a[0] = sp_clampf(sp_rng_normal(&ag->spec.rng), -1.0f, 1.0f);
        a[1] = sp_clampf(sp_rng_normal(&ag->spec.rng), -1.0f, 1.0f);
        sn[1] = sp_clampf(0.85f * s[1] + 0.25f * a[0], -2.0f, 2.0f);
        sn[3] = sp_clampf(0.85f * s[3] + 0.25f * a[1], -2.0f, 2.0f);
        sn[0] = sp_clampf(s[0] + 0.2f * sn[1], -1.5f, 1.5f);
        sn[2] = sp_clampf(s[2] + 0.2f * sn[3], -1.5f, 1.5f);
        float dx = sn[0] - gx, dy = sn[2] - gy;
        float r = -(dx * dx + dy * dy);
        sp_agent_push(ag, s, a, sn, r);
        memcpy(s, sn, sizeof(s));
    }

    float loss0 = sp_agent_train_spectral(ag, 32, 3e-3f, 1e-3f);
    float loss1 = loss0;
    for (int step = 0; step < 120; step++) {
        loss1 = sp_agent_train_spectral(ag, 32, 3e-3f, 1e-3f);
    }
    assert(isfinite(loss1));
    assert(loss1 < loss0);

    /* Online collect + learn cycles (like a real unbroken robot life) */
    for (int round = 0; round < 10; round++) {
        assert(sp_agent_fit_q(ag, 0.85f, 512) == 0);
        for (int u = 0; u < 30; u++) {
            float obj = sp_agent_train_actor(ag, 32, 4e-3f, 0.05f);
            assert(isfinite(obj));
        }
        /* Collect 120 fresh on-policy exploratory transitions */
        for (int t = 0; t < 120; t++) {
            sp_agent_act(ag, s, 0.25f, a);
            sn[1] = sp_clampf(0.85f * s[1] + 0.25f * a[0], -2.0f, 2.0f);
            sn[3] = sp_clampf(0.85f * s[3] + 0.25f * a[1], -2.0f, 2.0f);
            sn[0] = sp_clampf(s[0] + 0.2f * sn[1], -1.5f, 1.5f);
            sn[2] = sp_clampf(s[2] + 0.2f * sn[3], -1.5f, 1.5f);
            float dx = sn[0] - gx, dy = sn[2] - gy;
            sp_agent_push(ag, s, a, sn, -(dx * dx + dy * dy));
            memcpy(s, sn, sizeof(s));
        }
        for (int step = 0; step < 30; step++) {
            loss1 = sp_agent_train_spectral(ag, 32, 2e-3f, 1e-3f);
        }
    }
    assert(sp_agent_fit_q(ag, 0.85f, 512) == 0);
    for (int u = 0; u < 40; u++) sp_agent_train_actor(ag, 32, 3e-3f, 0.0f);

    /* Evaluate learned spinal actor starting far from goal */
    float eval_s[4] = {-0.7f, 0.0f, 0.6f, 0.0f};
    float dist0 = sqrtf((eval_s[0] - gx) * (eval_s[0] - gx) + (eval_s[2] - gy) * (eval_s[2] - gy));
    for (int t = 0; t < 40; t++) {
        sp_agent_act(ag, eval_s, 0.0f, a);
        eval_s[1] = sp_clampf(0.85f * eval_s[1] + 0.25f * a[0], -2.0f, 2.0f);
        eval_s[3] = sp_clampf(0.85f * eval_s[3] + 0.25f * a[1], -2.0f, 2.0f);
        eval_s[0] = sp_clampf(eval_s[0] + 0.2f * eval_s[1], -1.5f, 1.5f);
        eval_s[2] = sp_clampf(eval_s[2] + 0.2f * eval_s[3], -1.5f, 1.5f);
    }
    float dist1 = sqrtf((eval_s[0] - gx) * (eval_s[0] - gx) + (eval_s[2] - gy) * (eval_s[2] - gy));
    printf("2D control test: spectral_loss %.3f -> %.3f | dist %.3f -> %.3f\n", loss0, loss1, dist0, dist1);
    assert(dist1 < dist0 * 0.55f);

    /* 2. Atomic save/load round-trip test */
    const char *wpath = "/tmp/test_spinal_actor.bin";
    assert(sp_agent_save_actor(ag, wpath) == 0);
    float a_before[2], a_after[2];
    sp_agent_act(ag, eval_s, 0.0f, a_before);
    sp_agent_t *ag2 = sp_agent_create(4, 2, 32, 24, 64, 1.0f, 999ULL);
    assert(sp_agent_load_actor(ag2, wpath) == 0);
    sp_agent_act(ag2, eval_s, 0.0f, a_after);
    assert(fabsf(a_before[0] - a_after[0]) < 1e-6f && fabsf(a_before[1] - a_after[1]) < 1e-6f);
    remove(wpath);
    sp_agent_destroy(ag2);
    sp_agent_destroy(ag);

    /* 3. Humanoid-scale latency benchmark (s_dim=64, a_dim=29, hid=64, feat=32) */
    sp_agent_t *g1 = sp_agent_create(64, 29, 64, 32, 2048, 1.0f, 42ULL);
    assert(g1 != NULL);
    float gs[64] = {0}, gsn[64] = {0}, ga[29] = {0};
    for (int t = 0; t < 256; t++) {
        gs[0] = (float)t * 0.001f;
        gsn[0] = gs[0] + 0.002f;
        sp_agent_push(g1, gs, ga, gsn, 0.1f);
    }
    double t0 = now_us();
    for (int i = 0; i < 1000; i++) sp_agent_act(g1, gs, 0.0f, ga);
    double fwd_us = (now_us() - t0) / 1000.0;

    t0 = now_us();
    sp_agent_train_spectral(g1, 32, 1e-3f, 1e-3f);
    double spec_ms = (now_us() - t0) / 1000.0;

    t0 = now_us();
    assert(sp_agent_fit_q(g1, 0.95f, 256) == 0);
    double fit_ms = (now_us() - t0) / 1000.0;

    t0 = now_us();
    sp_agent_train_actor(g1, 32, 1e-3f, 0.1f);
    double pg_ms = (now_us() - t0) / 1000.0;

    t0 = now_us();
    float best_cem = sp_agent_act_cem(g1, gs, NULL, 0.3f, 0.2f, 48, 8, 2, ga);
    double cem_ms = (now_us() - t0) / 1000.0;

    printf("G1-scale (64->64->64->29, feat=32): act=%.1f us | spec_step=%.2f ms | fit_q=%.2f ms | actor_pg=%.2f ms | cem=%.2f ms (best=%.3f)\n",
           fwd_us, spec_ms, fit_ms, pg_ms, cem_ms, best_cem);
    assert(fwd_us < 200.0);
    sp_agent_destroy(g1);
    printf("ALL SPECTRAL SPINAL TESTS PASSED\n");
    return 0;
}
