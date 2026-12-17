/*
 * test_jepa_predict.c — 100-seed, TWO-DOMAIN verification & ablation suite
 *
 * Tests the exact same jepa_predict.h binary across:
 *   1. Core contracts: valid=0 rejection, residual step-0 persistence, save/load, async pthread safety
 *   2. Domain A (Control / Physics): 100 seeds — prequential competence vs persistence & shuffled action,
 *      plus 3-arm counterfactual shooting ablation (random vs untrained predictor vs trained predictor)
 *   3. Domain B (Non-robotic Web/SaaS Traffic & Checkout Funnel): 100 seeds — prequential competence,
 *      action causality, unsupervised latency-outage surprise detection, and intervention ablation
 *   4. Throughput microbenchmark (encode/predict latency & train_step latency)
 */
#define _POSIX_C_SOURCE 200809L
#define JEPAP_IMPLEMENTATION
#include "jepa_predict.h"

#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <time.h>
#include <string.h>

static int cmp_float(const void *a, const void *b) {
    float fa = *(const float *)a, fb = *(const float *)b;
    return (fa > fb) - (fa < fb);
}

static float median_f(float *arr, int n) {
    float *tmp = (float *)malloc((size_t)n * sizeof(float));
    memcpy(tmp, arr, (size_t)n * sizeof(float));
    qsort(tmp, (size_t)n, sizeof(float), cmp_float);
    float m = tmp[n / 2];
    free(tmp);
    return m;
}

