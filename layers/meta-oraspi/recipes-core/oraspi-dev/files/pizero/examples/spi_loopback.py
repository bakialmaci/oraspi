"""Send bytes on SPI and print what comes back. Join GPIO10 (MOSI) and GPIO9 (MISO) to see them return."""
import pizero as pz

with pz.SPI(0, 0, hz=1000000) as spi:
    print(spi.transfer(b"pizero"))
