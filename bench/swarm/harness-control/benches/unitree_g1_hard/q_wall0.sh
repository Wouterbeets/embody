cd /home/user/swarm/benches/unitree_g1_hard; P=/home/user/venv/bin/python
$P run.py --wall --out results/v0_wall.json --tag d0
$P run.py --wall --arms llm_only dual_stack --delay 10 --out results/v0_wall.json --tag d10
