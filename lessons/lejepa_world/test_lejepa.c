/*
 * test_lejepa.c — Math, anti-collapse, Violation-of-Expectation surprise,
 * goal-conditioned & reward CEM planning, differentiable imagination actor,
 * few-shot Platonic probing, and G1-scale latency tests for lejepa_world.h.
 */
#define _POSIX_C_SOURCE 200809L
#include "lejepa_world.h"
#include <assert.h>
#include <time.h>

static double now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e6 + (double)ts.tv_nsec * 1e-3;
}

static void step_2d(const float s[4], const float a[2], float sn[4]) {
    sn[1] = lewm_clampf(0.85f * s[1] + 0.25f * a[0], -2.0f, 2.0f);
    sn[3] = lewm_clampf(0.85f * s[3] + 0.25f * a[1], -2.0f, 2.0f);
    sn[0] = lewm_clampf(s[0] + 0.2f * sn[1], -1.5f, 1.5f);
    sn[2] = lewm_clampf(s[2] + 0.2f * sn[3], -1.5f, 1.5f);
}

static void test_sigreg_grad_and_gaussianity(void) {
    const int B = 16, D = 6, M = 16;
    float Z[16 * 6], dZ[16 * 6];
    lewm_rng_t r;
    lewm_rng_seed(&r, 777ULL);
    for (int i = 0; i < B * D; i++) Z[i] = 0.6f * lewm_rng_normal(&r) + 0.4f;

    memset(dZ, 0, sizeof(dZ));
    lewm_rng_t r1;
    lewm_rng_seed(&r1, 9999ULL);
    float f0 = lewm_sigreg_loss_and_grad(Z, B, D, M, &r1, dZ, 1.0f);
    assert(isfinite(f0) && f0 > 0.0f);

    /* Central finite-difference check across all entries */
    float max_err = 0.0f, max_g = 0.0f;
    const float eps = 1e-3f;
    for (int idx = 0; idx < B * D; idx++) {
        float orig = Z[idx];
        lewm_rng_t rp, rm;
        lewm_rng_seed(&rp, 9999ULL);
        Z[idx] = orig + eps;
        float fp = lewm_sigreg_loss_and_grad(Z, B, D, M, &rp, NULL, 1.0f);
        lewm_rng_seed(&rm, 9999ULL);
        Z[idx] = orig - eps;
        float fm = lewm_sigreg_loss_and_grad(Z, B, D, M, &rm, NULL, 1.0f);
        Z[idx] = orig;

        float fd = (fp - fm) / (2.0f * eps);
        float err = fabsf(fd - dZ[idx]);
        if (err > max_err) max_err = err;
        if (fabsf(dZ[idx]) > max_g) max_g = fabsf(dZ[idx]);
    }
    printf("SIGReg grad check: f0=%.4f | max_abs_err=%.6f (max_g=%.4f)\n", f0, max_err, max_g);
    assert(max_err < 2e-3f);

    /* Prove SIGReg rescues a collapsed + shifted batch toward N(0, I_D) */
    const int Bc = 64, Dc = 8;
    float Zc[64 * 8], dZc[64 * 8];
    for (int b = 0; b < Bc; b++) {
        for (int d = 0; d < Dc; d++) {
            Zc[b * Dc + d] = 1.5f + 0.05f * lewm_rng_normal(&r);
        }
    }
    lewm_rng_t r_opt;
    lewm_rng_seed(&r_opt, 123ULL);
    float s_init = lewm_sigreg_loss_and_grad(Zc, Bc, Dc, 64, &r_opt, NULL, 1.0f);
    float s_end = s_init;
    for (int step = 0; step < 250; step++) {
        memset(dZc, 0, sizeof(dZc));
        s_end = lewm_sigreg_loss_and_grad(Zc, Bc, Dc, 64, &r_opt, dZc, 1.0f);
        for (int i = 0; i < Bc * Dc; i++) Zc[i] -= 0.25f * dZc[i];
    }
    float mean_abs = 0.0f, std_avg = 0.0f;
    for (int d = 0; d < Dc; d++) {
        float mu = 0.0f, v = 0.0f;
        for (int b = 0; b < Bc; b++) mu += Zc[b * Dc + d];
        mu /= (float)Bc;
        for (int b = 0; b < Bc; b++) {
            float e = Zc[b * Dc + d] - mu;
            v += e * e;
        }
        mean_abs += fabsf(mu);
        std_avg += sqrtf(v / (float)Bc);
    }
    mean_abs /= (float)Dc;
    std_avg /= (float)Dc;
    printf("SIGReg anti-collapse: loss %.3f -> %.3f | mean_abs=%.3f | avg_std=%.3f\n",
           s_init, s_end, mean_abs, std_avg);
    assert(s_end < s_init * 0.1f);
    assert(mean_abs < 0.15f && std_avg > 0.75f && std_avg < 1.25f);
}

