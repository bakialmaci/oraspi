"""Move a servo on GPIO18 (header pin 12) from one end to the other."""
import time

import pizero as pz

with pz.Servo(18) as servo:
    for angle in (0, 90, 180, 90):
        servo.angle = angle
        time.sleep(1)
