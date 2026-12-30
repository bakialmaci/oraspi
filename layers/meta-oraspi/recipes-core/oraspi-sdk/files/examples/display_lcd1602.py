#!/usr/bin/env python3
"""A status screen on a character LCD (HD44780, 16x2 or 20x4) with an I2C backpack.

The backpack is a PCF8574 port expander: one byte on the bus sets eight
lines, and four of them are the data lines of the display. The driver of
the display is in this file: the start of the datasheet, text at a column
and a row, signs of your own, and a show() that sends only the signs that
changed. A line that changes one digit costs two bytes for the display,
not sixteen.

Wiring (set pins 3 and 5 to I2C in "oraspi menu" first)
    GND -> pin 6                VCC -> pin 2 (5 V)
    SDA -> pin 3 (I2C_1_SDA)    SCL -> pin 5 (I2C_1_SCL)
    The backpack pulls SDA and SCL up to its supply, and a pin of the board
    takes 3.3 V at most. So put a level shifter between the two, or take
    the two pull-up resistors off the backpack. Turn the small screw on
    the backpack until the text shows: that is the contrast.

Run:      python3 display_lcd1602.py
Service:  dev service add lcd python3 examples/display_lcd1602.py
"""
import os

from oraspi import *

# A backpack with a PCF8574 has the first address, one with a PCF8574A the
# second. The one that answers is used. "pins i2c" shows it too.
ADDRESSES = (0x27, 0x3F)
COLUMNS = 16
ROWS = 2
RETRY_S = 5

# The lines of the backpack: bit 0 says command or sign, a fall of bit 2
# gives the display its four data lines, which are bits 4 to 7.
SIGN = 0x01
ENABLE = 0x04
LIGHT = 0x08

# Commands of the datasheet.
CLEAR = 0x01
ENTRY_LEFT_TO_RIGHT = 0x06
DISPLAY_OFF = 0x08
DISPLAY_ON = 0x0C
FOUR_BIT_TWO_LINES = 0x28
GLYPH_ADDRESS = 0x40
ADDRESS_OF = 0x80

# Signs that the display has under another number than Python. It has no
# "\" and no "~": they show as a yen sign and an arrow.
CODES = {"\u00b0": 0xDF, "\u00b5": 0xE4, "\u03a9": 0xF4, "\u2192": 0x7E, "\u2190": 0x7F}


class LCD:
    def __init__(self, bus, addr=ADDRESSES[0], columns=COLUMNS, rows=ROWS):
        self.bus = bus
        self.addr = addr
        self.columns = columns
        self.rows = rows
        self.light = LIGHT
        # Where each line starts in the memory of the display.
        self.starts = (0x00, 0x40, columns, 0x40 + columns)[:rows]
        self.lines = [bytearray(b" " * columns) for _ in range(rows)]
        self.init()

    def _nibbles(self, value, flags=0):
        """The four port bytes that give the display one byte, as two halves."""
        out = bytearray()
        for half in (value & 0xF0, value << 4 & 0xF0):
            out += bytes((half | flags | self.light | ENABLE, half | flags | self.light))
        return out

    def _command(self, value):
        self.bus.write(self.addr, self._nibbles(value))

    def init(self):
        """The start of the datasheet. Also after the display lost its supply."""
        # Nothing is known of what the display shows, until the clear below.
        self._shown = [None] * self.rows
        # The display may have got its supply just now: it needs 40 ms.
        delay_ms(50)
        # Three times "8 bit", from whatever state it is in. Then "4 bit".
        for half, wait_us in ((0x30, 4500), (0x30, 200), (0x30, 200), (0x20, 200)):
            self.bus.write(self.addr, bytes((half | self.light | ENABLE, half | self.light)))
            delay_us(wait_us)
        for command in (FOUR_BIT_TWO_LINES, DISPLAY_OFF, CLEAR, ENTRY_LEFT_TO_RIGHT, DISPLAY_ON):
            self._command(command)
            # A clear takes the display 1.5 ms. Every other command 37 us: less than a byte on the bus.
            delay_ms(2)
        self._shown = [bytearray(b" " * self.columns) for _ in range(self.rows)]

    def clear(self):
        for line in self.lines:
            line[:] = b" " * self.columns

    def text(self, column, row, text):
        """Write into the picture in memory. What is outside the display is cut."""
        if not 0 <= row < self.rows:
            return
        line = self.lines[row]
        for sign in text:
            if 0 <= column < self.columns:
                code = CODES.get(sign, ord(sign))
                line[column] = code if code < 0x80 or sign in CODES else ord("?")
            column += 1

    def show(self):
        """Send the signs that changed since the last show()."""
        for row, line in enumerate(self.lines):
            shown = self._shown[row]
            if shown == line:
                continue
            first, last = 0, self.columns - 1
            if shown is not None:
                while line[first] == shown[first]:
                    first += 1
                while line[last] == shown[last]:
                    last -= 1
            # In doubt until all of it is sent: after a failure the line is sent whole.
            self._shown[row] = None
            data = self._nibbles(ADDRESS_OF | self.starts[row] + first)
            for code in line[first:last + 1]:
                data += self._nibbles(code, SIGN)
            # One transfer for the run: the display takes each half as its enable line falls.
            self.bus.write(self.addr, data)
            self._shown[row] = bytearray(line)

    def glyph(self, index, rows):
        """A sign of your own, shown with chr(index): 8 rows of 5 dots, the top row first."""
        if not 0 <= index <= 7:
            raise ValueError("the display has room for 8 signs: 0 to 7, not %d" % index)
        if len(rows) != 8:
            raise ValueError("a sign has 8 rows, not %d" % len(rows))
        data = self._nibbles(GLYPH_ADDRESS | index << 3)
        for row in rows:
            data += self._nibbles(row & 0x1F, SIGN)
        self.bus.write(self.addr, data)

    def backlight(self, on):
        self.light = LIGHT if on else 0
        self.bus.write(self.addr, bytes((self.light,)))


def network_address():
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            # Nothing is sent: this asks the kernel which address it would send from.
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        return "no network"


# A thermometer, for the line with the temperature.
THERMOMETER = (0x04, 0x0A, 0x0A, 0x0A, 0x0E, 0x1F, 0x1F, 0x0E)


def draw(lcd):
    lcd.clear()
    lcd.text(0, 0, network_address())
    lcd.text(0, 1, "\0%4.1f\u00b0C  %4.2f" % (board_temperature(), os.getloadavg()[0]))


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
    lcd = None
    ready = False
    told = False
    try:
        while True:
            try:
                if not ready:
                    # Also after the display was unplugged: it comes back with its settings gone.
                    if lcd is None:
                        lcd = LCD(bus, find(bus))
                    else:
                        lcd.init()
                    lcd.glyph(0, THERMOMETER)
                    ready = True
                    log_info("display ready at 0x%02X", lcd.addr)
                draw(lcd)
                lcd.show()
                delay_ms(1000)
            except OSError as e:
                if ready or not told:
                    log_warn("no answer from the display (%s). Trying again every %d s.", e, RETRY_S)
                ready, told = False, True
                delay_ms(RETRY_S * 1000)
    finally:
        # A display that still shows numbers looks alive: say that the program is gone.
        try:
            if ready:
                lcd.clear()
                lcd.text(0, 0, "stopped")
                lcd.show()
        except OSError:
            pass


if __name__ == "__main__":
    app_run(main)
