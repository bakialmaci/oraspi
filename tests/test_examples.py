"""Tests of the examples on a PC: their sums, their parsers and their state
machines, with the values of the datasheets. No sensor is needed: an object
of the test takes the place of the bus or the pin.

    python3 tests/test_examples.py
"""
import datetime
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDK = os.path.join(ROOT, "layers/meta-oraspi/recipes-core/oraspi-sdk/files")
MEM = tempfile.mkstemp(prefix="oraspi-mem-")[1]
os.environ["ORASPI_MEM"] = MEM
os.environ["ORASPI_LOG"] = "off"
sys.dont_write_bytecode = True
sys.path[:0] = [SDK, os.path.join(SDK, "examples")]

from oraspi import *  # noqa: E402,F401,F403

import button_events  # noqa: E402
import display_lcd1602  # noqa: E402
import display_ssd1306  # noqa: E402
import distance_hcsr04  # noqa: E402
import fan_pwm  # noqa: E402
import gps_nmea  # noqa: E402
import motion_mpu6050  # noqa: E402
import pressure_bmp280  # noqa: E402
import service_watchdog  # noqa: E402
import telemetry_mqtt  # noqa: E402
import thermostat_ds18b20  # noqa: E402
import web_api  # noqa: E402

FD = os.open(MEM, os.O_RDWR)


def reg(block, offset):
    return struct.unpack("<I", os.pread(FD, 4, block + offset))[0]


class Bus:
    """In the place of an I2C bus: keeps what is written, and answers reads from a table of registers."""

    def __init__(self, registers=None):
        self.registers = dict(registers or {})
        self.written = []
        self.broken = False
        self.address = None     # the one address that answers, or every address

    def probe(self, addr):
        return not self.broken and self.address in (None, addr)

    def write(self, addr, data):
        if self.broken:
            raise OSError(121, "Remote I/O error")
        self.written.append((addr, bytes(data)))

    def write_reg(self, addr, reg, data):
        if isinstance(data, int):
            data = (data,)
        self.write(addr, bytes((reg,)) + bytes(data))

    def read_reg(self, addr, reg, n=1):
        if self.broken:
            raise OSError(121, "Remote I/O error")
        return bytes(self.registers.get(reg + i, 0) for i in range(n))


class Hd44780(Bus):
    """A character display behind its I2C backpack: takes the bytes of the port, and knows what it would show."""

    RS, EN, LIGHT = 0x01, 0x04, 0x08

    def __init__(self):
        super().__init__()
        self.port = 0
        self.start = []         # the nibbles before the display is in 4 bit mode
        self.commands = []
        self.high = None
        self.ram = bytearray(b" " * 128)
        self.glyphs = bytearray(64)
        self.address = 0
        self.to_glyphs = False
        self.on = self.light = False

    def write(self, addr, data):
        super().write(addr, data)
        for byte in data:
            # The display takes the four data lines when its enable line falls.
            if self.port & self.EN and not byte & self.EN:
                self.nibble(self.port >> 4, self.port & self.RS)
            self.port = byte
            self.light = bool(byte & self.LIGHT)

    def nibble(self, value, is_data):
        if 2 not in self.start:
            self.start.append(value)
        elif self.high is None:
            self.high = value
        else:
            byte, self.high = self.high << 4 | value, None
            if is_data:
                self.data(byte)
            else:
                self.command(byte)

    def command(self, byte):
        self.commands.append(byte)
        if byte == 0x01:
            self.ram[:] = b" " * 128
            self.address, self.to_glyphs = 0, False
        elif byte & 0x80:
            self.address, self.to_glyphs = byte & 0x7F, False
        elif byte & 0x40:
            self.address, self.to_glyphs = byte & 0x3F, True
        elif byte & 0xF8 == 0x08:
            self.on = bool(byte & 0x04)

    def data(self, byte):
        if self.to_glyphs:
            self.glyphs[self.address & 63] = byte
        else:
            self.ram[self.address & 127] = byte
        self.address += 1

    def line(self, start, columns=16):
        return self.ram[start:start + columns].decode("latin-1")


class Addresses(unittest.TestCase):
    """A chip with two possible addresses is found at the one it has."""

    CHIPS = ((display_lcd1602, (0x27, 0x3F)), (display_ssd1306, (0x3C, 0x3D)),
             (motion_mpu6050, (0x68, 0x69)), (pressure_bmp280, (0x76, 0x77)))

    def test_a_chip_is_found_at_each_of_its_addresses(self):
        for module, addresses in self.CHIPS:
            for addr in addresses:
                with self.subTest(example=module.__name__, addr=addr):
                    bus = Bus()
                    bus.address = addr
                    self.assertEqual(module.find(bus), addr)

    def test_no_chip_is_an_error_that_names_the_addresses(self):
        for module, addresses in self.CHIPS:
            with self.subTest(example=module.__name__):
                bus = Bus()
                bus.broken = True
                with self.assertRaises(OSError) as error:
                    module.find(bus)
                for addr in addresses:
                    self.assertIn("0x%02X" % addr, str(error.exception))