static double now_sec(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

/* ---------- Test 1: Core contracts ---------- */
static int test_core_contracts(void) {
    jp_model_t *m = jp_create(6, 2, 8, 24, 256, 7);
    if (!m) { fprintf(stderr, "FAIL: jp_create\n"); return 1; }

    float obs[6] = {0.2f, -0.4f, 0.1f, 0.5f, -0.3f, 0.8f};
    float nxt[6] = {0.25f, -0.35f, 0.12f, 0.48f, -0.25f, 0.75f};
    float act[2] = {0.5f, -0.5f};
    float z0[8], zhat[8];

    /* Residual init must start close to persistence */
    jp_encode(m, obs, z0);
    jp_predict(m, z0, act, zhat);
    float diff = jp_mse_vec(z0, zhat, 8);
    if (diff > 0.05f) {
        fprintf(stderr, "FAIL: step-0 residual too far from persistence (%f)\n", diff);
        return 1;
    }

    /* No-evidence stillness test: motionless obs + zero act must report 0.0, NEVER 1.0 */
    jp_model_t *m_still = jp_create(6, 2, 8, 24, 64, 11);
    float zero_act[2] = {0.0f, 0.0f};
    jp_metrics_t rs = jp_learn(m_still, obs, zero_act, obs, 1);
    if (fabsf(rs.competence) > 1e-6f || fabsf(rs.action_gain) > 1e-6f) {
        fprintf(stderr, "FAIL: motionless transition lied (comp=%f, again=%f)\n", rs.competence, rs.action_gain);
        return 1;
    }
    jp_destroy(m_still);

    /* valid=0 and non-finite inputs MUST be rejected without poisoning EMAs or transitions */
    jp_metrics_t r0 = jp_learn(m, obs, act, nxt, 0);
    if (r0.valid_accepted != 0 || r0.transitions != 0) {
        fprintf(stderr, "FAIL: invalid transition was accepted\n");
        return 1;
    }
    float nan_obs[6] = {NAN, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f};
    float inf_act[2] = {INFINITY, 0.0f};
    jp_metrics_t rn1 = jp_learn(m, nan_obs, act, nxt, 1);
    jp_metrics_t rn2 = jp_learn(m, obs, inf_act, nxt, 1);
    if (rn1.valid_accepted != 0 || rn2.valid_accepted != 0 || rn2.transitions != 0) {
        fprintf(stderr, "FAIL: non-finite transition was accepted\n");
        return 1;
    }
    jp_metrics_t r1 = jp_learn(m, obs, act, nxt, 1);
    if (r1.valid_accepted != 1 || r1.transitions != 1 || !isfinite(r1.competence)) {
        fprintf(stderr, "FAIL: valid transition not accepted cleanly\n");
        return 1;
    }

    /* /dev/full or unwritable path must fail jp_save cleanly */
    if (jp_save(m, "/dev/full") == 0) {
        fprintf(stderr, "FAIL: jp_save(/dev/full) falsely succeeded\n");
        return 1;
    }

    /* Async thread safety: concurrent encode/predict/learn/load while background trainer runs */
    jp_rng_t rng = {123};
    for (int i = 0; i < 40; i++) {
        for (int j = 0; j < 6; j++) { obs[j] = jp_gauss(&rng) * 0.5f; nxt[j] = obs[j] + 0.1f * jp_gauss(&rng); }
        act[0] = jp_gauss(&rng); act[1] = jp_gauss(&rng);
        jp_learn(m, obs, act, nxt, 1);
    }
    const char *path = "/tmp/test_jepa_predict.bin";
    if (jp_save(m, path) != 0) { fprintf(stderr, "FAIL: save\n"); return 1; }
    if (jp_start_async(m, 16, 2e-3f, 0.05f, 500) != 0) {
        fprintf(stderr, "FAIL: start_async\n"); return 1;
    }
    for (int i = 0; i < 40; i++) {
        jp_encode(m, obs, z0);
        jp_predict(m, z0, act, zhat);
        jp_learn(m, obs, act, nxt, 1);
        if (i == 20 && jp_load(m, path) != 0) {
            fprintf(stderr, "FAIL: concurrent jp_load during async\n"); return 1;
        }
        struct timespec ts = {0, 500000L};
        nanosleep(&ts, NULL);
    }
    jp_stop_async(m);
    jp_metrics_t st = jp_stats(m);
    if (st.iters == 0 || !isfinite(st.competence)) { fprintf(stderr, "FAIL: async stats\n"); return 1; }

    if (jp_save(m, path) != 0) { fprintf(stderr, "FAIL: final save\n"); return 1; }
    jp_encode(m, obs, z0);
    jp_model_t *m2 = jp_create(6, 2, 8, 24, 256, 999);
    if (jp_load(m2, path) != 0) { fprintf(stderr, "FAIL: load\n"); return 1; }
    jp_encode(m2, obs, zhat);
    if (jp_mse_vec(z0, zhat, 8) > 1e-10f) {
        fprintf(stderr, "FAIL: save/load mismatch\n"); return 1;
    }
    remove(path);
    jp_destroy(m);
    jp_destroy(m2);
    printf("[PASS] Test 1: core contracts (no-evidence=0, NaN rejected, /dev/full rejected, concurrent async+load race-free, iters=%llu)\n",
           (unsigned long long)st.iters);
    return 0;
}

/* ---------- Domain A: 2D Nonlinear Control Physics (100 seeds) ---------- */
static void phys_step(float s[4], const float a[2], float sn[4]) {
    float dt = 0.15f;
    float vx = s[2] + (a[0] - 0.18f * s[2] - 0.08f * sinf(s[0])) * dt;
    float vy = s[3] + (a[1] - 0.18f * s[3] - 0.08f * sinf(s[1])) * dt;
    float x = s[0] + vx * dt;
    float y = s[1] + vy * dt;
    if (x > 2.0f) { x = 2.0f; vx *= -0.3f; }
    if (x < -2.0f) { x = -2.0f; vx *= -0.3f; }
    if (y > 2.0f) { y = 2.0f; vy *= -0.3f; }
    if (y < -2.0f) { y = -2.0f; vy *= -0.3f; }
    sn[0] = x; sn[1] = y; sn[2] = vx; sn[3] = vy;
}

/* Pure counterfactual 8-step shooting (2-phase [a0, a1] so it can accelerate then brake)
 * using ONLY encode() & predict() */
static float eval_phys_shooting(jp_model_t *m, uint64_t seed, int random_only) {
    jp_rng_t rng = {seed ^ 0xBEEF1234ULL};
    float goal[4] = {0.0f, 0.0f, 0.0f, 0.0f};
    float zg[8];
    if (m) jp_encode(m, goal, zg);

    float s[4] = {
        (jp_uniform(&rng) > 0.5f ? 1.0f : -1.0f) * (0.9f + 0.5f * jp_uniform(&rng)),
        (jp_uniform(&rng) > 0.5f ? 1.0f : -1.0f) * (0.9f + 0.5f * jp_uniform(&rng)),
        0.0f, 0.0f
    };
    for (int t = 0; t < 50; t++) {
        float best_a[2] = {0.0f, 0.0f};
        if (random_only || !m) {
            best_a[0] = 2.0f * jp_uniform(&rng) - 1.0f;
            best_a[1] = 2.0f * jp_uniform(&rng) - 1.0f;
        } else {
            float z[8], zc[8], zn[8];
            jp_encode(m, s, z);
            float best_cost = 1e30f;
            for (int c = 0; c < 48; c++) {
                float a0[2] = {2.0f * jp_uniform(&rng) - 1.0f, 2.0f * jp_uniform(&rng) - 1.0f};
                float a1[2] = {2.0f * jp_uniform(&rng) - 1.0f, 2.0f * jp_uniform(&rng) - 1.0f};
                memcpy(zc, z, sizeof(zc));
                for (int h = 0; h < 8; h++) {
                    jp_predict(m, zc, (h < 4) ? a0 : a1, zn);
                    memcpy(zc, zn, sizeof(zc));
                }
                float cost = jp_mse_vec(zc, zg, 8);
                if (cost < best_cost) { best_cost = cost; best_a[0] = a0[0]; best_a[1] = a0[1]; }
            }
        }
        float sn[4];
        phys_step(s, best_a, sn);
        memcpy(s, sn, sizeof(s));
    }
    return sqrtf(s[0] * s[0] + s[1] * s[1]);
}

static float eval_phys_pd(uint64_t seed) {
    jp_rng_t rng = {seed ^ 0xBEEF1234ULL};
    float s[4] = {
        (jp_uniform(&rng) > 0.5f ? 1.0f : -1.0f) * (0.9f + 0.5f * jp_uniform(&rng)),
        (jp_uniform(&rng) > 0.5f ? 1.0f : -1.0f) * (0.9f + 0.5f * jp_uniform(&rng)),
        0.0f, 0.0f
    };
    for (int t = 0; t < 50; t++) {
        float a[2] = {-s[0] - 2.0f * s[2], -s[1] - 2.0f * s[3]};
        for (int k = 0; k < 2; k++) { if (a[k] > 1.0f) a[k] = 1.0f; if (a[k] < -1.0f) a[k] = -1.0f; }
        float sn[4];
        phys_step(s, a, sn);
        memcpy(s, sn, sizeof(s));
    }
    return sqrtf(s[0] * s[0] + s[1] * s[1]);
}

static int test_domain_a_physics_100(void) {
    const int SEEDS = 100;
    float comp[100], again[100], comp_ns[100], d_rand[100], d_untr[100], d_ns[100], d_tr[100], d_pd[100];
    int comp_ok = 0, again_ok = 0, succ_rand = 0, succ_untr = 0, succ_ns = 0, succ_tr = 0, succ_pd = 0;

    for (int i = 0; i < SEEDS; i++) {
        uint64_t seed = (uint64_t)(i + 1);
        jp_model_t *m    = jp_create(4, 2, 8, 32, 1024, seed);
        jp_model_t *m_ns = jp_create(4, 2, 8, 32, 1024, seed);
        d_rand[i] = eval_phys_shooting(NULL, seed + 10000, 1);
        d_untr[i] = eval_phys_shooting(m, seed + 10000, 0);
        d_pd[i]   = eval_phys_pd(seed + 10000);
        if (d_rand[i] < 0.45f) succ_rand++;
        if (d_untr[i] < 0.45f) succ_untr++;
        if (d_pd[i]   < 0.45f) succ_pd++;

        /* Collect 300 executed exploratory transitions + train both with SIGReg & without SIGReg */
        jp_rng_t rng = {seed * 1337ULL + 7};
        float s[4] = {0.0f, 0.0f, 0.0f, 0.0f};
        for (int t = 0; t < 300; t++) {
            if (t % 30 == 0) {
                s[0] = 3.0f * jp_uniform(&rng) - 1.5f;
                s[1] = 3.0f * jp_uniform(&rng) - 1.5f;
                s[2] = 1.0f * jp_uniform(&rng) - 0.5f;
                s[3] = 1.0f * jp_uniform(&rng) - 0.5f;
            }
            float a[2] = {2.0f * jp_uniform(&rng) - 1.0f, 2.0f * jp_uniform(&rng) - 1.0f};
            float sn[4];
            phys_step(s, a, sn);
            jp_learn(m, s, a, sn, 1);
            jp_learn(m_ns, s, a, sn, 1);
            if (t >= 16) {
                jp_train_step(m,    32, 4e-3f, 0.08f);
                jp_train_step(m_ns, 32, 4e-3f, 0.00f); /* SIGReg ablation: lambda=0 */
            }
            memcpy(s, sn, sizeof(s));
        }
        /* Evaluate prequential competence on 50 fresh held-out transitions */
        float p_mse = 0.0f, per_mse = 0.0f, sh_mse = 0.0f;
        float p_ns = 0.0f, per_ns = 0.0f;
        for (int t = 0; t < 50; t++) {
            float st0[4] = {2.8f*jp_uniform(&rng)-1.4f, 2.8f*jp_uniform(&rng)-1.4f,
                            0.8f*jp_uniform(&rng)-0.4f, 0.8f*jp_uniform(&rng)-0.4f};
            float a[2] = {2.0f*jp_uniform(&rng)-1.0f, 2.0f*jp_uniform(&rng)-1.0f};
            float sn[4];
            phys_step(st0, a, sn);
            jp_metrics_t met = jp_learn(m, st0, a, sn, 1);
            p_mse += met.pred_mse; per_mse += met.persist_mse; sh_mse += met.shuffled_mse;
            jp_metrics_t mns = jp_learn(m_ns, st0, a, sn, 1);
            p_ns += mns.pred_mse; per_ns += mns.persist_mse;
        }
        comp[i]    = 1.0f - p_mse / (per_mse + 1e-6f);
        again[i]   = 1.0f - p_mse / (sh_mse + 1e-6f);
        comp_ns[i] = 1.0f - p_ns  / (per_ns + 1e-6f);
        if (comp[i] > 0.25f) comp_ok++;
        if (again[i] > 0.25f) again_ok++;

        d_tr[i] = eval_phys_shooting(m,    seed + 10000, 0);
        d_ns[i] = eval_phys_shooting(m_ns, seed + 10000, 0);
        if (d_tr[i] < 0.45f) succ_tr++;
        if (d_ns[i] < 0.45f) succ_ns++;
        jp_destroy(m);
        jp_destroy(m_ns);
    }

    printf("[DOMAIN A: Physics Control — 100 seeds + SIGReg Ablation]\n");
    printf("  Held-out competence >0.25: %d/100 (SIGReg med=%.3f | no-SIGReg med=%.3f)\n",
           comp_ok, median_f(comp, SEEDS), median_f(comp_ns, SEEDS));
    printf("  Held-out action_gain>0.25: %d/100 (median=%.3f)\n", again_ok, median_f(again, SEEDS));
    printf("  Control Ablation (success dist<0.45 | median final dist):\n");
    printf("    Random actions          : %3d/100 | median_dist=%.3f\n", succ_rand, median_f(d_rand, SEEDS));
    printf("    Untrained predictor     : %3d/100 | median_dist=%.3f\n", succ_untr, median_f(d_untr, SEEDS));
    printf("    Trained (no SIGReg)     : %3d/100 | median_dist=%.3f\n", succ_ns,   median_f(d_ns,   SEEDS));
    printf("    Trained (with SIGReg)   : %3d/100 | median_dist=%.3f\n", succ_tr,   median_f(d_tr,   SEEDS));
    printf("    Domain-known 1-line PD  : %3d/100 | median_dist=%.3f\n", succ_pd,   median_f(d_pd,   SEEDS));

    if (comp_ok < 95 || again_ok < 95 || succ_tr < 85 || succ_tr <= succ_ns) {
        fprintf(stderr, "FAIL: Domain A below 100-seed bar\n");
        return 1;
    }
    return 0;
}

/* ---------- Domain B: Non-Robotic Web / SaaS Traffic & Checkout Body (100 seeds) ----------
 * State (6-D): [req_load, cache_hit, latency_ms_norm, checkout_conv, error_rate, queue_depth]
 * Action (3-D): [cache_ttl_knob, checkout_simplification, rate_limit_shed] in [-1, 1]
 */
static void web_step(float s[6], const float a[3], float sn[6], jp_rng_t *rng, float outage) {
    float load  = s[0], cache = s[1], lat = s[2], conv = s[3], err = s[4], q = s[5];
    /* Exogenous traffic drift */
    float n_load = 0.75f * load + 0.25f * (0.2f * jp_gauss(rng));
    if (n_load > 1.5f) n_load = 1.5f;
    if (n_load < -1.5f) n_load = -1.5f;
    /* Cache hit responds to cache_ttl_knob (a[0]), hurt by high load */
    float n_cache = 0.5f * cache + 0.55f * tanhf(a[0] - 0.35f * n_load) + 0.03f * jp_gauss(rng);
    /* Queue & latency respond to load, cache hit, and rate-limit shedding (a[2]) */
    float eff_load = n_load - 0.55f * a[2] - 0.45f * n_cache;
    float n_q = 0.55f * q + 0.45f * eff_load + outage + 0.03f * jp_gauss(rng);
    float n_lat = 0.45f * lat + 0.55f * (n_q - 0.3f * n_cache + outage) + 0.03f * jp_gauss(rng);
    /* Checkout conversion boosted by checkout_simplification (a[1]), hurt by latency & excessive shedding */
    float n_conv = 0.4f * conv + 0.5f * a[1] - 0.5f * n_lat - 0.35f * fmaxf(a[2], 0.0f) + 0.03f * jp_gauss(rng);
    /* Error rate rises with queue & outage */
    float n_err = 0.4f * err + 0.55f * fmaxf(n_q, 0.0f) + 0.8f * outage + 0.02f * jp_gauss(rng);

    sn[0] = n_load; sn[1] = n_cache; sn[2] = n_lat; sn[3] = n_conv; sn[4] = n_err; sn[5] = n_q;
}

static float eval_web_interventions(jp_model_t *m, uint64_t seed, int random_only) {
    jp_rng_t rng = {seed ^ 0xCAFE5678ULL};
    /* Healthy target website state: high cache, low latency, high conversion, low errors/queue */
    float healthy[6] = {0.0f, 0.8f, -0.7f, 0.9f, -0.4f, -0.6f};
    float zh[8];
    if (m) jp_encode(m, healthy, zh);

    float s[6] = {0.9f, -0.4f, 0.8f, -0.6f, 0.7f, 0.9f};
    float total_score = 0.0f;
    for (int t = 0; t < 30; t++) {
        float best_a[3] = {0.0f, 0.0f, 0.0f};
        if (random_only || !m) {
            for (int k = 0; k < 3; k++) best_a[k] = 2.0f * jp_uniform(&rng) - 1.0f;
        } else {
            float z[8], z1[8], z2[8];
            jp_encode(m, s, z);
            float best_cost = 1e30f;
            for (int c = 0; c < 24; c++) {
                float cand[3] = {
                    2.0f * jp_uniform(&rng) - 1.0f,
                    2.0f * jp_uniform(&rng) - 1.0f,
                    2.0f * jp_uniform(&rng) - 1.0f
                };
                jp_predict(m, z, cand, z1);
                jp_predict(m, z1, cand, z2);
                float cost = 0.4f * jp_mse_vec(z1, zh, 8) + 0.6f * jp_mse_vec(z2, zh, 8);
                if (cost < best_cost) { best_cost = cost; memcpy(best_a, cand, sizeof(best_a)); }
            }
        }
        float sn[6];
        web_step(s, best_a, sn, &rng, 0.0f);
        memcpy(s, sn, sizeof(s));
        /* Domain utility: conversion - latency - errors */
        total_score += (s[3] - 0.6f * s[2] - 0.6f * s[4]);
    }
    return total_score / 30.0f;
}

static float eval_web_const(uint64_t seed) {
    jp_rng_t rng = {seed ^ 0xCAFE5678ULL};
    float s[6] = {0.9f, -0.4f, 0.8f, -0.6f, 0.7f, 0.9f};
    float best_a[3] = {1.0f, 1.0f, 0.0f};
    float total_score = 0.0f;
    for (int t = 0; t < 30; t++) {
        float sn[6];
        web_step(s, best_a, sn, &rng, 0.0f);
        memcpy(s, sn, sizeof(s));
        total_score += (s[3] - 0.6f * s[2] - 0.6f * s[4]);
    }
    return total_score / 30.0f;
}

static int test_domain_b_web_100(void) {
    const int SEEDS = 100;
    float comp[100], again[100], surp_ratio[100], u_rand[100], u_ns[100], u_tr[100], u_const[100];
    int comp_ok = 0, again_ok = 0, anom_ok = 0, beats_rand = 0, beats_rand_ns = 0;

    for (int i = 0; i < SEEDS; i++) {
        uint64_t seed = (uint64_t)(i + 1);
        jp_model_t *m    = jp_create(6, 3, 8, 32, 1024, seed);
        jp_model_t *m_ns = jp_create(6, 3, 8, 32, 1024, seed);
        jp_rng_t rng = {seed * 4242ULL + 19};
        float s[6] = {0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f};
        for (int t = 0; t < 300; t++) {
            float a[3] = {2.0f*jp_uniform(&rng)-1.0f, 2.0f*jp_uniform(&rng)-1.0f, 2.0f*jp_uniform(&rng)-1.0f};
            float sn[6];
            web_step(s, a, sn, &rng, 0.0f);
            jp_learn(m, s, a, sn, 1);
            jp_learn(m_ns, s, a, sn, 1);
            if (t >= 16) {
                jp_train_step(m,    32, 4e-3f, 0.08f);
                jp_train_step(m_ns, 32, 4e-3f, 0.00f);
            }
            memcpy(s, sn, sizeof(s));
        }

        /* Held-out prequential competence + action-conditioned predictive gain */
        float p_mse = 0.0f, per_mse = 0.0f, sh_mse = 0.0f;
        for (int t = 0; t < 40; t++) {
            float a[3] = {2.0f*jp_uniform(&rng)-1.0f, 2.0f*jp_uniform(&rng)-1.0f, 2.0f*jp_uniform(&rng)-1.0f};
            float sn[6];
            web_step(s, a, sn, &rng, 0.0f);
            jp_metrics_t met = jp_learn(m, s, a, sn, 1);
            p_mse += met.pred_mse; per_mse += met.persist_mse; sh_mse += met.shuffled_mse;
            memcpy(s, sn, sizeof(s));
        }
        comp[i]  = 1.0f - p_mse / (per_mse + 1e-6f);
        again[i] = 1.0f - p_mse / (sh_mse + 1e-6f);
        if (comp[i] > 0.25f) comp_ok++;
        if (again[i] > 0.25f) again_ok++;

        /* Unsupervised outage detection: inject upstream DB stall and check surprise spike */
        float a_out[3] = {0.2f, 0.2f, 0.0f}, sn_out[6];
        web_step(s, a_out, sn_out, &rng, 2.0f);
        jp_metrics_t anom = jp_learn(m, s, a_out, sn_out, 1);
        surp_ratio[i] = anom.surprise;
        if (anom.surprise > 2.5f) anom_ok++;

        /* Counterfactual site-health intervention vs random & domain-known constant [1,1,0] */
        u_rand[i]  = eval_web_interventions(NULL, seed + 20000, 1);
        u_ns[i]    = eval_web_interventions(m_ns, seed + 20000, 0);
        u_tr[i]    = eval_web_interventions(m,    seed + 20000, 0);
        u_const[i] = eval_web_const(seed + 20000);
        if (u_tr[i] > u_rand[i]) beats_rand++;
        if (u_ns[i] > u_rand[i]) beats_rand_ns++;

        jp_destroy(m);
        jp_destroy(m_ns);
    }

    printf("[DOMAIN B: Web/SaaS Traffic & Checkout Funnel — 100 seeds + SIGReg Ablation]\n");
    printf("  Held-out competence >0.25: %d/100 (median=%.3f)\n", comp_ok, median_f(comp, SEEDS));
    printf("  Held-out action_gain>0.25: %d/100 (median=%.3f)\n", again_ok, median_f(again, SEEDS));
    printf("  Outage surprise >2.5x    : %d/100 (median=%.2fx)\n", anom_ok, median_f(surp_ratio, SEEDS));
    printf("  Site utility (higher=better):\n");
    printf("    Random actions          : med=%.3f\n", median_f(u_rand, SEEDS));
    printf("    Trained (no SIGReg)     : med=%.3f (beats random %d/100)\n", median_f(u_ns, SEEDS), beats_rand_ns);
    printf("    Trained (with SIGReg)   : med=%.3f (beats random %d/100)\n", median_f(u_tr, SEEDS), beats_rand);
    printf("    Domain-known [1,1,0]    : med=%.3f\n", median_f(u_const, SEEDS));

    if (comp_ok < 95 || again_ok < 95 || anom_ok < 90 || beats_rand < 90) {
        fprintf(stderr, "FAIL: Domain B below 100-seed bar\n");
        return 1;
    }
    return 0;
}

/* ---------- Test 4: Latency Benchmark (G1 scale: obs=48, act=12, z=16, hid=32) ---------- */
static void bench_latency(void) {
    jp_model_t *m = jp_create(48, 12, 16, 32, 2048, 42);
    float obs[48] = {0}, nxt[48] = {0}, act[12] = {0}, z[16], z2[16];
    for (int i = 0; i < 64; i++) {
        obs[i % 48] = 0.1f * (float)i;
        nxt[i % 48] = obs[i % 48] + 0.05f;
        jp_learn(m, obs, act, nxt, 1);
    }
    double t0 = now_sec();
    for (int i = 0; i < 20000; i++) {
        jp_encode(m, obs, z);
        jp_predict(m, z, act, z2);
    }
    double enc_pred_us = (now_sec() - t0) * 1e6 / 20000.0;

    t0 = now_sec();
    for (int i = 0; i < 200; i++) jp_train_step(m, 32, 2e-3f, 0.05f);
    double train_ms = (now_sec() - t0) * 1e3 / 200.0;

    printf("[PERF G1-scale (48->32->16, act=12)] encode+predict=%.2f us | train_step(B=32)=%.3f ms\n",
           enc_pred_us, train_ms);
    jp_destroy(m);
}

int main(void) {
    if (test_core_contracts() != 0) return 1;
    if (test_domain_a_physics_100() != 0) return 1;
    if (test_domain_b_web_100() != 0) return 1;
    bench_latency();
    printf("ALL 200-SEED MULTI-DOMAIN JEPA_PREDICT TESTS PASSED!\n");
    return 0;
}
