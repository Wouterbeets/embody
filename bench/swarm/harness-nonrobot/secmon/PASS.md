Written after tuning on seeds 1-4 and before any run on seeds 1001-1012.
1. Notice (no mind): first wake at most 20 ticks after each unannounced change on every seed, and at most 1 false wake per run
   (a wake in an epoch the reflex already covers).
2. Quality (scripted evidence-bound mind): mean score at least 90% of the world's `oracle` on the same seeds, at the 5 ms and the 0.5 ms tight SLA.
3. Latency: p99 of ordinary (non-wake) ticks under the tight SLA, 5 ms and 0.5 ms.
4. Paced stream (100 Hz, 3 s mind, 5 ms SLA): beats `epoch1_naive` on every seed and mean at least 50% of `oracle`.