class Lcd(unittest.TestCase):
    def setUp(self):
        self.bus = Hd44780()
        self.lcd = display_lcd1602.LCD(self.bus)

    def test_the_start_is_that_of_the_datasheet(self):
        # Three times "8 bit", so the display is in a known state, then "4 bit".
        self.assertEqual(self.bus.start, [3, 3, 3, 2])
        # Two lines, display off, clear, write from left to right, display on.
        self.assertEqual(self.bus.commands, [0x28, 0x08, 0x01, 0x06, 0x0C])
        self.assertTrue(self.bus.on and self.bus.light)
        self.assertEqual({addr for addr, _ in self.bus.written}, {0x27})

    def test_text_is_shown_at_its_place(self):
        self.lcd.text(0, 0, "Hello")
        self.lcd.text(3, 1, "World")
        self.lcd.show()
        self.assertEqual((self.bus.line(0x00), self.bus.line(0x40)), ("Hello           ", "   World        "))

    def test_show_sends_what_changed_only(self):
        self.lcd.text(0, 0, "Temp 21.4 C")
        self.lcd.show()
        self.bus.written.clear()
        self.lcd.show()
        self.assertEqual(self.bus.written, [])
        self.lcd.text(0, 0, "Temp 21.5 C")
        self.lcd.show()
        # The place of the sign and the sign: two bytes for the display, four port bytes for each.
        self.assertEqual(sum(len(data) for _, data in self.bus.written), 8)
        self.assertEqual(self.bus.line(0x00), "Temp 21.5 C     ")

    def test_what_is_outside_the_display_is_cut(self):
        self.lcd.text(12, 0, "abcdefgh")
        self.lcd.text(-2, 1, "abc")
        self.lcd.text(0, 2, "no such line")
        self.lcd.text(0, -1, "no such line")
        self.lcd.show()
        self.assertEqual((self.bus.line(0x00), self.bus.line(0x40)), ("            abcd", "c               "))

    def test_signs_that_the_display_has_under_another_number(self):
        self.lcd.text(0, 0, "21\u00b0C \u00e9")
        self.lcd.show()
        # The degree sign is 0xDF in the display. A sign that it does not have is "?".
        self.assertEqual(bytes(self.bus.ram[0:6]), b"21\xdfC ?")

    def test_clear(self):
        self.lcd.text(0, 0, "Hello")
        self.lcd.show()
        self.lcd.clear()
        self.lcd.show()
        self.assertEqual(self.bus.line(0x00), " " * 16)

    def test_the_light_goes_off_and_the_text_stays(self):
        self.lcd.text(0, 0, "Hello")
        self.lcd.show()
        self.lcd.backlight(False)
        self.assertFalse(self.bus.light)
        self.lcd.text(0, 1, "more")
        self.lcd.show()
        self.assertFalse(self.bus.light)
        self.assertEqual((self.bus.line(0x00, 5), self.bus.line(0x40, 4)), ("Hello", "more"))
        self.lcd.backlight(True)
        self.assertTrue(self.bus.light)

    def test_a_sign_of_your_own(self):
        rows = (0x04, 0x0E, 0x0E, 0x0E, 0x1F, 0x00, 0x04, 0x00)
        self.lcd.glyph(1, rows)
        self.assertEqual(bytes(self.bus.glyphs[8:16]), bytes(rows))
        self.lcd.text(0, 0, "\x01 bell")
        self.lcd.show()
        # The text goes to the display again, not into the memory of the signs.
        self.assertEqual(bytes(self.bus.ram[0:6]), b"\x01 bell")
        self.assertRaises(ValueError, self.lcd.glyph, 8, rows)
        self.assertRaises(ValueError, self.lcd.glyph, 0, rows[:7])

    def test_four_lines(self):
        bus = Hd44780()
        lcd = display_lcd1602.LCD(bus, columns=20, rows=4)
        for row, text in enumerate(("first", "second", "third", "fourth")):
            lcd.text(0, row, text)
        lcd.show()
        # Lines 3 and 4 are the second halves of lines 1 and 2 in the memory of the display.
        self.assertEqual([bus.line(start, 6) for start in (0x00, 0x40, 0x14, 0x54)],
                         ["first ", "second", "third ", "fourth"])

    def test_after_a_failure_all_of_it_is_sent_again(self):
        self.lcd.text(0, 0, "Hello")
        self.lcd.show()
        self.lcd.text(0, 1, "World")
        self.bus.broken = True
        self.assertRaises(OSError, self.lcd.show)
        # The display was unplugged and is back: it forgot everything.
        self.bus.__init__()
        self.lcd.init()
        self.lcd.show()
        self.assertEqual((self.bus.line(0x00, 5), self.bus.line(0x40, 5)), ("Hello", "World"))
        self.assertTrue(self.bus.on)


