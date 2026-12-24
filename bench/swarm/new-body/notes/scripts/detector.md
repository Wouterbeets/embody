# `eye_net.c` + `eye_net.bin` (the detector)

## Role
Finds fixture parts and loose objects as keypoints in the head-camera picture (320x240, 10 Hz). It runs on its own thread, so the 500 Hz loop only collects finished results and never waits.

## What worked (keep the idea)
- **A small keypoint U-Net was enough.** It has 15 convolution layers, four widths from 24 to 128 channels, about one million weights (4 MB). The picture shrinks to 15x20 and grows back to a 60x80 map.
- **Eleven classes:** drawer handle, cabinet door handle, appliance, microwave handle, microwave start, microwave stop, coffee button, faucet lever, spout, sink, object. Each peak also gives a sub-cell position, log depth and the outward normal of the front. One more channel marks the robot's own body.
- **Training was cheap.** Pictures came from the simulator, and so did the labels (inferred). A 40-second run already gave, on held-out layouts, drawer recall 0.95, 1 px error and depth bias under 1 %. The first real version took 3 minutes on 22,000 frames.
- **Every sixth layout (6, 12, ... 60) was held out.** In held-out kitchen 54 the first six tasks were held within 178 s on the first visit and 168 s on the second.
- **Confusions were cured with data.** Microwave handle, start and stop were mixed up until the net was retrained with microwave views from 90 kitchens in every style.
- **The old engineering advice was right:** clean shutdown, a checksummed weight file, clamped depth, peaks sorted by confidence, and re-checking the frame counter after copying.
- **The learned own-body mask replaced the old arm-and-finger capsule model.** Peaks on the body are dropped, and a covered fixture is not counted as missing.

## What failed or cost time (do not repeat)
- **Trusting its depth.** The good drawer figure did not carry over to other classes. Far loose objects read 10 to 25 % too near. Coffee buttons read 10 % near in one kitchen and 40 % far in another.
- **Look-alikes a few centimetres apart.** It took the pillar beside a faucet lever for the lever in about every third frame. In K5 it took the microwave door's bright edge for the handle bar on every look; handle sightings were up to 5.3 cm off. Coffee machines show twin buttons, side by side or stacked. More frames do not average such errors away.

## What was still weak at the end
- Recall is on record only for drawers. The log gives no figure for the other classes.
- The object class has no identity: the target and the decoy look the same to it.
- It rarely makes out a thing leaning on the basin wall, and it read the sink rim up to 14 cm too high.
- It sees one colour picture from one place. It cannot see depth, anything behind the hand, or the last centimetres before contact. Hands therefore finished by touch, and touch meant joint stall, because there was no touch sensor.
- The training scripts are not among the sources, so loss and augmentation are lost.
- The sources do not say whether the "every style" microwave retraining kept the held-out styles out. The K54 mission text says that kitchen was held out from all vision data.

## Refactor target
Keep the size, the thread and the simulator-made labels. Record recall, pixel error and depth bias for every class on held-out layouts and held-out styles, and train on look-alike pairs from the start. Treat depth as a hint whose error is measured per class.
