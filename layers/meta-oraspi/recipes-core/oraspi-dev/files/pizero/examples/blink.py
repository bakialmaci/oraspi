"""Blink an LED on GPIO17 (header pin 11), through a resistor to ground."""
import time

import pizero as pz

led = pz.Pin(17, pz.OUT)
while True:
    led.toggle()
    time.sleep(0.5)