class Oled(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()
        self.oled = display_ssd1306.SSD1306(self.bus)

    def on(self, x, y):
        return self.oled.buffer[y // 8 * 128 + x] >> y % 8 & 1

    def test_the_setup_is_that_of_the_datasheet(self):
        addr, data = self.bus.written[0]
        self.assertEqual(addr, 0x3C)
        # A list of commands: the display goes off first and on last.
        self.assertEqual((data[0], data[1], data[-1]), (0x00, 0xAE, 0xAF))
        # 64 rows, and the charge pump on: the panel has no other supply.
        self.assertIn(b"\xa8\x3f", data)
        self.assertIn(b"\xda\x12", data)
        self.assertIn(b"\x8d\x14", data)
        small = Bus()
        display_ssd1306.SSD1306(small, height=32)
        self.assertIn(b"\xa8\x1f", small.written[0][1])
        self.assertIn(b"\xda\x02", small.written[0][1])

    def test_text_draws_the_font(self):
        self.oled.text(0, 0, "A")
        self.assertEqual(bytes(self.oled.buffer[0:5]), bytes((0x7C, 0x12, 0x11, 0x12, 0x7C)))
        self.oled.text(6, 8, "!")
        self.assertEqual(self.oled.buffer[128 + 6 + 2], 0x5F)

    def test_text_at_a_row_between_two_pages(self):
        self.oled.text(0, 4, "!")
        self.assertEqual((self.oled.buffer[2], self.oled.buffer[128 + 2]), (0xF0, 0x05))

    def test_every_sign_of_the_keyboard_has_a_picture(self):
        self.assertEqual(len(display_ssd1306.FONT), 95 * 5)
        for code in range(33, 127):
            self.assertTrue(any(display_ssd1306.FONT[(code - 32) * 5:(code - 31) * 5]), chr(code))
        # A sign that the font does not have is drawn as "?".
        self.oled.text(0, 0, "\u00e9")
        self.assertEqual(bytes(self.oled.buffer[0:5]), bytes(display_ssd1306.FONT[(63 - 32) * 5:(64 - 32) * 5]))

    def test_show_sends_the_pages_that_changed_only(self):
        self.bus.written.clear()
        self.oled.show()
        # The first time all of it: what the display holds is not known.
        self.assertEqual(len(self.bus.written), 16)
        self.bus.written.clear()
        self.oled.show()
        self.assertEqual(self.bus.written, [])
        self.oled.pixel(5, 20)
        self.oled.show()
        page = bytearray(128)
        page[5] = 1 << 4
        self.assertEqual(self.bus.written, [(0x3C, b"\x00\x21\x00\x7f\x22\x02\x02"), (0x3C, b"\x40" + bytes(page))])

    def test_a_page_that_was_not_sent_is_sent_the_next_time(self):
        self.oled.show()
        self.oled.pixel(0, 0)
        self.bus.broken = True
        self.assertRaises(OSError, self.oled.show)
        self.bus.broken = False
        self.bus.written.clear()
        self.oled.show()
        self.assertEqual(len(self.bus.written), 2)

    def test_what_is_outside_the_screen_is_cut(self):
        for x, y in ((-1, 0), (128, 0), (0, -1), (0, 64), (10 ** 6, 10 ** 6)):
            self.oled.pixel(x, y)
        self.oled.text(120, 60, "WW")
        self.oled.text(-3, -3, "W")
        self.oled.bar(100, 50, 100, 100, 2.0)
        self.assertEqual(len(self.oled.buffer), 1024)

    def test_bar(self):
        self.oled.bar(0, 0, 100, 8, 0.5)
        # A frame, and the left half filled.
        self.assertEqual([self.on(x, 4) for x in (0, 25, 48, 75, 99)], [1, 1, 1, 0, 1])
        self.assertEqual([self.on(75, y) for y in (0, 4, 7)], [1, 0, 1])
        self.oled.clear()
        self.assertFalse(any(self.oled.buffer))


class Pulses:
    """In the place of the two pins of the distance sensor."""

    def __init__(self, echoes=()):
        self.echoes = list(echoes)
        self.pulsed = []

    def pulse(self, us):
        self.pulsed.append(us)

    def pulse_in(self, level, timeout_us):
        return self.echoes.pop(0)


class Distance(unittest.TestCase):
    def sensor(self, *echoes):
        pins = Pulses(echoes)
        return distance_hcsr04.HCSR04(pins, pins, gap_ms=0), pins

    def test_speed_of_sound(self):
        self.assertAlmostEqual(distance_hcsr04.speed_of_sound(0), 331.3)
        self.assertAlmostEqual(distance_hcsr04.speed_of_sound(20), 343.42)

    def test_distance_is_half_the_way_of_the_sound(self):
        self.assertEqual(distance_hcsr04.distance_cm(0), 0)
        self.assertAlmostEqual(distance_hcsr04.distance_cm(5831, 20), 100.12, places=1)
        # Cold air is slower: the same echo is a shorter way.
        self.assertLess(distance_hcsr04.distance_cm(5831, -10), 95.2)

    def test_one_reading(self):
        sensor, pins = self.sensor(5831)
        self.assertAlmostEqual(sensor.read(), 100.1, places=1)
        self.assertEqual(pins.pulsed, [10])

    def test_no_echo_and_a_distance_out_of_range_are_none(self):
        sensor, _ = self.sensor(None, 30000, 50)
        self.assertEqual([sensor.read() for _ in range(3)], [None, None, None])

    def test_the_median_drops_wrong_readings(self):
        sensor, _ = self.sensor(5831, None, 5840, 29000, 5820)
        self.assertAlmostEqual(sensor.read_median(5), 100.1, places=1)
        sensor, _ = self.sensor(None, None, None, 5831, None)
        self.assertIsNone(sensor.read_median(5))


CALIBRATION = struct.pack("<HhhHhhhhhhhh", 27504, 26435, -1000, 36477, -10685, 3024, 2855, 140, -7, 15500, -14600,
                          6000)


def bmp280(adc_t=519888, adc_p=415148, chip=0x58):
    """The registers of a BMP280 with the values of the example in its datasheet."""
    registers = {0xD0: chip}
    registers.update({0x88 + i: b for i, b in enumerate(CALIBRATION)})
    raw = (adc_p << 4).to_bytes(3, "big") + (adc_t << 4).to_bytes(3, "big")
    registers.update({0xF7 + i: b for i, b in enumerate(raw)})
    return Bus(registers)


class Pressure(unittest.TestCase):
    def test_the_example_of_the_datasheet(self):
        celsius, hpa = pressure_bmp280.BMP280(bmp280()).read()
        self.assertAlmostEqual(celsius, 25.08, places=2)
        self.assertAlmostEqual(hpa, 1006.5327, places=3)

    def test_the_setup(self):
        bus = bmp280()
        pressure_bmp280.BMP280(bus)
        written = [data for _, data in bus.written]
        # A reset first. Then the filter, and last the mode: that starts the measurements.
        self.assertEqual(written[0], b"\xe0\xb6")
        self.assertEqual([data[0] for data in written[1:]], [0xF5, 0xF4])
        self.assertEqual(written[-1][1] & 3, 3)

    def test_another_chip_is_refused(self):
        self.assertRaises(OSError, pressure_bmp280.BMP280, bmp280(chip=0x61))
        self.assertRaises(OSError, pressure_bmp280.BMP280, bmp280(chip=0x00))
        pressure_bmp280.BMP280(bmp280(chip=0x60))

    def test_no_measurement_yet_is_none(self):
        self.assertIsNone(pressure_bmp280.BMP280(bmp280(adc_t=0x80000, adc_p=0x80000)).read())

    def test_altitude(self):
        self.assertAlmostEqual(pressure_bmp280.altitude(1013.25), 0)
        self.assertTrue(990 < pressure_bmp280.altitude(899) < 1005)
        self.assertAlmostEqual(pressure_bmp280.sea_level(899, pressure_bmp280.altitude(899)), 1013.25, places=6)


def nmea(body):
    checksum = 0
    for c in body.encode():
        checksum ^= c
    return ("$%s*%02X\r\n" % (body, checksum)).encode()


class Gps(unittest.TestCase):
    GGA = b"$GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47\r\n"
    RMC = b"$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A\r\n"

    def setUp(self):
        self.gps = gps_nmea.GPS()

    def test_the_test_helper_makes_the_checksum_of_the_standard(self):
        self.assertEqual(nmea("GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,"), self.GGA)

    def test_position_from_gga(self):
        self.gps.feed(self.GGA)
        self.assertTrue(self.gps.fix)
        self.assertAlmostEqual(self.gps.latitude, 48.1173, places=4)
        self.assertAlmostEqual(self.gps.longitude, 11.516667, places=5)
        self.assertEqual((self.gps.altitude, self.gps.satellites, self.gps.hdop), (545.4, 8, 0.9))

    def test_speed_and_time_from_rmc(self):
        self.gps.feed(self.RMC)
        self.assertTrue(self.gps.fix)
        self.assertAlmostEqual(self.gps.speed_kmh, 41.48, places=2)
        self.assertEqual(self.gps.course, 84.4)
        self.assertEqual(self.gps.time, datetime.datetime(1994, 3, 23, 12, 35, 19, tzinfo=datetime.timezone.utc))

    def test_a_wrong_checksum_is_rejected(self):
        self.gps.feed(self.GGA.replace(b"*47", b"*48"))
        self.gps.feed(self.GGA.replace(b"545.4", b"945.4"))
        self.gps.feed(b"$GPGGA,123519,4807.038,N*\r\n$GPGGA\r\n$*00\r\n*\r\n")
        self.assertEqual((self.gps.fix, self.gps.latitude, self.gps.sentences), (False, None, 0))
        self.assertEqual(self.gps.rejected, 6)

    def test_sentences_come_in_pieces(self):
        for i in range(len(self.GGA)):
            self.gps.feed(self.GGA[i:i + 1])
        self.assertEqual((self.gps.fix, self.gps.sentences, self.gps.rejected), (True, 1, 0))

    def test_noise_and_a_line_without_end(self):
        self.gps.feed(b"\xff\x00\xfe noise" + b"x" * 5000)
        self.assertLessEqual(len(self.gps._line), gps_nmea.LINE_MAX)
        self.gps.feed(b"\r\n" + self.GGA)
        self.assertTrue(self.gps.fix)

    def test_other_satellite_systems_and_other_sentences(self):
        self.gps.feed(nmea("GNGGA,000000.00,3351.000,S,15112.000,W,1,05,1.5,10.0,M,0,M,,"))
        self.assertAlmostEqual(self.gps.latitude, -33.85)
        self.assertAlmostEqual(self.gps.longitude, -151.2)
        self.gps.feed(nmea("GPGSV,3,1,11,03,03,111,00,04,15,270,00,06,01,010,00,13,06,292,00"))
        self.assertEqual((self.gps.sentences, self.gps.rejected), (2, 0))

    def test_no_fix(self):
        self.gps.feed(self.GGA)
        self.gps.feed(nmea("GPGGA,123520,,,,,0,00,,,M,,M,,"))
        self.assertEqual((self.gps.fix, self.gps.satellites), (False, 0))
        # The last place stays known.
        self.assertAlmostEqual(self.gps.latitude, 48.1173, places=4)
        self.gps.feed(self.RMC)
        self.gps.feed(nmea("GPRMC,123521,V,,,,,,,230394,,"))
        self.assertFalse(self.gps.fix)

    def test_fields_that_are_no_numbers_are_rejected(self):
        self.gps.feed(nmea("GPGGA,123519,48x7.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,"))
        self.gps.feed(nmea("GPGGA,123519"))
        self.gps.feed(nmea("GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,999999,003.1,W"))
        self.assertEqual((self.gps.fix, self.gps.rejected), (False, 3))


class WebApi(unittest.TestCase):
    def serve(self, **settings):
        self.pin = Pin(GPIO_17, GPIO_OUT, value=0)
        # The file keeps the last write to a register: start each test without one.
        os.pwrite(FD, bytes(4), GPIO_BASE + GPSET0)
        settings.setdefault("outputs", {"relay": self.pin})
        settings.setdefault("timeout", 2)
        self.server = web_api.Server(("127.0.0.1", 0), **settings)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.port = self.server.server_address[1]
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, token=None):
        request = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=body, method=method)
        if token:
            request.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(request, timeout=5) as answer:
                return answer.status, answer.headers.get_content_type(), answer.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.headers.get_content_type(), e.read()

    def test_state(self):
        self.serve(token="secret")
        status, kind, body = self.call("GET", "/api/state")
        state = json.loads(body)
        self.assertEqual((status, kind), (200, "application/json"))
        self.assertEqual(state["outputs"], {"relay": 0})
        self.assertEqual(state["board"], BOARD_NAME)
        self.assertGreater(state["uptime_s"], 0)
        self.assertIn("temperature_c", state)

    def test_page(self):
        self.serve()
        status, kind, body = self.call("GET", "/")
        self.assertEqual((status, kind), (200, "text/html"))
        self.assertIn(b"<title>", body)

    def test_an_output_is_set_with_the_token_only(self):
        self.serve(token="secret")
        on = b'{"value": 1}'
        self.assertEqual(self.call("POST", "/api/outputs/relay", on)[0], 401)
        self.assertEqual(self.call("POST", "/api/outputs/relay", on, token="guess")[0], 401)
        self.assertEqual(reg(GPIO_BASE, GPSET0) & 1 << 17, 0)
        status, _, body = self.call("POST", "/api/outputs/relay", on, token="secret")
        self.assertEqual((status, json.loads(body)), (200, {"relay": 1}))
        self.assertEqual(reg(GPIO_BASE, GPSET0), 1 << 17)
        self.call("POST", "/api/outputs/relay", b'{"value": 0}', token="secret")
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 1 << 17)

    def test_without_a_token_in_the_settings_nothing_is_set(self):
        self.serve(token=None)
        self.assertEqual(self.call("POST", "/api/outputs/relay", b'{"value": 1}')[0], 403)
        self.assertEqual(self.call("POST", "/api/outputs/relay", b'{"value": 1}', token="")[0], 403)

    def test_wrong_requests_get_an_answer_that_says_so(self):
        self.serve(token="secret")
        for method, path, body, status in (
                ("GET", "/nothing", None, 404),
                ("GET", "/../etc/passwd", None, 404),
                ("POST", "/api/outputs/pump", b'{"value": 1}', 404),
                ("POST", "/api/outputs/relay", b'{"value": ', 400),
                ("POST", "/api/outputs/relay", b'{"value": 2}', 400),
                ("POST", "/api/outputs/relay", b'[1]', 400),
                ("POST", "/api/outputs/relay", b'{"value": 1, "pad": "' + b"x" * 2000 + b'"}', 413),
                ("GET", "/api/outputs/relay", None, 405),
                ("POST", "/api/state", b"{}", 405)):
            self.assertEqual(self.call(method, path, body, token="secret")[0], status, (method, path))
        self.assertEqual(reg(GPIO_BASE, GPSET0) & 1 << 17, 0)

    def test_a_client_that_sends_nothing_is_dropped(self):
        self.serve(timeout=0.3)
        start = time.monotonic()
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as client:
            self.assertEqual(client.recv(100), b"")
        self.assertLess(time.monotonic() - start, 2)

    def test_no_more_clients_at_once_than_the_limit(self):
        self.serve(timeout=3, clients=2)
        held = [socket.create_connection(("127.0.0.1", self.port), timeout=5) for _ in range(2)]
        try:
            time.sleep(0.2)
            start = time.monotonic()
            with socket.create_connection(("127.0.0.1", self.port), timeout=5) as client:
                self.assertEqual(client.recv(100), b"")
            self.assertLess(time.monotonic() - start, 1)
        finally:
            for client in held:
                client.close()
        # With room again, the next one is served.
        time.sleep(0.2)
        self.assertEqual(self.call("GET", "/api/state")[0], 200)


