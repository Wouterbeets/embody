# Brief: getup
Grow getting up from the floor, by reinforcement learning on CPU. Cards: getup, policy_training, falls, robot_core, event_log_lessons.
Deliver `getup.py` (class `GetUp`, `tick(state) -> command`, `done(state)`) and its weights, plus a minimal `servo.py` that stands afterwards so the bench runs.
Bar: `bench_loco.py --only getup,counter`: 12/12 and 8/8, median 1.68 s or less. A first version that works in 5 s is worth publishing early.
New sense to try once it works: lidar and touch tell you what pins you and which side is open. Test starts wedged against furniture, with and without them.
