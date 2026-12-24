# Brief: eye
Grow the eye that finds kitchen things. Cards: detector, tracks_and_depth, looking, engineers_board, champion_event_log. Kitchens: `kit/kitchen/README.md`.
Train a small network on pictures you render from RoboCasa kitchens (never the held-out ones), on 4 CPU cores. It finds handles, faucet lever and spout, sink rim, buttons, doors, and loose objects in the head camera. Depth comes from the lidar (`grow/senses/`) and, close by, from the wrist cameras, not from guessing with one camera: that was the old eye's largest error. The same network should also read wrist pictures if you can manage it.
Deliver `eye.py` (`Eye.tick(state) -> things`: kind, position in the pelvis frame of the picture's own tick, doubt), weights, trainer. A picture may take 50 ms on its own thread, the tick itself under 0.5 ms.
Bars, in 10 kitchens you never trained on (not the held-out ones): the target of each of the eight tasks found from 1 m away in 90 % of views, position within 2 cm. Report lidar on and off.
Publish a first version early, even if it finds only drawer handles and the sink. The task growers wait for it.