class Service(unittest.TestCase):
    def test_a_task_keeps_its_rhythm(self):
        task = service_watchdog.Every(10, now=100)
        self.assertEqual([task.due(t) for t in (100, 105, 110, 111)], [True, False, True, False])
        # Late once: it runs once, and the next time is on the grid again.
        self.assertEqual([task.due(t) for t in (137, 139, 140)], [True, False, True])

    def test_backoff_doubles_up_to_the_limit(self):
        wait = service_watchdog.Backoff(1, 60)
        self.assertEqual([wait.next() for _ in range(8)], [1, 2, 4, 8, 16, 32, 60, 60])
        wait.reset()
        self.assertEqual(wait.next(), 1)

    def test_healthy_while_every_part_reports_in_time(self):
        health = service_watchdog.Health({"sensor": 5, "network": 30}, now=0)
        self.assertEqual(health.late(now=3), [])
        self.assertEqual(health.late(now=6), ["sensor"])
        health.alive("sensor", now=6)
        self.assertEqual(health.late(now=8), [])
        self.assertEqual(health.late(now=40), ["network", "sensor"])
        self.assertRaises(KeyError, health.alive, "motor", 1)


class ButtonEvents(unittest.TestCase):
    def setUp(self):
        self.button = button_events.Button(long_s=0.8, double_s=0.3)

    def test_click(self):
        self.assertEqual(self.button.edge(True, 10.0), [])
        self.assertEqual(self.button.edge(False, 10.1), [])
        self.assertEqual(self.button.tick(10.3), [])
        self.assertEqual(self.button.tick(10.41), ["click"])
        self.assertEqual(self.button.tick(11.0), [])

    def test_double_click(self):
        self.button.edge(True, 10.0)
        self.button.edge(False, 10.1)
        self.button.edge(True, 10.25)
        self.assertEqual(self.button.edge(False, 10.35), ["double"])
        self.assertEqual(self.button.tick(11.0), [])

    def test_long_press(self):
        self.button.edge(True, 10.0)
        self.assertEqual(self.button.tick(10.7), [])
        self.assertEqual(self.button.tick(10.8), ["long"])
        self.assertEqual(self.button.tick(12.0), [])
        self.assertEqual(self.button.edge(False, 12.5), [])
        self.assertEqual(self.button.tick(13.0), [])

    def test_timeout_is_the_time_to_the_next_event(self):
        self.assertIsNone(self.button.timeout(10.0))
        self.button.edge(True, 10.0)
        self.assertAlmostEqual(self.button.timeout(10.5), 0.3)
        self.button.edge(False, 10.6)
        self.assertAlmostEqual(self.button.timeout(10.7), 0.2)
        self.assertEqual(self.button.timeout(20.0), 0)
        self.button.tick(20.0)
        self.assertIsNone(self.button.timeout(20.0))

    def test_an_edge_that_cannot_be_is_ignored(self):
        self.assertEqual(self.button.edge(False, 10.0), [])
        self.assertEqual(self.button.tick(11.0), [])
        self.button.edge(True, 12.0)
        self.assertEqual(self.button.edge(True, 12.1), [])
        self.assertEqual(self.button.tick(12.8), ["long"])


