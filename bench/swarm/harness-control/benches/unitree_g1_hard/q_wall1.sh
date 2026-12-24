cd /home/user/swarm/benches/unitree_g1_hard; P=/home/user/venv/bin/python
$P run.py --wall --seq --bet seq --arms llm_only dual_stack --out results/v0_wall.json --tag seq_d0
$P run.py --wall --seq --bet seq --arms llm_only dual_stack --delay 10 --out results/v0_wall.json --tag seq_d10
