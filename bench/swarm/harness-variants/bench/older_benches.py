import subprocess,sys,json
from concurrent.futures import ThreadPoolExecutor
P="python3"; V="/home/user/v/"; O="/home/user/nr2/out/"
rng=lambda a,b:" ".join(map(str,range(a,b)))
J=[]
for v in "base main fix next".split():
    a=lambda n:f"--hh {V}{v} --out {O}{n}-{v}.json"
    J+=[f"evo_field/run_bench.py --bench field --reflex rules trust_mind audit --seeds {rng(201,233)} --jobs 1 "+a("field"),
        f"evo_field/run_bench.py --bench evo_slot --reflex bet_snapshot bet_cold range_cold --seeds {rng(501,507)} --jobs 1 "+a("evo"),
        f"causality/run_bench.py --reflex visit --seeds 200-229 --workers 1 --fast "+a("caus"),
        f"substrate/run_bench.py --reflex baseline --tasks bandit --seeds {','.join(map(str,range(7000,7100)))} --no-audit "+a("bandit"),
        f"substrate/run_bench.py --reflex clean_async --tasks delayed --seeds {','.join(map(str,range(7000,7010)))} "+a("delayed"),
        f"hydra/run_bench.py --reflex family,pair --seeds 201 202 203 --organs 32 "+a("hydra")]
J.append(f"causality/run_bench.py --reflex perjob --seeds 200-229 --workers 1 --fast --hh {V}next --out {O}caus-perjob-next.json")
J.append(f"causality/run_bench.py --reflex breaker-A --seeds 200-229 --workers 1 --fast --hh {V}next --out {O}caus-A.json")
def r(j):
    p=subprocess.run(f"timeout 400 {P} {j}",shell=True,capture_output=True,text=True)
    return j.split()[0][:9]+" "+j.split("--out ")[1].split("/")[-1].split()[0]+"\n"+(p.stdout+p.stderr[-500:])
with ThreadPoolExecutor(4) as ex:
    for o in ex.map(r,J): print(o[:1800],flush=True)
