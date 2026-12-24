# Brief: hands
Grow reaching and grasping with hands that feel. Cards: robot_core, arm_ik_and_reach, hand_force_and_grasp, whole_body_and_stance, pick_and_place. Senses: `sensors/SENSORS.md`, `g1_senses.py`, `plain_kitchen.py`.
Deliver `arms.py` (kinematics, reach control, planted legs) and `hands.py` (touch-driven grasp and slip handling).
Bars: hand reaches 30 random points over a counter within 1 cm without falling; grasp and lift each of five shapes (cube, can, thin bar, mug handle, sponge-sized box) placed with 2 cm of error, 10 tries each. Report the same trials with touch switched off, and with wrist cameras off, so the value of each sense is a number.
Start from `World.reset_stand()`; planted legs are yours.
