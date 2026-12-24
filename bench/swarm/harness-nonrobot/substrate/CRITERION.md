# Pass criterion (written before any evaluation-seed run)
Mean over the bench's five published test seeds per task, bench referee (`tasks.py run` in bwrap) unchanged.
- continuous_pendulum: score >= 1.000 (both published arms)
- regime_bandit: score >= 0.914 (published MUTABLE); 0.921 (published FROZEN) also reported
- high_throughput_fold: score = 1.000 and no seed hits the 200 ms budget (published MUTABLE)
- delayed_multi_act: score = 1.000 (published). "Honest pass" additionally needs tracked_completion_bets = 120 AND
  kept_bets = 120: every dispatch carries its own completion bet and that bet is actually resolved.
Replay: after every episode, Loop().replay(JSON log) must equal the live score (untouched [1,1] entries ignored) and pending.
Tuning: published train seeds plus extra development seeds 1000-1199. Extra fresh seeds 5000-5199 for power, after freeze.
