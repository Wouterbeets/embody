# Small worlds

Run from the repository root. No model, external service or existing body is used.
The default visitors are scripts, not AI calls. Each case uses the real CLI,
a private `SELF_HOME`, and a new `propose` view. Homes are kept for inspection.

```sh
python3 -B -m bench --out ./my-run     # must not already exist
python3 -B -m bench --wins 10          # quick run in a fresh temporary directory
python3 -B -m bench balance            # just one case
(
  export SELF_HOME="$PWD/my-run/handoff"
  self                              # what the next visitor sees
  self brief view/propose           # executable policy
  self view experience 20           # trust, pending work, installs and turns
  self view log --all               # evidence, including the original policy
)
```

| Case | Question |
| --- | --- |
| `marker` | Can a miss change which operation creates a real file? |
| `flip` / `adapt` | After 1,000 successes the controls reverse. Compare lifetime trust alone with a proposer that reads `embody.wake` and withholds the last failing direction. The observation that settles a miss is logged **after** its next choice, so the view learns one turn later. |
| `balance` | Same pendulum and PD controller. Compare promising an already-true `up` with advancing a streak that the world only counts inside the angle limit. Time is simulated. |
| `checkout` | Three arrivals, one opportunity each. Compare a site-wide subject with per-customer subjects. Payment takes two visits, i.e. six global observations. A perfect ledger can hide lost customers. |
| `broken` | One malformed bet competes with a valid brake. The outside driver records stderr, replaces the view and restarts. No automatic rescue is credited to the body. |
| `handoff` | A direct delivery fails. Stop the process while its alternative is pending, change policy to respect cancellation, then restart. Does it wait without resending? Does the next parcel benefit? |

The world reports outcomes as `bench.result`. `experience` is a read-only projection,
not a second checkpoint. Inspect the outcome as well as trust. The timings compare
a one-proposal `Loop.tick` microbenchmark (no I/O) with actual warm JSONL round trips
(including the view when consulted and the log append). First turns after process
start are excluded. Short cases are illustrations, not latency benchmarks.

## Visit through a Unix socket

Optional, `handoff` only. Start a trusted listener first. For a manual visit, use
`socat` in terminal A and copy its printed socket path into terminal B:

```sh
# A
sock=$(mktemp -d)/door; echo "$sock"; socat - UNIX-LISTEN:"$sock"
# B
python3 -B -m bench handoff --socket /path/from/A
```

A receives one JSON line `{home, wake}`. The driver has stopped the loop and
will wait up to 120 seconds. Inspect that `home` with `SELF_HOME=/path self`.
You can replace its policy with `self make view propose` there. Type `resume`
and Enter in A. Leaving the first policy alone should still deliver A and B,
but it won't skip cancelled C. The socket carries no scripts or motor commands;
the visitor must already have access to the local home. Only run trusted views.
