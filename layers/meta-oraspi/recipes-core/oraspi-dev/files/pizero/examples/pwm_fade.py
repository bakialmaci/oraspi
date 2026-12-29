"""Fade an LED on GPIO18 (header pin 12) with hardware PWM."""
import time

import pizero as pz

with pz.PWM(18, hz=1000) as pwm:
    while True:
        for step in list(range(101)) + list(range(100, -1, -1)):
            pwm.duty = step / 100
            time.sleep(0.01)