static void test_leworldmodel_control_surprise_and_probe(void) {
    /* 2D double-integrator unbroken life (zero resets) */
    lewm_agent_t *ag = lewm_agent_create(4, 2, 32, 16, 2048, 1.0f, 42ULL);
    assert(ag != NULL);

    float s[4] = {0.0f, 0.0f, 0.0f, 0.0f};
    float sn[4], a[2];
    const float gx = 0.8f, gy = -0.5f;
    const float s_goal[4] = {gx, 0.0f, gy, 0.0f};

    /* Collect 800 exploratory transitions in ONE unbroken trajectory */
    for (int t = 0; t < 800; t++) {
        a[0] = lewm_clampf(lewm_rng_normal(&ag->rng), -1.0f, 1.0f);
        a[1] = lewm_clampf(lewm_rng_normal(&ag->rng), -1.0f, 1.0f);
        step_2d(s, a, sn);
        float dx = sn[0] - gx, dy = sn[2] - gy;
        lewm_agent_push(ag, s, a, sn, -(dx * dx + dy * dy));
        memcpy(s, sn, sizeof(s));
    }

    float l0 = lewm_agent_train_world(ag, 32, 3e-3f, 0.05f, 48);
    float pred0 = lewm_agent_last_pred_loss(ag);
    float l1 = l0;
    for (int step = 0; step < 350; step++) {
        l1 = lewm_agent_train_world(ag, 32, 3e-3f, 0.05f, 48);
    }
    float pred1 = lewm_agent_last_pred_loss(ag);
    float sig1 = lewm_agent_last_sigreg_loss(ag);

    /* Check non-collapse of learned latent embeddings across buffer */
    float z[16], z_mean[16] = {0}, z_var[16] = {0};
    const int Nchk = 128;
    for (int i = 0; i < Nchk; i++) {
        lewm_agent_encode(ag, ag->buf_s + (size_t)i * 4, z);
        for (int d = 0; d < 16; d++) z_mean[d] += z[d];
    }
    for (int d = 0; d < 16; d++) z_mean[d] /= (float)Nchk;
    for (int i = 0; i < Nchk; i++) {
        lewm_agent_encode(ag, ag->buf_s + (size_t)i * 4, z);
        for (int d = 0; d < 16; d++) {
            float e = z[d] - z_mean[d];
            z_var[d] += e * e;
        }
    }
    float avg_std = 0.0f;
    for (int d = 0; d < 16; d++) avg_std += sqrtf(z_var[d] / (float)Nchk);
    avg_std /= 16.0f;
    printf("LeWM train: total %.3f -> %.3f | pred %.4f -> %.4f | sigreg=%.3f | latent_std=%.3f\n",
           l0, l1, pred0, pred1, sig1, avg_std);
    assert(isfinite(l1) && pred1 < pred0 * 0.5f);
    assert(avg_std > 0.6f && avg_std < 1.5f);

    /* Violation-of-Expectation / Surprise check */
    float surp_norm_sum = 0.0f;
    for (int i = 0; i < 64; i++) {
        float zs = 0.0f;
        surp_norm_sum += lewm_agent_surprise(
            ag, ag->buf_s + (size_t)i * 4, ag->buf_a + (size_t)i * 2,
            ag->buf_sn + (size_t)i * 4, 1, &zs
        );
    }
    float surp_norm = surp_norm_sum / 64.0f;
    /* Physically implausible transition: teleport from (0,0) to (-1.2, +1.2) in 1 tick */
    float s_imp0[4] = {0.0f, 0.0f, 0.0f, 0.0f};
    float a_imp[2] = {0.0f, 0.0f};
    float s_imp1[4] = {-1.2f, 1.5f, 1.2f, -1.5f};
    float z_anom = 0.0f;
    float surp_anom = lewm_agent_surprise(ag, s_imp0, a_imp, s_imp1, 0, &z_anom);
    printf("Violation-of-Expectation: normal_mse=%.4f | anomaly_mse=%.4f (z=%.2f)\n",
           surp_norm, surp_anom, z_anom);
    assert(surp_anom > surp_norm * 5.0f && z_anom > 3.0f);

    /* Few-shot Platonic linear probe: recover physical (x, y) from just 16 frozen latents */
    float Zp[16 * 16], Yp[16 * 2], Wp[17 * 2];
    for (int i = 0; i < 16; i++) {
        int idx = i * 40;
        const float *si = ag->buf_s + (size_t)idx * 4;
        lewm_agent_encode(ag, si, Zp + i * 16);
        Yp[i * 2 + 0] = si[0];
        Yp[i * 2 + 1] = si[2];
    }
    assert(lewm_fit_linear_probe(Zp, Yp, 16, 16, 2, 0.5f, Wp) == 0);
    float probe_err = 0.0f;
    for (int i = 0; i < 64; i++) {
        int idx = 100 + i * 7;
        const float *si = ag->buf_s + (size_t)idx * 4;
        lewm_agent_encode(ag, si, z);
        float px = Wp[16 * 2 + 0], py = Wp[16 * 2 + 1];
        for (int d = 0; d < 16; d++) {
            px += Wp[d * 2 + 0] * z[d];
            py += Wp[d * 2 + 1] * z[d];
        }
        float ex = px - si[0], ey = py - si[2];
        probe_err += sqrtf(ex * ex + ey * ey);
    }
    probe_err /= 64.0f;
    printf("Few-shot Platonic probe (N=16 pairs -> 64 unseen): mean pos error=%.3f\n", probe_err);
    assert(probe_err < 0.25f);

    /* Goal-conditioned multi-step CEM planning (ZERO reward function, pure LeWM Eq. 4-5!) */
    float eval_g[4] = {-0.7f, 0.0f, 0.6f, 0.0f};
    float gdist0 = sqrtf((eval_g[0] - gx) * (eval_g[0] - gx) + (eval_g[2] - gy) * (eval_g[2] - gy));
    for (int t = 0; t < 40; t++) {
        lewm_agent_plan_goal_cem(ag, eval_g, s_goal, NULL, 5, 0.6f, 48, 8, 3, a);
        step_2d(eval_g, a, sn);
        memcpy(eval_g, sn, sizeof(eval_g));
    }
    float gdist1 = sqrtf((eval_g[0] - gx) * (eval_g[0] - gx) + (eval_g[2] - gy) * (eval_g[2] - gy));
    printf("Goal-conditioned LeWM CEM (reward-free!): dist %.3f -> %.3f\n", gdist0, gdist1);
    assert(gdist1 < gdist0 * 0.45f);

    /* Reward + Fitted-V + Multi-step Reward CEM + Online Imagination Spinal Actor */
    assert(lewm_agent_fit_value(ag, 0.90f, 512) == 0);
    float eval_rc[4] = {-0.7f, 0.0f, 0.6f, 0.0f};
    float rcdist0 = sqrtf((eval_rc[0] - gx) * (eval_rc[0] - gx) + (eval_rc[2] - gy) * (eval_rc[2] - gy));
    for (int t = 0; t < 40; t++) {
        lewm_agent_plan_reward_cem(ag, eval_rc, NULL, 5, 0.90f, 0.6f, 48, 8, 3, a);
        step_2d(eval_rc, a, sn);
        memcpy(eval_rc, sn, sizeof(eval_rc));
    }
    float rcdist1 = sqrtf((eval_rc[0] - gx) * (eval_rc[0] - gx) + (eval_rc[2] - gy) * (eval_rc[2] - gy));
    printf("Reward+Value LeWM CEM (H=5): dist %.3f -> %.3f\n", rcdist0, rcdist1);
    assert(rcdist1 < rcdist0 * 0.45f);

    /* Online collect + learn cycles (unbroken robot life, like test_spectral.c) */
    for (int round = 0; round < 6; round++) {
        assert(lewm_agent_fit_value(ag, 0.90f, 512) == 0);
        for (int u = 0; u < 30; u++) {
            float obj = lewm_agent_train_actor(ag, 32, 3e-3f, 0.90f);
            assert(isfinite(obj));
        }
        for (int t = 0; t < 120; t++) {
            lewm_agent_act(ag, s, 0.25f, a);
            step_2d(s, a, sn);
            float dx = sn[0] - gx, dy = sn[2] - gy;
            lewm_agent_push(ag, s, a, sn, -(dx * dx + dy * dy));
            memcpy(s, sn, sizeof(s));
        }
        for (int step = 0; step < 30; step++) {
            lewm_agent_train_world(ag, 32, 2e-3f, 0.05f, 48);
        }
    }
    assert(lewm_agent_fit_value(ag, 0.90f, 512) == 0);
    for (int u = 0; u < 60; u++) lewm_agent_train_actor(ag, 32, 3e-3f, 0.90f);

    float eval_a[4] = {-0.7f, 0.0f, 0.6f, 0.0f};
    float adist0 = sqrtf((eval_a[0] - gx) * (eval_a[0] - gx) + (eval_a[2] - gy) * (eval_a[2] - gy));
    for (int t = 0; t < 40; t++) {
        lewm_agent_act(ag, eval_a, 0.0f, a);
        step_2d(eval_a, a, sn);
        memcpy(eval_a, sn, sizeof(eval_a));
    }
    float adist1 = sqrtf((eval_a[0] - gx) * (eval_a[0] - gx) + (eval_a[2] - gy) * (eval_a[2] - gy));
    printf("Imagination Spinal Actor (4 us MLP): dist %.3f -> %.3f\n", adist0, adist1);
    assert(adist1 < adist0 * 0.55f);

    /* Atomic actor & world save/load round-trip */
    const char *apath = "/tmp/test_lewm_actor.bin";
    const char *wpath = "/tmp/test_lewm_world.bin";
    assert(lewm_agent_save_actor(ag, apath) == 0);
    assert(lewm_agent_save_world(ag, wpath) == 0);
    float a_before[2], a_after[2], z_before[16], z_after[16];
    lewm_agent_act(ag, eval_a, 0.0f, a_before);
    lewm_agent_encode(ag, eval_a, z_before);

    lewm_agent_t *ag2 = lewm_agent_create(4, 2, 32, 16, 64, 1.0f, 999ULL);
    assert(lewm_agent_load_actor(ag2, apath) == 0);
    lewm_agent_act(ag2, eval_a, 0.0f, a_after);
    assert(fabsf(a_before[0] - a_after[0]) < 1e-6f && fabsf(a_before[1] - a_after[1]) < 1e-6f);
    assert(lewm_agent_load_world(ag2, wpath) == 0);
    lewm_agent_encode(ag2, eval_a, z_after);
    for (int d = 0; d < 16; d++) assert(fabsf(z_before[d] - z_after[d]) < 1e-6f);
    remove(apath);
    remove(wpath);
    lewm_agent_destroy(ag2);
    lewm_agent_destroy(ag);
}

