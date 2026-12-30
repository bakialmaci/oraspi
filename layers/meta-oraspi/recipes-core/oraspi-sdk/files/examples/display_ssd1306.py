#!/usr/bin/env python3
"""A status screen on an SSD1306 OLED display (128x64, I2C).

Shows the name and the address of the board, the temperature of the chip,
the load and the memory in use. The driver of the display is in this file:
a picture in memory, text in a 5x7 font, and a show() that sends only the
parts of the picture that changed. So a screen that changes little costs
little time on the bus.

Wiring (set pins 3 and 5 to I2C in "oraspi menu" first)
    VCC -> pin 1 (3.3 V)        GND -> pin 6
    SDA -> pin 3 (I2C_1_SDA)    SCL -> pin 5 (I2C_1_SCL)

Run:      python3 display_ssd1306.py
Service:  dev service add display python3 examples/display_ssd1306.py
"""
import os

from oraspi import *

# The second address is for a display with its address pin high. The one
# that answers is used.
ADDRESSES = (0x3C, 0x3D)
WIDTH = 128
HEIGHT = 64         # 32 for the small display: SSD1306 works, the screen below needs 64
RETRY_S = 5

# The common 5x7 font of character displays, " " to "~". 5 bytes a sign: one
# byte for each column, with bit 0 on top.
FONT = bytes.fromhex(
    "0000000000 00005f0000 0007000700 147f147f14 242a7f2a12 2313086462 3649562050 0008070300"
    "001c224100 0041221c00 2a1c7f1c2a 08083e0808 0080703000 0808080808 0000606000 2010080402"
    "3e5149453e 00427f4000 7249494946 2141494d33 1814127f10 2745454539 3c4a494931 4121110907"
    "3649494936 464949291e 0000140000 0040340000 0008142241 1414141414 0041221408 0201590906"
    "3e415d594e 7c1211127c 7f49494936 3e41414122 7f4141413e 7f49494941 7f09090901 3e41415173"
    "7f0808087f 00417f4100 2040413f01 7f08142241 7f40404040 7f021c027f 7f0408107f 3e4141413e"
    "7f09090906 3e4151215e 7f09192946 2649494932 03017f0103 3f4040403f 1f2040201f 3f4038403f"
    "6314081463 0304780403 6159494d43 007f414141 0204081020 004141417f 0402010204 4040404040"
    "0003070800 2054547840 7f28444438 3844444428 384444287f 3854545418 00087e0902 18a4a49c78"
    "7f08040478 00447d4000 2040403d00 7f10284400 00417f4000 7c04780478 7c08040478 3844444438"
    "fc18242418 18242418fc 7c08040408 4854545424 04043f4424 3c4040207c 1c2040201c 3c4030403c"
    "4428102844 4c9090907c 4464544c44 0008364100 0000770000 0041360800 0201020402")


