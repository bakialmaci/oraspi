"""Tests of oraspi.py on a PC. A file takes the place of the chip (ORASPI_MEM),
so every register that the library writes can be read back here.

    python3 tests/test_oraspi.py
"""
import os
import re
import struct
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SDK = os.path.join(ROOT, "layers/meta-oraspi/recipes-core/oraspi-sdk/files")
MEM = tempfile.mkstemp(prefix="oraspi-mem-")[1]
os.environ["ORASPI_MEM"] = MEM
sys.dont_write_bytecode = True
sys.path.insert(0, SDK)

import oraspi  # noqa: E402
from oraspi import *  # noqa: E402,F401,F403

FD = os.open(MEM, os.O_RDWR)


def reg(block, offset):
    return struct.unpack("<I", os.pread(FD, 4, block + offset))[0]


def poke(block, offset, value):
    os.pwrite(FD, struct.pack("<I", value), block + offset)


class Gpio(unittest.TestCase):
    def test_mode_sets_three_bits_of_one_pin(self):
        for pin in range(GPIO_MAX + 1):
            for mode in (GPIO_OUT, GPIO_ALT0, GPIO_ALT5, GPIO_ALT3, GPIO_IN):
                gpio_mode(pin, mode)
                self.assertEqual(gpio_get_mode(pin), mode)
                self.assertEqual(reg(GPIO_BASE, GPFSEL0 + 4 * (pin // 10)), mode << pin % 10 * 3)

    def test_mode_keeps_the_other_pins(self):
        gpio_mode(GPIO_10, GPIO_ALT0)
        gpio_mode(GPIO_19, GPIO_OUT)
        gpio_mode(GPIO_11, GPIO_ALT0)
        self.assertEqual(reg(GPIO_BASE, GPFSEL1), 4 | 4 << 3 | 1 << 27)
        for pin in (GPIO_10, GPIO_11, GPIO_19):
            gpio_mode(pin, GPIO_IN)

    def test_write_uses_the_set_and_clear_registers(self):
        gpio_write(GPIO_17, 1)
        self.assertEqual(reg(GPIO_BASE, GPSET0), 1 << 17)
        gpio_write(GPIO_17, 0)
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 1 << 17)
        gpio_write(GPIO_LED_ACT, 1)
        self.assertEqual(reg(GPIO_BASE, GPSET1), 1 << 15)
        gpio_set_mask(0x00C0)
        self.assertEqual(reg(GPIO_BASE, GPSET0), 0x00C0)
        gpio_clear_mask(0x0300)
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 0x0300)

    def test_read_takes_the_level_register(self):
        poke(GPIO_BASE, GPLEV0, 1 << 27 | 1 << 4)
        poke(GPIO_BASE, GPLEV1, 1 << 15)
        self.assertEqual([gpio_read(p) for p in (GPIO_4, GPIO_5, GPIO_27, GPIO_LED_ACT)], [1, 0, 1, 1])
        self.assertEqual(gpio_read_all(), 1 << 27 | 1 << 4)
        poke(GPIO_BASE, GPLEV0, 0)
        poke(GPIO_BASE, GPLEV1, 0)

    def test_pin_object(self):
        led = Pin(GPIO_22, GPIO_OUT, value=1)
        self.assertEqual(reg(GPIO_BASE, GPSET0), 1 << 22)
        self.assertEqual(gpio_get_mode(GPIO_22), GPIO_OUT)
        led.off()
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 1 << 22)
        led.on()
        self.assertEqual(reg(GPIO_BASE, GPSET0), 1 << 22)
        led.value = 0
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 1 << 22)
        poke(GPIO_BASE, GPLEV0, 1 << 22)
        self.assertEqual((led.read(), led.value), (1, 1))
        poke(GPIO_BASE, GPLEV0, 0)
        gpio_mode(GPIO_22, GPIO_IN)

    def test_pin_without_a_mode_changes_nothing(self):
        gpio_mode(GPIO_14, GPIO_ALT5)
        Pin(GPIO_14)
        self.assertEqual(gpio_get_mode(GPIO_14), GPIO_ALT5)
        gpio_mode(GPIO_14, GPIO_IN)

    def test_pull_ends_with_the_registers_at_rest(self):
        gpio_pull(GPIO_17, PULL_UP)
        self.assertEqual((reg(GPIO_BASE, GPPUD), reg(GPIO_BASE, GPPUDCLK0)), (0, 0))
        gpio_pull(GPIO_17, PULL_KEEP)

    def test_a_number_that_is_no_gpio_is_an_error(self):
        for bad in (-1, GPIO_MAX + 1, 100, "17", None, 1.5):
            for call in (lambda: gpio_write(bad, 1), lambda: gpio_read(bad), lambda: gpio_mode(bad, GPIO_OUT),
                         lambda: gpio_get_mode(bad), lambda: gpio_pull(bad, PULL_UP), lambda: Pin(bad),
                         lambda: gpio_pulse(bad, 10)):
                self.assertRaises(ValueError, call)

    def test_pulse_in_gives_up_after_the_timeout(self):
        start = time.monotonic()
        self.assertIsNone(gpio_pulse_in(GPIO_26, 1, 20000))
        self.assertLess(time.monotonic() - start, 0.5)


