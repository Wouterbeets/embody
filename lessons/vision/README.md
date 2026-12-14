# Visual cortex primitives

From this directory, install any subset into the target `SELF_HOME`:

```sh
for n in v1_motion v1_edges v4_blobs; do
  embody pack "$n" "$n.c" --resident jsonl --sense always |
    self make command "$n" "$n" --resident jsonl
done
```

Send `{"retina":"/absolute/path/to/rgb.mmap"}` on each world tick. Use a plain
path without JSON escapes. `sense.h` handles JSONL and emits `{}` on a failed
snapshot. Each layer has its own `seq`, `scale` and `us`; compare sequences
before fusing asynchronous observations. Multiply coordinates by `scale` to
return to source pixels. Sampling takes every kth pixel to fit 480×360.

## Refit one cue at a time

- `motion`: mean absolute luma change, EMA, consecutive quiet frames and mean
  displacement in sampled pixels per new frame (+right, +down). `votes` counts
  unambiguous 7×7 matches. Adjust search radius for camera speed. Moving objects
  can bias this estimate. Use `# when: motion.scene_cut=1` on a reflex proposing
  `wake_mind` to inspect unfamiliar scenes. The first frame seeds the bank;
  a match among the last eight by both dHash and tiny-frame MAD suppresses a wake.
- `edges`: strongest horizontal and vertical Sobel projections (`-1` if empty)
  and dominant unsigned gradient bins in a 4×3 grid, row-major, 22.5° per bin.
  Restrict the peak search to your sky or floor region to reject HUD edges.
- `blobs`: up to four largest 4-connected regions, inclusive boxes, centroids
  and pixel counts. Default red wraps 345° through 15°, S≥100, V≥64. Override
  `h_min,h_max` (0–359), `s_min,s_max,v_min,v_max` (0–255) with integers in
  `vision_tune` or `tune`. Senses precede slots: have a `# owns: tune` layer
  propose e.g. `{"acts":[{"h_min":100,"h_max":140}]}`, pass the winner through
  a `# after: tune` world act and echo it as `vision_tune` next tick. See the
  live benchmark. Bet on a downstream outcome before keeping new thresholds.

## Reuse the header

`embody_vision.h` uses C99, POSIX mmap, GCC/Clang atomics and libm. Supply
positive dimensions, valid regions and caller-owned buffers. For W×H luma,
`ev_integral` needs (W+1)×(H+1) pairs; `ev_box` takes stride W+1 and returns
population mean/variance. `ev_find` scans against a packed gray template;
maximize ZNCC for lighting changes or 1−normalized SAD for fixed colors.
Constant windows have no ZNCC; x=-1 means no match. Crop before searching.
`ev_edges` takes H rows, W columns and nx×ny histograms; `ev_track` needs
nx×ny vectors. `ev_blobs` consumes its byte mask and needs W×H queue integers.

Map a fixed-size little-endian RETA v1 file with `ev_open`, copy with `ev_read`
(capacity in bytes), then `ev_close`. The 64-byte header precedes packed RGB24.
For tear-free concurrent reads, a single writer must bracket pixel/timestamp
updates with `ev_begin_write(p,next)` and `ev_end_write(p,next)` using unique
positive 63-bit sequences. The reader rejects the busy bit and rechecks seq
after copying. Legacy publish-after-copy writers such as G1 remain readable,
but an overlapping write can be invisible to both checks. Synchronize those
writers with the reader when a coherent snapshot is required.

## Verify

```sh
cc -std=c99 -O3 -Wall -Wextra -Werror test_vision.c -lm -o /tmp/test_vision
/tmp/test_vision
python3 bench_vision.py --frames 500
```

The benchmark needs Go, `self`, Python 3.9+ and a C compiler. It builds embody,
packs the senses into isolated agents and checks each textured frame, slot
echo and trace. Layer times cover snapshot through feature formatting; round
trip includes IPC, slots and a Python observer, excluding frame production.
Percentiles exclude 12 warm-ups. The writer waits for each reply, so zero
drops measures lockstep delivery, not free-running throughput.