class SSD1306:
    """The display. Draw into the picture, then call show()."""

    def __init__(self, bus, addr=ADDRESSES[0], width=WIDTH, height=HEIGHT):
        self.bus = bus
        self.addr = addr
        self.width = width
        self.height = height
        self.pages = height // 8
        # A page is a row of 8 pixels: one byte for each column, bit 0 on top.
        self.buffer = bytearray(width * self.pages)
        self.init()

    def init(self):
        """Set the display up as its datasheet says and switch it on. Also after it lost its power."""
        # What the display holds is not known: show() sends all of it.
        self._sent = [None] * self.pages
        self.bus.write(self.addr, bytes((
            0x00,                                       # commands follow
            0xAE,                                       # display off
            0xD5, 0x80,                                 # clock: the value after a reset
            0xA8, self.height - 1,                      # number of rows
            0xD3, 0x00,                                 # no shift of the picture
            0x40,                                       # the first row is row 0
            0x8D, 0x14,                                 # charge pump on: the panel is fed from 3.3 V
            0x20, 0x00,                                 # after a byte, go on to the next column
            0xA1, 0xC8,                                 # left to right and top to bottom
            0xDA, 0x12 if self.height == 64 else 0x02,  # how the rows of the panel are wired
            0x81, 0x7F,                                 # contrast, 0x00 to 0xFF
            0xD9, 0xF1,                                 # pre-charge time, for the charge pump
            0xDB, 0x40,                                 # level of a pixel that is off
            0xA4,                                       # show the memory
            0xA6,                                       # a set bit is a pixel that is on
            0xAF)))                                     # display on

    def clear(self):
        self.buffer[:] = bytes(len(self.buffer))

    def pixel(self, x, y, on=True):
        if 0 <= x < self.width and 0 <= y < self.height:
            if on:
                self.buffer[y // 8 * self.width + x] |= 1 << y % 8
            else:
                self.buffer[y // 8 * self.width + x] &= ~(1 << y % 8)

    def _column(self, x, y, bits, off=0):
        """Pixels one under the other, from y down: bit 0 of bits is the top one. off: pixels to clear first."""
        if not 0 <= x < self.width:
            return
        page, shift = divmod(y, 8)
        bits <<= shift
        off <<= shift
        while (bits or off) and page < self.pages:
            if page >= 0:
                at = page * self.width + x
                self.buffer[at] = self.buffer[at] & ~off & 0xFF | bits & 0xFF
            bits >>= 8
            off >>= 8
            page += 1

    def text(self, x, y, string):
        """Text with its top left corner at x, y. A sign is 6 pixels wide and 8 high."""
        for sign in string:
            code = ord(sign) if " " <= sign <= "~" else ord("?")
            for bits in FONT[(code - 32) * 5:(code - 31) * 5]:
                self._column(x, y, bits)
                x += 1
            x += 1

    def bar(self, x, y, width, height, fraction):
        """A frame with its left part filled. fraction is 0.0 to 1.0."""
        filled = int(max(0.0, min(1.0, fraction)) * (width - 2) + 0.5)
        full = (1 << height) - 1
        frame = 1 | 1 << height - 1
        for i in range(width):
            self._column(x + i, y, full if i in (0, width - 1) or 1 <= i <= filled else frame, full)

    def show(self):
        """Send the picture: only the pages that changed since the last time."""
        width = self.width
        for page in range(self.pages):
            data = bytes(self.buffer[page * width:(page + 1) * width])
            if data != self._sent[page]:
                # Where the bytes go: all columns of this one page.
                self.bus.write(self.addr, bytes((0x00, 0x21, 0, width - 1, 0x22, page, page)))
                self.bus.write(self.addr, b"\x40" + data)
                self._sent[page] = data


def network_address():
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            # Nothing is sent: this asks the kernel which address it would send from.
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        return "no network"


def memory_mb():
    """(in use, total)"""
    values = {}
    with open("/proc/meminfo") as f:
        for line in f:
            name, value = line.split(":")
            values[name] = int(value.split()[0])
    return (values["MemTotal"] - values["MemAvailable"]) // 1024, values["MemTotal"] // 1024


def status():
    """The lines of the screen, and the share of the memory that is in use."""
    used, total = memory_mb()
    return (os.uname().nodename[:20], network_address(),
            "CPU %4.1f C  load %.2f" % (board_temperature(), os.getloadavg()[0]),
            "RAM %d of %d MB" % (used, total)), used / total


def draw(oled, lines, share, shift):
    oled.clear()
    for y, line in zip((0, 12, 26, 40), lines):
        oled.text(shift, y, line)
    oled.bar(shift, 52, 120, 10, share)


def find(bus):
    """The address of the display: the first one of ADDRESSES that answers."""
    for addr in ADDRESSES:
        if bus.probe(addr):
            return addr
    raise OSError("nothing answers at " + " or ".join("0x%02X" % addr for addr in ADDRESSES))


def main():
    try:
        bus = I2C(I2C_1)
    except OSError as e:
        log_error('no I2C bus (%s). Set pins 3 and 5 to I2C in "oraspi menu".', e)
        return 1
    oled = None
    ready = False
    seconds = 0
    while True:
        lines, share = status()
        try:
            if not ready:
                # Also after the display was unplugged: it comes back with its settings gone.
                if oled is None:
                    oled = SSD1306(bus, find(bus))
                else:
                    oled.init()
                ready = True
                log_info("display ready at 0x%02X", oled.addr)
            # The picture moves a pixel every minute, so no pixel is on for years.
            draw(oled, lines, share, seconds // 60 % 3)
            oled.show()
        except OSError as e:
            if ready or seconds == 0:
                log_warn("no answer from the display (%s). Trying again every %d s.", e, RETRY_S)
            ready = False
            delay_ms((RETRY_S - 1) * 1000)
        seconds += 1
        delay_ms(1000)


if __name__ == "__main__":
    app_run(main)