class Thermostat(unittest.TestCase):
    def test_hysteresis_and_shortest_times(self):
        heat = thermostat_ds18b20.Thermostat(setpoint=21.0, hysteresis=0.5, min_on=60, min_off=60)
        self.assertTrue(heat.update(20.0, now=1000))
        # In the band: as it is.
        self.assertTrue(heat.update(21.2, now=1010))
        # Warm enough, but on for less than a minute: the heater is not switched yet.
        self.assertTrue(heat.update(21.6, now=1030))
        self.assertFalse(heat.update(21.6, now=1061))
        self.assertFalse(heat.update(20.0, now=1070))
        self.assertTrue(heat.update(20.0, now=1121))

    def test_cooling_is_the_other_way(self):
        cool = thermostat_ds18b20.Thermostat(setpoint=4.0, hysteresis=1.0, min_on=0, min_off=0, heating=False)
        self.assertEqual([cool.update(t, now=i) for i, t in enumerate((3.0, 4.5, 5.1, 4.5, 2.9))],
                         [False, False, True, True, False])

    def test_without_the_sensor_the_output_goes_off(self):
        heat = thermostat_ds18b20.Thermostat(setpoint=21.0, hysteresis=0.5, min_on=600, min_off=0, misses=3)
        self.assertTrue(heat.update(15.0, now=0))
        self.assertTrue(heat.update(None, now=2))
        self.assertTrue(heat.update(None, now=4))
        # The third time in a row: off at once, the shortest time does not count.
        self.assertFalse(heat.update(None, now=6))
        self.assertFalse(heat.update(None, now=8))
        self.assertTrue(heat.update(15.0, now=10))

    def test_a_reading_that_cannot_be_true(self):
        valid = thermostat_ds18b20.valid
        self.assertEqual([valid(t) for t in (21.5, -55.0, 125.0, 85.0, -60.0, 130.0, None, float("nan"))],
                         [True, True, True, False, False, False, False, False])


