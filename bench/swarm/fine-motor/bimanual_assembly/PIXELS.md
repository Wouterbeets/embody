# Peg insertion from the camera images

Frozen before any fresh episode was played (2026-12-24T16:25Z, kit at a0cd8c7):

    body_pixels.py  9a9112f06cf715784e4be54bc50082c99c09f182f80b230e2714d35e2932a79b
    eye.npz         65ce2a69ecde86911f6392e989f052ac75ed980191fa8f069dc990b6133b0a9a

Practice so far: seeds 0 to 27 all won without touch, 40 to 47 all won with it. The unchanged body.py won 0 of 4.
Next: `run.py body_pixels.py bimanual_assembly --eyes pixels --seeds 6000000:6000150`, once without and once with `--touch`.
