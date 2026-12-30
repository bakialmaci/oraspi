"""Tests of oraspi.py on a PC. A file takes the place of the chip (ORASPI_MEM),
so every register that the library writes can be read back here.

    python3 tests/test_oraspi.py
"""
import os
import re
import resource
import signal
import struct
import subprocess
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


def mode_of(pin, fd=None):
    """The function select bits of a pin, from the file."""
    word = struct.unpack("<I", os.pread(FD if fd is None else fd, 4, GPIO_BASE + GPFSEL0 + 4 * (pin // 10)))[0]
    return word >> pin % 10 * 3 & 7


class Stderr:
    """What is written to stderr in a with block, as text."""

    def __enter__(self):
        self.file = tempfile.TemporaryFile()
        self.saved = os.dup(2)
        os.dup2(self.file.fileno(), 2)
        return self

    def __exit__(self, *exc):
        os.dup2(self.saved, 2)
        os.close(self.saved)
        self.file.seek(0)
        self.text = self.file.read().decode()
        self.file.close()


class Program:
    """A Python program that uses the library, run on a chip of its own.

    After the with block: status, out and err, and the file of the chip in fd.
    """

    def __init__(self, body, stop=None, before=None, **env):
        self.mem = tempfile.mkstemp(prefix="oraspi-mem-")[1]
        self.fd = os.open(self.mem, os.O_RDWR)
        os.ftruncate(self.fd, 0x1000000)
        if before:
            before(self.fd)
        env = dict(os.environ, ORASPI_MEM=self.mem, PYTHONPATH=SDK, **env)
        self.process = subprocess.Popen([sys.executable, "-B", "-c", "from oraspi import *\n" + body], env=env,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.out = ""
        if stop is not None:
            # The program says "ready" when it is in its loop.
            self.out = self.process.stdout.readline()
            self.process.send_signal(stop)
        out, self.err = self.process.communicate(timeout=20)
        self.out += out
        self.status = self.process.returncode

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        os.close(self.fd)
        os.unlink(self.mem)

    def reg(self, block, offset):
        return struct.unpack("<I", os.pread(self.fd, 4, block + offset))[0]


class Gpio(unittest.TestCase):
    def test_mode_sets_three_bits_of_one_pin(self):
        for pin in range(GPIO_MAX + 1):
            for mode in (GPIO_OUT, GPIO_ALT0, GPIO_ALT5, GPIO_ALT3, GPIO_IN):
                Pin(pin).mode = mode
                self.assertEqual(Pin(pin).mode, mode)
                self.assertEqual(reg(GPIO_BASE, GPFSEL0 + 4 * (pin // 10)), mode << pin % 10 * 3)

    def test_mode_keeps_the_other_pins(self):
        Pin(GPIO_10, GPIO_ALT0)
        Pin(GPIO_19, GPIO_OUT)
        Pin(GPIO_11, GPIO_ALT0)
        self.assertEqual(reg(GPIO_BASE, GPFSEL1), 4 | 4 << 3 | 1 << 27)
        for pin in (GPIO_10, GPIO_11, GPIO_19):
            Pin(pin, GPIO_IN)

    def test_write_uses_the_set_and_clear_registers(self):
        pin = Pin(GPIO_17)
        pin.write(1)
        self.assertEqual(reg(GPIO_BASE, GPSET0), 1 << 17)
        pin.write(0)
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 1 << 17)
        Pin(GPIO_LED_ACT).on()
        self.assertEqual(reg(GPIO_BASE, GPSET1), 1 << 15)
        gpio_set_mask(0x00C0)
        self.assertEqual(reg(GPIO_BASE, GPSET0), 0x00C0)
        gpio_clear_mask(0x0300)
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 0x0300)

    def test_read_takes_the_level_register(self):
        poke(GPIO_BASE, GPLEV0, 1 << 27 | 1 << 4)
        poke(GPIO_BASE, GPLEV1, 1 << 15)
        self.assertEqual([Pin(p).read() for p in (GPIO_4, GPIO_5, GPIO_27, GPIO_LED_ACT)], [1, 0, 1, 1])
        self.assertEqual(gpio_read_all(), 1 << 27 | 1 << 4)
        # The level is high, so toggle makes the pin low.
        Pin(GPIO_27).toggle()
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 1 << 27)
        poke(GPIO_BASE, GPLEV0, 0)
        poke(GPIO_BASE, GPLEV1, 0)

    def test_pin_object(self):
        led = Pin(GPIO_22, GPIO_OUT, value=1)
        self.assertEqual(reg(GPIO_BASE, GPSET0), 1 << 22)
        self.assertEqual((led.mode, mode_of(GPIO_22)), (GPIO_OUT, GPIO_OUT))
        led.off()
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 1 << 22)
        led.on()
        self.assertEqual(reg(GPIO_BASE, GPSET0), 1 << 22)
        led.write(False)
        self.assertEqual(reg(GPIO_BASE, GPCLR0), 1 << 22)
        poke(GPIO_BASE, GPLEV0, 1 << 22)
        self.assertEqual(led.read(), 1)
        poke(GPIO_BASE, GPLEV0, 0)
        led.mode = GPIO_IN
        self.assertEqual(mode_of(GPIO_22), GPIO_IN)

    def test_pin_without_a_mode_changes_nothing(self):
        Pin(GPIO_14, GPIO_ALT5)
        Pin(GPIO_14)
        self.assertEqual(mode_of(GPIO_14), GPIO_ALT5)
        Pin(GPIO_14, GPIO_IN)

    def test_pull_ends_with_the_registers_at_rest(self):
        Pin(GPIO_17, pull=PULL_UP)
        self.assertEqual((reg(GPIO_BASE, GPPUD), reg(GPIO_BASE, GPPUDCLK0)), (0, 0))
        Pin(GPIO_17, pull=PULL_KEEP)

    def test_a_number_that_is_no_gpio_is_an_error(self):
        for bad in (-1, GPIO_MAX + 1, 100, "17", None, 1.5):
            self.assertRaises(ValueError, Pin, bad)
            self.assertRaises(ValueError, Pin, bad, GPIO_OUT)

    def test_pulse_in_gives_up_after_the_timeout(self):
        start = time.monotonic()
        self.assertIsNone(Pin(GPIO_26).pulse_in(1, 20000))
        self.assertLess(time.monotonic() - start, 0.5)

    def test_pulse_ends_low(self):
        Pin(GPIO_26).pulse(100)
        self.assertEqual((reg(GPIO_BASE, GPSET0), reg(GPIO_BASE, GPCLR0)), (1 << 26, 1 << 26))

    def test_one_way_to_do_each_thing(self):
        # The object is the fast form. A function that does the same must not come back.
        for name in ("gpio_mode", "gpio_get_mode", "gpio_pull", "gpio_write", "gpio_read", "gpio_toggle",
                     "gpio_pulse", "gpio_pulse_in", "gpio_watch", "gpio_wait", "pwm_start", "pwm_duty", "pwm_stop"):
            self.assertFalse(hasattr(oraspi, name), name)
        self.assertFalse(hasattr(Pin, "value"))


class Pwm(unittest.TestCase):
    def tearDown(self):
        poke(PWM_BASE, PWM_CTL, 0)
        for pin in (PWM_0, PWM_1, PWM_0_ALT, PWM_1_ALT):
            Pin(pin, GPIO_IN)

    def test_start_sets_the_clock_the_period_and_the_pin(self):
        PWM(PWM_0, 1000, 0.25)
        self.assertEqual(reg(CM_BASE, CM_PWMDIV), CM_PASSWD | 2 << CM_DIV_INT_SHIFT)
        self.assertEqual(reg(CM_BASE, CM_PWMCTL), CM_PASSWD | CM_CTL_ENAB | CM_SRC_PLLD)
        self.assertEqual(reg(PWM_BASE, PWM_RNG1), PWM_CLOCK_HZ // 1000)
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), PWM_CLOCK_HZ // 1000 // 4)
        self.assertEqual(reg(PWM_BASE, PWM_CTL), PWM_CTL_MSEN | PWM_CTL_PWEN)
        self.assertEqual(mode_of(PWM_0), GPIO_ALT5)

    def test_the_two_channels_do_not_touch_each_other(self):
        a = PWM(PWM_0_ALT, 100, 0.5)
        b = PWM(PWM_1, 50, 1.0)
        self.assertEqual(mode_of(PWM_0_ALT), GPIO_ALT0)
        self.assertEqual(reg(PWM_BASE, PWM_RNG2), PWM_CLOCK_HZ // 50)
        self.assertEqual(reg(PWM_BASE, PWM_DAT2), PWM_CLOCK_HZ // 50)
        self.assertEqual(reg(PWM_BASE, PWM_CTL), (PWM_CTL_MSEN | PWM_CTL_PWEN) * 0x101)
        b.close()
        self.assertEqual(reg(PWM_BASE, PWM_CTL), PWM_CTL_MSEN | PWM_CTL_PWEN)
        self.assertEqual(mode_of(PWM_1), GPIO_IN)
        a.duty = 0.1
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), PWM_CLOCK_HZ // 100 // 10)

    def test_duty_stays_in_the_period(self):
        pwm = PWM(PWM_0, 1000, 7.0)
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), reg(PWM_BASE, PWM_RNG1))
        pwm.duty = -1
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), 0)

    def test_a_new_frequency_keeps_the_duty(self):
        pwm = PWM(PWM_0, 1000, 0.5)
        pwm.hz = 4000
        self.assertEqual((pwm.hz, pwm.duty), (4000, 0.5))
        self.assertEqual(reg(PWM_BASE, PWM_RNG1), PWM_CLOCK_HZ // 4000)
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), PWM_CLOCK_HZ // 4000 // 2)
        self.assertRaises(ValueError, setattr, pwm, "hz", 0)

    def test_objects(self):
        with PWM(PWM_1, hz=2000, duty=0.5) as pwm:
            self.assertEqual(reg(PWM_BASE, PWM_RNG2), PWM_CLOCK_HZ // 2000)
            pwm.duty = 0.25
            self.assertEqual((pwm.duty, reg(PWM_BASE, PWM_DAT2)), (0.25, PWM_CLOCK_HZ // 2000 // 4))
        self.assertEqual(mode_of(PWM_1), GPIO_IN)
        servo = Servo(PWM_0)
        servo.angle = 90
        # 1500 us of the 20000 us of a period.
        self.assertEqual(reg(PWM_BASE, PWM_RNG1), PWM_CLOCK_HZ // SERVO_HZ)
        self.assertEqual(reg(PWM_BASE, PWM_DAT1), PWM_CLOCK_HZ // SERVO_HZ * 1500 // 20000)
        servo.angle = 400
        self.assertEqual(servo.angle, 180)

    def test_other_pins_and_frequencies_are_errors(self):
        self.assertRaises(ValueError, PWM, GPIO_17, 1000, 0.5)
        self.assertRaises(ValueError, PWM, PWM_0, 0, 0.5)
        self.assertRaises(ValueError, PWM, PWM_0, 2 * PWM_MAX_HZ, 0.5)
        # Refused before anything was written.
        self.assertEqual(mode_of(GPIO_17), GPIO_IN)


class Log(unittest.TestCase):
    LINE = r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3} %-5s test_oraspi: %s\n"

    def tearDown(self):
        log_level(LOG_LEVEL_INFO)

    def test_a_line_has_the_time_the_level_and_the_program(self):
        with Stderr() as err:
            log_info("distance %.1f cm", 12.34)
            log_error("no sensor at 0x%02x", 0x76)
        self.assertRegex(err.text, "^" + self.LINE % ("INFO", r"distance 12\.3 cm") +
                         self.LINE % ("ERROR", "no sensor at 0x76") + "$")

    def test_lines_under_the_level_are_not_written(self):
        with Stderr() as err:
            log_debug("hidden")
            log_level(LOG_LEVEL_DEBUG)
            log_debug("shown")
            log_level(LOG_LEVEL_ERROR)
            log_warn("hidden")
            log_level(LOG_LEVEL_OFF)
            log_error("hidden")
        self.assertRegex(err.text, "^" + self.LINE % ("DEBUG", "shown") + "$")

    def test_a_message_that_cannot_be_made_is_still_written(self):
        # A log call must never stop the program.
        with Stderr() as err:
            log_warn("100% done")
            log_warn("%d sensors", "two")
        self.assertIn("WARN  test_oraspi: 100% done\n", err.text)
        self.assertIn("%d sensors ('two',)\n", err.text)

    def test_the_level_comes_from_the_environment(self):
        body = "log_debug('d'); log_info('i'); log_warn('w'); log_error('e')"
        for level, lines in (("debug", 4), ("warn", 2), ("off", 0), ("", 3), ("nonsense", 3)):
            with Program(body, ORASPI_LOG=level) as p:
                self.assertEqual((p.status, p.err.count("\n")), (0, lines), level)


class App(unittest.TestCase):
    """app_run: the program ends with its hardware released, whatever ends it."""

    BODY = """
def main():
    Pin(GPIO_17, GPIO_OUT, value=1)
    Pin(GPIO_22).on()
    PWM(PWM_0, 1000, 0.5)
    %s
app_run(main)
"""

    def check_released(self, p):
        self.assertEqual((mode_of(GPIO_17, p.fd), mode_of(PWM_0, p.fd)), (GPIO_IN, GPIO_IN))
        self.assertEqual(p.reg(PWM_BASE, PWM_CTL), 0)
        # A pin that the program did not make an output is not its own to release.
        self.assertEqual(mode_of(GPIO_22, p.fd), GPIO_OUT)

    @staticmethod
    def output_22(fd):
        os.pwrite(fd, struct.pack("<I", GPIO_OUT << 2 * 3), GPIO_BASE + GPFSEL2)

    def test_outputs_are_released_at_the_end(self):
        with Program(self.BODY % "pass", before=self.output_22) as p:
            self.assertEqual((p.status, p.err), (0, ""))
            self.check_released(p)

    def test_without_it_the_pins_stay_as_the_program_left_them(self):
        with Program("Pin(GPIO_17, GPIO_OUT, value=1)") as p:
            self.assertEqual((p.status, mode_of(GPIO_17, p.fd)), (0, GPIO_OUT))

    def test_an_error_is_logged_and_the_status_is_1(self):
        with Program(self.BODY % "raise RuntimeError('sensor lost')", before=self.output_22) as p:
            self.assertEqual(p.status, 1)
            self.assertRegex(p.err, r"ERROR -c: stopped by RuntimeError: sensor lost\n")
            self.assertIn("Traceback", p.err)
            self.assertIn("in main", p.err)
            self.check_released(p)

    def test_the_status_of_main_is_kept(self):
        for end, status in (("return 3", 3), ("import sys; sys.exit(4)", 4), ("return None", 0)):
            with Program(self.BODY % end, before=self.output_22) as p:
                self.assertEqual((p.status, p.err), (status, ""), end)
                self.check_released(p)

    def test_a_stop_signal_ends_the_program_cleanly(self):
        loop = """print("ready", flush=True)
    try:
        while True:
            delay_ms(20)
    finally:
        print("closed")"""
        for stop in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            with Program(self.BODY % loop, stop=stop, before=self.output_22) as p:
                self.assertEqual((p.status, p.out, p.err), (0, "ready\nclosed\n", ""), stop)
                self.check_released(p)

    def test_the_watchdog_is_stopped_at_the_end(self):
        # A file in the place of the watchdog, and a call of the kernel that takes it for one.
        body = """
import oraspi
class Kernel:
    ioctl = staticmethod(lambda *a: 0)
oraspi._MEM, oraspi._fcntl, oraspi.WATCHDOG = None, Kernel, %r
def main():
    watchdog_start(10)
    watchdog_feed()
    %s
app_run(main)
"""
        for end, status in (("pass", 0), ("raise OSError('bus')", 1)):
            file = tempfile.mkstemp(prefix="oraspi-dev-")[1]
            try:
                with Program(body % (file, end)) as p:
                    self.assertEqual(p.status, status, p.err)
                with open(file, "rb") as f:
                    # A feed, then the "V" that stops a watchdog.
                    self.assertEqual(f.read(), b"\0V")
            finally:
                os.unlink(file)


class Tasks(unittest.TestCase):
    """Task: a function that runs in a thread of its own, every period or once."""

    def test_a_step_runs_every_period_on_a_fixed_grid(self):
        ran = []

        def step():
            ran.append(1)
            time.sleep(0.003)

        with Task(step, period_us=5000) as task:
            time.sleep(0.2)
        # 40 in 0.2 s. It would be 25 if each step waited a period after the end of the one before.
        self.assertTrue(32 <= len(ran) <= 42, len(ran))
        stats = task.stats()
        self.assertEqual(sorted(stats), ["late_us_max", "missed", "run_us_max", "runs"])
        self.assertEqual(stats["runs"], len(ran))
        self.assertTrue(3000 <= stats["run_us_max"] < 100000, stats)
        self.assertLess(stats["late_us_max"], 100000)

    def test_a_step_that_takes_too_long_is_counted(self):
        with Task(time.sleep, period_us=5000, args=(0.012,)) as task:
            time.sleep(0.1)
        stats = task.stats()
        # A step of 12 ms loses the two periods that come while it runs.
        self.assertGreater(stats["runs"], 3)
        self.assertGreaterEqual(stats["missed"], stats["runs"])
        self.assertGreaterEqual(stats["run_us_max"], 12000)

    def test_without_a_period_the_step_runs_once(self):
        got = []
        task = Task(lambda a, b: got.append((a, b)), args=(1, 2))
        task.close()
        self.assertEqual(got, [(1, 2)])
        self.assertEqual(task.stats()["runs"], 1)

    def test_close_stops_it(self):
        ran = []
        task = Task(lambda: ran.append(1), period_us=2000)
        time.sleep(0.05)
        task.close()
        n = len(ran)
        time.sleep(0.03)
        self.assertEqual(len(ran), n)
        self.assertGreater(n, 5)
        task.close()

    def test_a_task_with_a_long_period_stops_at_once(self):
        task = Task(lambda: None, period_us=60000000)
        time.sleep(0.02)
        start = time.monotonic()
        task.close()
        self.assertLess(time.monotonic() - start, 0.5)

    def test_wrong_values(self):
        for bad in ({"period_us": -1}, {"priority": -1}, {"priority": TASK_PRIORITY_MAX + 1}):
            self.assertRaises(ValueError, Task, lambda: None, **bad)
        self.assertRaises(TypeError, Task, "not a function")

    def test_no_more_than_the_limit_at_once(self):
        tasks = [Task(lambda: None, period_us=100000) for _ in range(TASK_MAX)]
        try:
            self.assertRaises(OSError, Task, lambda: None, period_us=100000)
        finally:
            for task in tasks:
                task.close()
        # A closed one makes room.
        Task(lambda: None).close()

    @unittest.skipIf(os.geteuid() == 0 or resource.getrlimit(resource.RLIMIT_RTPRIO)[0],
                     "this user may have a real-time priority")
    def test_a_priority_that_the_system_refuses_is_an_error(self):
        ran = []
        self.assertRaises(PermissionError, Task, lambda: ran.append(1), period_us=1000, priority=50)
        time.sleep(0.02)
        self.assertEqual(ran, [])

    def test_a_real_time_task_runs_while_the_main_thread_calculates(self):
        # The kernel gives a real-time priority to root only: here the request counts as given.
        given, interval = oraspi._realtime, sys.getswitchinterval()
        oraspi._realtime = lambda priority: None
        try:
            with Task(lambda: None, period_us=1000, priority=50) as task:
                end = time.monotonic() + 0.3
                while time.monotonic() < end:
                    pass
            # About 300. With the usual hand-over of the interpreter, every 5 ms, it would be 60.
            self.assertGreater(task.stats()["runs"], 150)
        finally:
            oraspi._realtime = given
            sys.setswitchinterval(interval)

    def test_the_end_of_the_program_stops_the_tasks(self):
        ran = []
        Task(lambda: ran.append(1), period_us=2000)
        time.sleep(0.02)
        oraspi._release()
        n = len(ran)
        time.sleep(0.03)
        self.assertEqual(len(ran), n)
        self.assertGreater(n, 0)

    BODY = """
def step():
    %s
def main():
    Pin(GPIO_17, GPIO_OUT, value=1)
    Task(step, period_us=1000, name="sampler")
    print("ready", flush=True)
    while True:
        delay_ms(60000)
app_run(main)
"""

    def test_an_error_in_a_step_ends_the_program(self):
        start = time.monotonic()
        with Program(self.BODY % "raise RuntimeError('sensor lost')") as p:
            self.assertEqual(p.status, 1)
            self.assertRegex(p.err, r"ERROR -c: task sampler stopped by RuntimeError: sensor lost\n")
            self.assertIn("in step", p.err)
            self.assertEqual(mode_of(GPIO_17, p.fd), GPIO_IN)
        # The main loop did not sleep on.
        self.assertLess(time.monotonic() - start, 10)

    def test_a_stop_signal_ends_a_program_with_tasks(self):
        with Program(self.BODY % "Pin(GPIO_17).mode = GPIO_OUT", stop=signal.SIGTERM) as p:
            self.assertEqual((p.status, p.err), (0, ""))
            self.assertEqual(mode_of(GPIO_17, p.fd), GPIO_IN)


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

    # What a function of C is in Python, where an object does its work.
    AS_OBJECT = {
        "gpio_mode": "Pin.mode", "gpio_get_mode": "Pin.mode", "gpio_pull": "Pin.pull", "gpio_write": "Pin.write",
        "gpio_read": "Pin.read", "gpio_toggle": "Pin.toggle", "gpio_pulse": "Pin.pulse",
        "gpio_pulse_in": "Pin.pulse_in", "gpio_watch": "Pin.wait", "gpio_wait": "Pin.wait",
        "pwm_start": "PWM", "pwm_duty": "PWM.duty", "pwm_stop": "PWM.close", "servo_write": "Servo.angle",
        "i2c_open": "I2C", "i2c_close": "I2C.close", "i2c_transfer": "I2C.transfer", "i2c_write": "I2C.write",
        "i2c_read": "I2C.read", "i2c_read_reg": "I2C.read_reg", "i2c_write_reg": "I2C.write_reg",
        "i2c_probe": "I2C.probe", "i2c_scan": "I2C.scan",
        "spi_open": "SPI", "spi_close": "SPI.close", "spi_transfer": "SPI.transfer", "spi_write": "SPI.write",
        "spi_read": "SPI.read",
        "uart_open": "UART", "uart_close": "UART.close", "uart_write": "UART.write", "uart_read": "UART.read",
        "task_start": "Task", "task_stats": "Task.stats", "task_stop": "Task.close",
    }
    # In C only: the start of the library, the question that a Python program
    # gets as an exception, and the holder of a pin for the pins tool.
    C_ONLY_FUNCTIONS = {"oraspi_init", "app_running", "gpio_consumer"}

    def test_functions(self):
        with open(os.path.join(SDK, "oraspi.h")) as f:
            head = f.read().split("/* ==== Implementation ==== */")[0]
        c = set(re.findall(r"^(?:static inline )?\w[\w ]*?[ *](\w+)\(.*\)(?: ORASPI_\w+\(.*\))?(?:;|$)", head, re.M))
        self.assertGreater(len(c), 50)
        for name in sorted(c - self.C_ONLY_FUNCTIONS):
            target = oraspi
            for part in self.AS_OBJECT.get(name, name).split("."):
                target = getattr(target, part, None)
            self.assertIsNotNone(target, name + " of oraspi.h has no form in oraspi.py")
        self.assertEqual(sorted(self.C_ONLY_FUNCTIONS - c), [])
        # The other way: a function of Python has the same name in C.
        py = {k for k, v in vars(oraspi).items() if callable(v) and not isinstance(v, type) and not k.startswith("_")}
        self.assertEqual(sorted(py - c), [], "in oraspi.py, not in oraspi.h")
        # No function does what an object does.
        self.assertEqual(sorted(py & set(self.AS_OBJECT)), [])


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        os.unlink(MEM)