class Fan(unittest.TestCase):
    def setUp(self):
        self.fan = fan_pwm.FanCurve(low=45, high=70, minimum=0.3, hysteresis=3, kick_s=1)

    def test_the_curve(self):
        self.assertEqual(self.fan.duty(40, now=0), 0)
        self.fan.duty(45, now=10)
        self.assertAlmostEqual(self.fan.duty(45, now=12), 0.3)
        self.assertAlmostEqual(self.fan.duty(57.5, now=13), 0.65)
        self.assertEqual(self.fan.duty(70, now=14), 1.0)
        self.assertEqual(self.fan.duty(95, now=15), 1.0)

    def test_it_starts_at_full_speed(self):
        # A fan at rest does not start at a low duty.
        self.assertEqual(self.fan.duty(50, now=100), 1.0)
        self.assertEqual(self.fan.duty(50, now=100.5), 1.0)
        self.assertAlmostEqual(self.fan.duty(50, now=101), 0.44)

    def test_it_stops_some_degrees_under_the_start(self):
        self.fan.duty(50, now=0)
        self.assertAlmostEqual(self.fan.duty(43, now=5), 0.3)
        self.assertEqual(self.fan.duty(41.9, now=6), 0)
        self.assertEqual(self.fan.duty(44, now=7), 0)

    def test_without_a_temperature_it_runs_at_full_speed(self):
        self.assertEqual(self.fan.duty(None, now=0), 1.0)
        self.assertEqual(self.fan.duty(None, now=50), 1.0)


