# Confirmation on seeds 100-131, written before any of them was played

- **Three arms, same seeds, 90 simulated seconds each:** `champion` (K54 body, unchanged), `blind` (body with the grasp, cells ignored), `touch` (the same, using the cells).
- **Frozen:** grasp.py c800704c8bd42be9, bench.py fec60d3a8d11ca19, make_body.py 6a90d0b6376e5019. World: plain_kitchen.py a9a466411c147813, g1_senses.py a70f41e1b4806d78. MuJoCo 3.3.1.
- **Main numbers:** *finished* (in the basin for a second, hand away), touch against champion; and *carried* (finished, and over 3 cm above its place when it crossed the rim), touch against blind. Exact two-sided sign test on the kitchens that differ, 0.05.
- **Also reported:** finished touch against blind, first-try finishes, median time, falls, highest contact force. 32 kitchens cannot tell small differences from luck.
- **Before this:** tuned on seeds 0-31 only. All 32 runs of each arm are reported, none repeated. The eye was checked to see the sink and the object in this version of the world.