class Pwm(unittest.TestCase):
    def tearDown(self):
        for pin in (PWM_0, PWM_1, PWM_0_ALT, PWM_1_ALT):
            pwm_stop(pin)

    def test_start_sets_the_clock_the_period_and_the_pin(self):
        pwm_start(PWM_0, 1000, 0.25)
        self.assertEqual(reg(CM_BASE, CM_PWMDIV), CM_PASSWD | 2 << CM_DIV_INT_SHIFT)
        self.assertEqual(reg(CM_BASE, CM_PWMCTL), CM_PASSWD | CM_CTL_ENAB | CM_SRC_PLLD)
        self.assertEqual(reg(PWM_BASE, PWM_RNG1), PWM_CLOCK_HZ // 1000)
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), PWM_CLOCK_HZ // 1000 // 4)
        self.assertEqual(reg(PWM_BASE, PWM_CTL), PWM_CTL_MSEN | PWM_CTL_PWEN)
        self.assertEqual(gpio_get_mode(PWM_0), GPIO_ALT5)

    def test_the_two_channels_do_not_touch_each_other(self):
        pwm_start(PWM_0_ALT, 100, 0.5)
        pwm_start(PWM_1, 50, 1.0)
        self.assertEqual(gpio_get_mode(PWM_0_ALT), GPIO_ALT0)
        self.assertEqual(reg(PWM_BASE, PWM_RNG2), PWM_CLOCK_HZ // 50)
        self.assertEqual(reg(PWM_BASE, PWM_DAT2), PWM_CLOCK_HZ // 50)
        self.assertEqual(reg(PWM_BASE, PWM_CTL), (PWM_CTL_MSEN | PWM_CTL_PWEN) * 0x101)
        pwm_stop(PWM_1)
        self.assertEqual(reg(PWM_BASE, PWM_CTL), PWM_CTL_MSEN | PWM_CTL_PWEN)
        self.assertEqual(gpio_get_mode(PWM_1), GPIO_IN)
        pwm_duty(PWM_0_ALT, 0.1)
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), PWM_CLOCK_HZ // 100 // 10)

    def test_duty_stays_in_the_period(self):
        pwm_start(PWM_0, 1000, 7.0)
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), reg(PWM_BASE, PWM_RNG1))
        pwm_duty(PWM_0, -1)
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), 0)

    def test_objects(self):
        with PWM(PWM_1, hz=2000, duty=0.5) as pwm:
            self.assertEqual(reg(PWM_BASE, PWM_RNG2), PWM_CLOCK_HZ // 2000)
            pwm.duty = 0.25
            self.assertEqual((pwm.duty, reg(PWM_BASE, PWM_DAT2)), (0.25, PWM_CLOCK_HZ // 2000 // 4))
        self.assertEqual(gpio_get_mode(PWM_1), GPIO_IN)
        servo = Servo(PWM_0)
        servo.angle = 90
        # 1500 us of the 20000 us of a period.
        self.assertEqual(reg(PWM_BASE, PWM_RNG1), PWM_CLOCK_HZ // SERVO_HZ)
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), PWM_CLOCK_HZ // SERVO_HZ * 1500 // 20000)
        servo.angle = 400
        self.assertEqual(servo.angle, 180)

    def test_other_pins_and_frequencies_are_errors(self):
        self.assertRaises(ValueError, pwm_start, GPIO_17, 1000, 0.5)
        self.assertRaises(ValueError, pwm_start, PWM_0, 0, 0.5)
        self.assertRaises(ValueError, pwm_start, PWM_0, 2 * PWM_MAX_HZ, 0.5)
        self.assertRaises(ValueError, pwm_duty, GPIO_4, 0.5)


class Board(unittest.TestCase):
    def test_header(self):
        self.assertEqual([pin_to_gpio(p) for p in (1, 2, 3, 6, 11, 12, 40)],
                         [PIN_3V3, PIN_5V, GPIO_2, PIN_GND, GPIO_17, GPIO_18, GPIO_21])
        gpios = [pin_to_gpio(p) for p in range(1, BOARD_HEADER_PINS + 1)]
        self.assertEqual(sorted(g for g in gpios if g >= 0), list(range(GPIO_HEADER_MAX + 1)))
        self.assertEqual((gpios.count(PIN_GND), gpios.count(PIN_3V3), gpios.count(PIN_5V)), (8, 2, 2))
        for position, gpio in enumerate(gpios, 1):
            if gpio >= 0:
                self.assertEqual(gpio_to_pin(gpio), position)
                self.assertEqual(getattr(oraspi, "PIN_%d" % position), gpio)
        self.assertEqual(gpio_to_pin(GPIO_LED_ACT), 0)
        self.assertRaises(ValueError, pin_to_gpio, 0)
        self.assertRaises(ValueError, pin_to_gpio, 41)

    def test_names_of_the_datasheet(self):
        self.assertEqual(gpio_alt_name(GPIO_2, GPIO_ALT0), "SDA1")
        self.assertEqual(gpio_alt_name(GPIO_14, GPIO_ALT5), "TXD1")
        self.assertEqual(gpio_alt_name(GPIO_18, GPIO_ALT5), "PWM0")
        self.assertEqual(gpio_alt_name(GPIO_12, GPIO_ALT0), "PWM0")
        self.assertIsNone(gpio_alt_name(GPIO_2, GPIO_OUT))
        self.assertIsNone(gpio_alt_name(GPIO_LED_ACT, GPIO_ALT0))
        self.assertEqual([gpio_reset_pull(p) for p in (0, 8, 9, 27)], [PULL_UP, PULL_UP, PULL_DOWN, PULL_DOWN])

    def test_time(self):
        a = micros()
        delay_us(3000)
        b = micros()
        self.assertGreaterEqual(b - a, 3000)
        self.assertLess(b - a, 200000)
        self.assertGreaterEqual(millis(), a // 1000)


class Devices(unittest.TestCase):
    """What can be checked of the kernel devices without them: a plain file takes their place."""

    def setUp(self):
        self.file = tempfile.mkstemp(prefix="oraspi-dev-")[1]

    def tearDown(self):
        os.unlink(self.file)

    def test_a_device_closes_once_and_by_itself(self):
        bus = I2C(self.file)
        fd = bus.fd
        bus.close()
        bus.close()
        self.assertRaises(OSError, os.fstat, fd)
        fd = I2C(self.file).fd
        self.assertRaises(OSError, os.fstat, fd)
        with I2C(self.file) as bus:
            fd = bus.fd
        self.assertRaises(OSError, os.fstat, fd)

    def test_a_value_that_does_not_fit_is_a_value_error(self):
        with I2C(self.file) as bus:
            self.assertRaises(ValueError, bus.transfer, 0x48, bytes(70000))
            self.assertRaises(ValueError, bus.transfer, -1, b"x")
            self.assertRaises(ValueError, bus.transfer, 0x48)
            # A file is no I2C bus: the kernel says so.
            self.assertRaises(OSError, bus.transfer, 0x48, b"x")
        self.assertRaises(ValueError, SPI, self.file, hz=-1)
        self.assertRaises(ValueError, SPI, self.file, mode=256)
        self.assertRaises(ValueError, UART, self.file, baud=-9600)
        self.assertRaises(OSError, SPI, self.file)
        self.assertRaises(OSError, UART, self.file)

    def test_a_watchdog_that_cannot_be_set_is_not_left_on(self):
        name, oraspi.WATCHDOG = oraspi.WATCHDOG, self.file
        mem = oraspi._MEM
        try:
            # With a file in the place of the chip the watchdog of this computer stays off.
            self.assertEqual(watchdog_start(10), 10)
            watchdog_feed()
            watchdog_stop()
            self.assertEqual((oraspi._watchdog, os.path.getsize(self.file)), (-1, 0))
            # As on the board, with a file in the place of the device.
            oraspi._MEM = None
            for bad in (0, WATCHDOG_MAX_S + 1, -3):
                self.assertRaises(ValueError, watchdog_start, bad)
                # Refused before the device was opened: the open is what starts a watchdog.
                self.assertEqual(oraspi._watchdog, -1)
            # A file is no watchdog. The call ends with it closed, after the "V" that stops one.
            self.assertRaises(OSError, watchdog_start, 10)
            self.assertEqual(oraspi._watchdog, -1)
            with open(self.file, "rb") as f:
                self.assertEqual(f.read(), b"V")
        finally:
            oraspi.WATCHDOG, oraspi._MEM = name, mem

    def test_memory_is_mapped_on_a_raspberry_pi_only(self):
        mem, peri = oraspi._MEM, oraspi._peri_base
        try:
            # A device tree of another board gives no base: nothing may be opened then.
            oraspi._MEM, oraspi._peri_base = None, lambda: 0
            gpio = oraspi._map()[0]
            self.assertIsInstance(gpio, oraspi._NoChip)
            self.assertRaises(OSError, gpio.__getitem__, 0)
        finally:
            oraspi._MEM, oraspi._peri_base = mem, peri


def c_defines():
    """The constants of oraspi.h: name and the text of the value."""
    found = {}
    with open(os.path.join(SDK, "oraspi.h")) as f:
        for line in f:
            m = re.match(r"#define (\w+) +(.+?)\s*(/\*.*)?$", line)
            if m:
                found[m.group(1)] = m.group(2)
    return found


class SameNamesInBothFiles(unittest.TestCase):
    """oraspi.h and oraspi.py are one library in two languages."""

    # Parts of the C file only: its guards, and what its implementation needs.
    C_ONLY = re.compile(r"^(_GNU_SOURCE|ORASPI_(?!VERSION).*)$")

    def test_constants(self):
        c = {k: v for k, v in c_defines().items() if not self.C_ONLY.match(k)}
        py = {k: v for k, v in vars(oraspi).items()
              if k.isupper() and not k.startswith("_") and not isinstance(v, type)}
        self.assertEqual(sorted(set(c) - set(py)), [], "in oraspi.h, not in oraspi.py")
        self.assertEqual(sorted(set(py) - set(c)), [], "in oraspi.py, not in oraspi.h")
        self.assertGreater(len(c), 200)
        for name, text in c.items():
            self.assertEqual(eval(text, {}, py), py[name], name)

    def test_alt_functions(self):
        with open(os.path.join(SDK, "oraspi.h")) as f:
            table = re.search(r"oraspi_alt\[.*?\] = \{\n(.*?)\n\};", f.read(), re.S).group(1)
        rows = [tuple(None if w == "NULL" else w.strip('"') for w in re.findall(r'"\w+"|NULL', row))
                for row in table.split("\n")]
        self.assertEqual(rows, list(oraspi._ALT))
        # The settings menu shows the same table.
        with open(os.path.join(ROOT, "oraspi")) as f:
            menu = dict(re.findall(r'^alt_(\d+)="(.*)"$', f.read(), re.M))
        self.assertEqual([tuple(None if w == "-" else w for w in menu[str(p)].split()) for p in range(len(rows))], rows)

    def test_header(self):
        with open(os.path.join(SDK, "oraspi.h")) as f:
            table = re.search(r"oraspi_header\[.*?\] = \{\n(.*?)\n\};", f.read(), re.S).group(1)
        self.assertEqual([getattr(oraspi, name) for name in re.findall(r"\w+", table)], list(oraspi._HEADER))
        with open(os.path.join(ROOT, "oraspi")) as f:
            menu = re.search(r'^HEADER="(.*)"$', f.read(), re.M).group(1).split()
        names = {"3V3": PIN_3V3, "5V": PIN_5V, "GND": PIN_GND}
        self.assertEqual([names[t] if t in names else int(t) for t in menu], list(oraspi._HEADER))

    def test_functions(self):
        with open(os.path.join(SDK, "oraspi.h")) as f:
            head = f.read().split("#ifdef ORASPI_IMPLEMENTATION")[0]
        c = set(re.findall(r"^(?:static inline )?[\w ]+?\**(\w+)\(.*\)(?:;|$)", head, re.M))
        for name in ("gpio_mode", "gpio_get_mode", "gpio_pull", "gpio_write", "gpio_read", "gpio_toggle",
                     "gpio_set_mask", "gpio_clear_mask", "gpio_read_all", "gpio_pulse", "gpio_pulse_in", "gpio_watch",
                     "gpio_wait", "pin_to_gpio", "gpio_to_pin", "gpio_alt_name", "gpio_reset_pull", "micros", "millis",
                     "delay_us", "delay_ms", "pwm_start", "pwm_duty", "pwm_stop", "w1_temperature", "watchdog_start",
                     "watchdog_feed", "watchdog_stop", "board_temperature", "board_throttled", "board_serial",
                     "led_set"):
            self.assertIn(name, c, "not in oraspi.h")
            self.assertTrue(callable(getattr(oraspi, name, None)), name + " is not in oraspi.py")


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        os.unlink(MEM)