def mpu6050(ax=0, ay=0, az=16384, gx=0, gy=0, gz=0, chip=0x68):
    registers = {0x75: chip}
    registers.update({0x3B + i: b for i, b in enumerate(struct.pack(">7h", ax, ay, az, 0, gx, gy, gz))})
    return Bus(registers)


class Motion(unittest.TestCase):
    def test_units(self):
        bus = mpu6050(16384, 0, -8192, 131, -262, 0)
        imu = motion_mpu6050.MPU6050(bus)
        self.assertEqual(imu.read(), (1.0, 0.0, -0.5, 1.0, -2.0, 0.0))
        # Woken up, with the clock of the gyroscope.
        self.assertIn((0x68, b"\x6b\x01"), bus.written)

    def test_another_chip_is_refused(self):
        self.assertRaises(OSError, motion_mpu6050.MPU6050, mpu6050(chip=0x12))

    def test_the_rest_value_of_the_gyroscope_is_taken_off(self):
        imu = motion_mpu6050.MPU6050(mpu6050(gx=131, gy=-131, gz=262))
        imu.calibrate(samples=10, gap_ms=0)
        self.assertEqual(imu.read()[3:], (0.0, 0.0, 0.0))

    def test_attitude_starts_from_gravity(self):
        level = motion_mpu6050.Attitude()
        self.assertEqual(level.update(0, 0, 1, 0, 0, 0.01), (0.0, 0.0))
        tilted = motion_mpu6050.Attitude()
        roll, pitch = tilted.update(0, 0.7071, 0.7071, 0, 0, 0.01)
        self.assertAlmostEqual(roll, 45.0, places=3)
        self.assertAlmostEqual(pitch, 0.0, places=3)
        nose_up = motion_mpu6050.Attitude()
        self.assertAlmostEqual(nose_up.update(-0.5, 0, 0.866, 0, 0, 0.01)[1], 30.0, places=1)

    def test_attitude_follows_the_gyroscope_and_is_held_by_gravity(self):
        gyro_only = motion_mpu6050.Attitude(alpha=1.0)
        gyro_only.update(0, 0, 1, 0, 0, 0.01)
        self.assertAlmostEqual(gyro_only.update(0, 0, 1, 10, 0, 1.0)[0], 10.0)
        both = motion_mpu6050.Attitude(alpha=0.98)
        both.update(0, 0, 1, 0, 0, 0.01)
        for _ in range(500):
            roll, _ = both.update(0, 1, 0, 0, 0, 0.01)
        self.assertAlmostEqual(roll, 90.0, delta=1.0)


class Broker(threading.Thread):
    """A broker for one client: answers as the test says, and keeps the packets it got."""

    def __init__(self, connack=b"\x20\x02\x00\x00", ack=True):
        super().__init__(daemon=True)
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.connack, self.ack = connack, ack
        self.packets = []
        self.start()

    def packet(self, client):
        head = client.recv(1)
        if not head:
            return None
        length, shift = 0, 0
        while True:
            byte = client.recv(1)[0]
            length |= (byte & 127) << shift
            shift += 7
            if not byte & 128:
                break
        body = b""
        while len(body) < length:
            body += client.recv(length - len(body))
        return head[0], body

    def run(self):
        with self.listener:
            client, _ = self.listener.accept()
        with client:
            while True:
                packet = self.packet(client)
                if packet is None:
                    return
                kind, body = packet
                self.packets.append(packet)
                if kind == 0x10:
                    client.sendall(self.connack)
                elif kind & 0xF6 == 0x32 and self.ack:
                    topic = struct.unpack_from(">H", body)[0]
                    client.sendall(b"\x40\x02" + body[2 + topic:4 + topic])
                elif kind == 0xC0:
                    client.sendall(b"\xd0\x00")
                elif kind == 0xE0:
                    return


