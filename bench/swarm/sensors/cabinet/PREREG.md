# Could wrist cameras help at the wall cabinet? Written before the whole visits

- **Why this order.** A wrist camera can only correct where the hand aims. So first: what if the aim were exact? If that opens no more cabinets, a camera will not either, and none is built.
- **Body.** The door pull of `../../loop/rounds/Q18-open-the-cabinet/wip/body` as of commit d528721, work in progress, not the finished one. The hand feels the door's front and pulls it by its lower edge.
- **Arms.** `own`: the robot's own eye. `exact`: the simulator tells it the true place of the handles, and whether there are one or two doors. That is more than a camera could give.
- **Kitchens.** The 12 practice kitchens of that round (14, 20, 28, 32, 34, 37, 40, 43, 49, 55, 56, 58), scene seed 1377, 150 simulated seconds, one visit per arm. No held-out and no exam kitchen.
- **Rule.** `exact` must open at least 3 more cabinets than `own` for the camera to be built. With fewer, the test stops here and says so.
- **Seen before.** Replays of single pulls with the aim moved by 2 and 4 cm in kitchens 34, 37, 20, 49, 14, 56 and part of 40; the eye's error in one look at each kitchen.