static void bench_g1_scale(void) {
    lewm_agent_t *g1 = lewm_agent_create(64, 29, 64, 32, 2048, 1.0f, 42ULL);
    assert(g1 != NULL);
    float gs[64] = {0}, gsn[64] = {0}, ga[29] = {0}, gg[64] = {0};
    gg[0] = 0.8f;
    for (int t = 0; t < 256; t++) {
        gs[0] = (float)t * 0.002f;
        gsn[0] = gs[0] + 0.002f;
        lewm_agent_push(g1, gs, ga, gsn, gs[0]);
    }

    double t0 = now_us();
    for (int i = 0; i < 1000; i++) lewm_agent_act(g1, gs, 0.0f, ga);
    double act_us = (now_us() - t0) / 1000.0;

    float zs = 0.0f;
    t0 = now_us();
    for (int i = 0; i < 1000; i++) lewm_agent_surprise(g1, gs, ga, gsn, 0, &zs);
    double surp_us = (now_us() - t0) / 1000.0;

    t0 = now_us();
    lewm_agent_train_world(g1, 32, 1e-3f, 0.05f, 64);
    double world_ms = (now_us() - t0) / 1000.0;

    t0 = now_us();
    assert(lewm_agent_fit_value(g1, 0.92f, 256) == 0);
    double fit_ms = (now_us() - t0) / 1000.0;

    t0 = now_us();
    lewm_agent_train_actor(g1, 32, 1e-3f, 0.92f);
    double actor_ms = (now_us() - t0) / 1000.0;

    t0 = now_us();
    lewm_agent_plan_reward_cem(g1, gs, NULL, 4, 0.92f, 0.35f, 48, 8, 2, ga);
    double rcem_ms = (now_us() - t0) / 1000.0;

    t0 = now_us();
    lewm_agent_plan_goal_cem(g1, gs, gg, NULL, 4, 0.35f, 48, 8, 2, ga);
    double gcem_ms = (now_us() - t0) / 1000.0;

    printf("G1-scale (64->64->64->29, z=32): act=%.1f us | surprise=%.1f us | train_world=%.2f ms | fit_val=%.2f ms | actor_img=%.2f ms | rew_cem(H=4)=%.2f ms | goal_cem(H=4)=%.2f ms\n",
           act_us, surp_us, world_ms, fit_ms, actor_ms, rcem_ms, gcem_ms);
    assert(act_us < 200.0);
    lewm_agent_destroy(g1);
}

int main(void) {
    test_sigreg_grad_and_gaussianity();
    test_leworldmodel_control_surprise_and_probe();
    bench_g1_scale();
    printf("ALL LEJEPA WORLD MODEL TESTS PASSED\n");
    return 0;
}
