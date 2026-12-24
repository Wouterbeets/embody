"""The corrected grasp without touch, for a body that runs in a jail and gets no environment variables: `fair` of bench_fair.py as a module.

grasp.py stays as it is. A hand picking from above is empty only if the fingers met nothing while closing; the fixed-angle rule put down things it held.
"""
import grasp

fit = grasp.fit


def install(rung):
    grasp.install(rung, "blind")
    servo = rung.servo
    keep = servo._empty
    servo._empty = lambda state: False if servo.from_above else keep(state)
