"""Send back what comes in on GPIO15 (RX) at GPIO14 (TX). Set the pins to UART in the menu."""
import pizero as pz

with pz.UART("/dev/ttyS0", 115200) as uart:
    while True:
        uart.write(uart.read())
