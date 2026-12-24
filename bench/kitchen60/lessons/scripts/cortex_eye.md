# `cortex_eye.c`

## Role & Problem Solved
Detached-thread C99 visual-cortex inference engine (`libcortex_eye.so`, `-O3 -march=x86-64-v3 -ffast-math -pthread`) running a 15-layer residual U-Net on 10 Hz head-camera frames from shared-memory retina, exposing non-blocking copies so the 500 Hz control loop never stalls on vision.

## What Actually Worked (Keep the idea)
- **Retina mmap contract**: 64-byte header + `960x240x3` uint8 RGB24 (`691,200` B); head camera is the left `320x240` panel. Header `+8` is `uint64` seqlock (bit 63 = writer busy), `+32` is `uint64` frame timestamp (ms). Normalization: `q * (4/255) - 1.8`.
- **Compact U-Net + AVX2 NHWC microkernel**: 15 layers downsampling `240x320x3` -> `15x20x96` (LeakyReLU `0.1`, 2x nearest upsample + skip adds) to `60x80x24` (`1/4` res, ~1.64 MB weights laid out `[k][k][ci][co]`, 64-byte aligned, AVX2 FMA across 16-ch blocks).
- **Unified multi-head output (`OC=24`)**: 12 heatmaps (10 fixture/object classes + L/R palm), 6 regressions (`dx, dy`, `log(depth)`, camera-frame outward normal `(nx,ny,nz)`), 2 own-body cover logits (hands, arms) combined into per-peak `own` and `60x80` uint8 mask. 3x3 NMS peak extraction at `sigmoid > 0.30`.
- **Latency-free `cortex_peek()` + non-blocking `cortex_get()`**: peeking the mmap header without waiting for inference separates camera-to-body clock offset from inference latency; `pthread_mutex_trylock` keeps 500 Hz reads O(1).

## What Was Hacky / Broken (Do NOT repeat)
- Process-global statics with no `cortex_close()`, no thread join, and leaked fds on partial init failure.
- Torn-read hazard in `cortex_peek()`: read `+8` then `+32` without re-verifying `+8` after reading timestamp.
- Unsorted row-major peak truncation at `MAXK=64` (top-of-image clutter can starve high-confidence detections below).
- Hardcoded topology with unvalidated weight binary (no header/checksum) and unclamped `expf(p[2])` under `-ffast-math`.

## Refactor Target
Use an explicit `cortex_ctx_t*` handle with `create/destroy`, C11 atomic acquire/release seqlock reads in both `peek` and `grab`, a versioned binary weight header, clamped depth exponents, and top-K confidence-sorted peaks. Keep the AVX2 NHWC kernel, detached worker, own-body mask, and `peek/get` split.
