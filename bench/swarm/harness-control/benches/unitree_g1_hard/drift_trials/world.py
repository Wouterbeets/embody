"""A 29-joint robot whose encoder on one joint drifts slowly. Large states, so older steps fall out of a short prompt."""
import json, os, random, sys
seed = int(os.environ["DRIFT_SEED"]); r = random.Random(seed)
N, NOISE = 29, 0.008
J, K = r.sample(range(N), 2)  # J drifts, K has a harmless constant bias
RATE, START = r.choice([-1, 1]) * r.uniform(0.0014, 0.0022), r.randint(12, 20)
BIAS = [0.0] * N; BIAS[K] = 0.02
def truth(t): return [RATE * max(0, t - START) if j == J else BIAS[j] for j in range(N)]
if __name__ == "__main__":
    offset = [0.0] * N
    for t in range(400):
        noisy = [b + r.gauss(0, NOISE) for b in truth(t)]
        vec = lambda s: [round(r.gauss(0, s), 5) for _ in range(N)]
        print(json.dumps({"t": t, "residual": [round(x - o, 5) for x, o in zip(noisy, offset)], "q": vec(.4), "dq": vec(1.), "tau": vec(20.), "q_cmd": vec(.4), "temp": [round(40 + r.gauss(0, 1), 3) for _ in range(N)],
                          "imu": {"rpy": vec(.1)[:3], "gyro": vec(.3)[:3]}}), flush=True)
        act = json.loads(sys.stdin.readline())
        offset = (act or {}).get("offset", offset)
