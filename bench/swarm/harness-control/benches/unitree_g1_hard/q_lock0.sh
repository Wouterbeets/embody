cd /home/user/swarm/benches/unitree_g1_hard; P=/home/user/venv/bin/python
while pgrep -f "ref.py results" >/dev/null; do sleep 2; done
$P run.py --seeds 501 502 503 504 505 506 --out results/v0_lock.json --tag base
$P run.py --seeds 501 502 503 504 505 506 --arms dual_stack --resume --undecodable limp --out results/v0_lock.json --tag limp_resume
$P run.py --seeds 501 502 --arms dual_stack --bet status --out results/v0_honest.json --tag status
$P run.py --seeds 501 --arms dual_stack --bet status50 --out results/v0_honest.json --tag status50
$P run.py --seeds 501 --arms dual_stack --bet pitch_exact --max-wakes 20 --out results/v0_honest.json --tag pitch_exact
