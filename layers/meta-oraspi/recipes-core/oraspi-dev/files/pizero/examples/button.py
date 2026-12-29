"""A button between GPIO27 (header pin 13) and ground. The program sleeps until it is pressed."""
import pizero as pz

button = pz.Pin(27, pz.IN, pull=pz.PULL_UP)
while True:
    button.wait(pz.FALLING, debounce=0.01)
    print("pressed")
