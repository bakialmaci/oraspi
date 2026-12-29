"""HC-SR04 distance sensor: trigger on GPIO23, echo on GPIO24 (through a divider to 3.3 V)."""
import time

import pizero as pz

trigger = pz.Pin(23, pz.OUT, value=0)
echo = pz.Pin(24, pz.IN)
while True:
    pz.gpio_pulse(23, 10)
    us = pz.gpio_pulse_in(24, 1, 30000)
    print("no echo" if us is None else "%.1f cm" % (us / 58))
    time.sleep(0.5)
