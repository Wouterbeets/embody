# Embodied ESP32 Flix Drone Agent

Live `embody` agent wired to an ESP32-D0WDQ6 Flix quadcopter over 2.4 GHz Wi-Fi (default `DRONE_IP=192.168.1.5`).

## Comms
- **MAVLink v2 UDP `14550`:** 10 Hz telemetry (`ATTITUDE_QUATERNION`, `SCALED_IMU`, `ACTUATOR_CONTROL_TARGET`, `HEARTBEAT`, `EXTENDED_SYS_STATE`).
- **Web RC HTTP `:8080`:** `/web_rc` control & e-stop, `/console/cmd` whitelisted read-only CLI queries.

## Operator Safety Frame (enforced by `world`, outside the mind)
- **Flight lock (default ON):** `arm` and any `throttle > 0` are blocked unless `examples/drone/ARM_OK` exists (or `DRONE_ALLOW_ARM=1`).
- **Kill switch:** `touch examples/drone/kill` immediately triggers Web RC emergency stop + disarm.
- **IMU gate:** refuses `arm` whenever `imu_ok` is `false`.
- **Tilt & throttle clamps:** `DRONE_MAX_THROTTLE=0.35`, auto-estop above `DRONE_MAX_TILT_DEG=40°` while armed.

## Run
```bash
./embody run examples/drone/
# Override drone IP if DHCP lease changes:
DRONE_IP=192.168.1.5 ./embody run examples/drone/
# Wake the mind explicitly (while loop is stopped):
./embody mind examples/drone/ "inspect telemetry and IMU"
```