class Mqtt(unittest.TestCase):
    def test_the_length_of_a_packet(self):
        # The table of the standard.
        for n, text in ((0, "00"), (127, "7f"), (128, "8001"), (16383, "ff7f"), (16384, "808001"),
                        (2097151, "ffff7f"), (2097152, "80808001"), (268435455, "ffffff7f")):
            self.assertEqual(telemetry_mqtt.encode_length(n), bytes.fromhex(text), n)
        self.assertRaises(ValueError, telemetry_mqtt.encode_length, 268435456)

    def test_connect_packet(self):
        self.assertEqual(telemetry_mqtt.packet_connect("pi", keepalive=60),
                         bytes.fromhex("100e00044d5154540402003c00027069"))
        packet = telemetry_mqtt.packet_connect("pi", keepalive=10, username="u", password="pw",
                                               will=("t", b"off"))
        # User, password, the last message kept by the broker at QoS 1, and a clean session.
        self.assertEqual(packet[9], 0x80 | 0x40 | 0x20 | 0x08 | 0x04 | 0x02)
        self.assertEqual(packet[12:], b"\x00\x02pi\x00\x01t\x00\x03off\x00\x01u\x00\x02pw")

    def test_publish_packet(self):
        self.assertEqual(telemetry_mqtt.packet_publish("a/b", b"hi"), bytes.fromhex("30070003612f626869"))
        self.assertEqual(telemetry_mqtt.packet_publish("a/b", b"hi", qos=1, packet_id=10, retain=True),
                         bytes.fromhex("33090003612f62000a6869"))
        for topic in ("", "a/#", "a/+/b", "a\0b"):
            self.assertRaises(ValueError, telemetry_mqtt.packet_publish, topic, b"x")

    def test_a_session(self):
        broker = Broker()
        client = telemetry_mqtt.MQTT("127.0.0.1", broker.port, "pi", keepalive=30, timeout=2)
        client.connect()
        client.publish("pi/state", b'{"t": 41.2}')
        client.publish("pi/alarm", b"hot", qos=1)
        client.ping()
        client.disconnect()
        broker.join(5)
        self.assertEqual([kind for kind, _ in broker.packets], [0x10, 0x30, 0x32, 0xC0, 0xE0])
        self.assertEqual(broker.packets[1][1], b"\x00\x08pi/state" + b'{"t": 41.2}')
        self.assertEqual(broker.packets[2][1], b"\x00\x08pi/alarm\x00\x01hot")

    def test_a_broker_that_refuses(self):
        broker = Broker(connack=b"\x20\x02\x00\x05")
        client = telemetry_mqtt.MQTT("127.0.0.1", broker.port, "pi", timeout=2)
        self.assertRaises(OSError, client.connect)

    def test_a_message_that_is_not_confirmed_is_an_error(self):
        broker = Broker(ack=False)
        client = telemetry_mqtt.MQTT("127.0.0.1", broker.port, "pi", timeout=0.3)
        client.connect()
        self.assertRaises(OSError, client.publish, "pi/alarm", b"hot", 1)
        # The connection is closed then: the next call says so at once.
        self.assertRaises(OSError, client.publish, "pi/state", b"x")

    def test_no_broker(self):
        listener = socket.create_server(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.close()
        self.assertRaises(OSError, telemetry_mqtt.MQTT("127.0.0.1", port, "pi", timeout=1).connect)


class Run(unittest.TestCase):
    """An example as a program, on a chip of its own: it starts, works, and a stop signal ends it cleanly."""

    def run_until(self, name, taken):
        """Start the example, wait until taken(fd) is true, stop it. Returns its status, its log and the chip."""
        mem = tempfile.mkstemp(prefix="oraspi-mem-")[1]
        self.addCleanup(os.unlink, mem)
        fd = os.open(mem, os.O_RDWR)
        self.addCleanup(os.close, fd)
        os.ftruncate(fd, 0x1000000)
        env = dict(os.environ, ORASPI_MEM=mem, ORASPI_LOG="info", PYTHONPATH=SDK)
        process = subprocess.Popen([sys.executable, "-B", os.path.join(SDK, "examples", name)], env=env,
                                   stderr=subprocess.PIPE, text=True)
        end = time.monotonic() + 20
        while not taken(fd) and time.monotonic() < end and process.poll() is None:
            time.sleep(0.01)
        # In its loop now, with the handlers of app_run set.
        time.sleep(0.2)
        process.send_signal(signal.SIGTERM)
        log = process.communicate(timeout=20)[1]
        return process.returncode, log, fd

    @staticmethod
    def mode(fd, pin):
        word = struct.unpack("<I", os.pread(fd, 4, GPIO_BASE + GPFSEL0 + 4 * (pin // 10)))[0]
        return word >> pin % 10 * 3 & 7

    def test_fan(self):
        status, log, fd = self.run_until("fan_pwm.py", lambda fd: self.mode(fd, PWM_0) != GPIO_IN)
        self.assertEqual(status, 0, log)
        self.assertRegex(log, r" INFO  fan_pwm: fan at \d+%, chip at ")
        self.assertNotIn("Traceback", log)
        # The pin is free again, so a fan with four wires runs at full speed by itself.
        self.assertEqual(self.mode(fd, PWM_0), GPIO_IN)
        self.assertEqual(struct.unpack("<I", os.pread(fd, 4, PWM_BASE + PWM_CTL))[0], 0)

    def test_distance(self):
        status, log, fd = self.run_until("distance_hcsr04.py", lambda fd: self.mode(fd, GPIO_23) == GPIO_OUT)
        self.assertEqual((status, log), (0, ""))
        self.assertEqual(self.mode(fd, GPIO_23), GPIO_IN)


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        os.unlink(MEM)
