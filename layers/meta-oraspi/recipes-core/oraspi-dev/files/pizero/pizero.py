"""pizero: the peripherals of the Raspberry Pi Zero W.

    import pizero as pz

    led = pz.Pin(17, pz.OUT)
    led.on()

    button = pz.Pin(27, pz.IN, pull=pz.PULL_UP)
    button.wait(pz.FALLING)              # sleeps until the button is pressed

    pz.I2C().scan()                      # [0x48, ...]
    pz.SPI(0, 0, hz=1000000).transfer(b"\\x9f\\x00\\x00")
    pz.PWM(18, hz=1000, duty=0.25)
    pz.Servo(18).angle = 90
    pz.UART("/dev/ttyS0", 115200).write(b"hello")
    pz.temperature()

Pin numbers are GPIO numbers (BCM). GPIO and PWM use the registers of the
chip; the functions with the gpio_ prefix are the same calls without an
object. Run as root.
"""
import os
from functools import partial

import _pizero as _p
from _pizero import (ALT0, ALT1, ALT2, ALT3, ALT4, ALT5, BOTH, FALLING, IN, OUT, PULL_DOWN, PULL_OFF,
                     PULL_UP, RISING, delay_us, gpio_clear, gpio_get_mode, gpio_levels, gpio_mode,
                     gpio_pull, gpio_pulse, gpio_pulse_in, gpio_read, gpio_set, gpio_write, led, micros,
                     temperature, throttled, w1_temperature)


class _Closing:
    __slots__ = ()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Pin(_Closing):
    """One GPIO pin. on(), off(), read() and write(value) go straight to C."""

    __slots__ = ("pin", "pull", "on", "off", "read", "write", "_fd", "_watch")

    def __init__(self, pin, mode=IN, pull=None, value=None):
        self.pin = pin
        self.pull = pull
        self.on = partial(gpio_write, pin, 1)
        self.off = partial(gpio_write, pin, 0)
        self.read = partial(gpio_read, pin)
        self.write = partial(gpio_write, pin)
        self._fd = -1
        self._watch = None
        if pull is not None:
            gpio_pull(pin, pull)
        # The level first, so an output does not start with the wrong one.
        if value is not None:
            gpio_write(pin, value)
        gpio_mode(pin, mode)

    @property
    def value(self):
        return gpio_read(self.pin)

    @value.setter
    def value(self, value):
        gpio_write(self.pin, value)

    def toggle(self):
        gpio_write(self.pin, not gpio_read(self.pin))

    def wait(self, edge=BOTH, timeout=None, debounce=0.0):
        """Sleep until the level changes. timeout and debounce are in seconds.

        Returns (RISING or FALLING, time in ns), or None after the timeout.
        Changes between two calls are kept and returned by the next calls.
        """
        watch = (edge, debounce)
        if self._watch != watch:
            self.close()
            pull = -1 if self.pull is None else self.pull
            self._fd = _p.gpio_watch(self.pin, edge, pull, int(debounce * 1e6))
            self._watch = watch
        return _p.gpio_event(self._fd, -1 if timeout is None else int(timeout * 1000))

    def close(self):
        if self._fd >= 0:
            os.close(self._fd)
            self._fd = -1
            self._watch = None


class PWM(_Closing):
    """Hardware PWM on GPIO12, 13, 18 or 19. duty is 0.0 to 1.0."""

    __slots__ = ("pin", "hz", "_duty")

    def __init__(self, pin, hz=1000.0, duty=0.0):
        self.pin = pin
        self.hz = hz
        self._duty = duty
        _p.pwm_start(pin, hz, duty)

    @property
    def duty(self):
        return self._duty

    @duty.setter
    def duty(self, duty):
        self._duty = duty
        _p.pwm_duty(self.pin, duty)

    def close(self):
        _p.pwm_stop(self.pin)


class Servo(PWM):
    """A hobby servo on a PWM pin: 50 Hz, pulses of min_us to max_us for 0 to 180 degrees."""

    __slots__ = ("min_us", "max_us", "_angle")

    def __init__(self, pin, min_us=500, max_us=2500):
        self.min_us = min_us
        self.max_us = max_us
        self._angle = None
        super().__init__(pin, 50.0, 0.0)

    @property
    def angle(self):
        return self._angle

    @angle.setter
    def angle(self, angle):
        self._angle = angle
        self.duty = (self.min_us + (self.max_us - self.min_us) * angle / 180.0) / 20000.0


class I2C(_Closing):
    """An I2C bus (feature i2c). Bus 1 is on GPIO2 (SDA) and GPIO3 (SCL)."""

    __slots__ = ("fd",)

    def __init__(self, bus=1):
        self.fd = _p.i2c_open(bus)

    def scan(self):
        """The addresses that answer."""
        return [addr for addr in range(0x08, 0x78) if _p.i2c_probe(self.fd, addr)]

    def write(self, addr, data):
        _p.i2c_transfer(self.fd, addr, data, 0)

    def read(self, addr, n):
        return _p.i2c_transfer(self.fd, addr, None, n)

    def write_read(self, addr, data, n):
        """Write, then read n bytes, with no stop in between."""
        return _p.i2c_transfer(self.fd, addr, data, n)

    def read_reg(self, addr, reg, n=1):
        return _p.i2c_transfer(self.fd, addr, bytes((reg,)), n)

    def write_reg(self, addr, reg, data):
        if isinstance(data, int):
            data = (data,)
        _p.i2c_transfer(self.fd, addr, bytes((reg,)) + bytes(data), 0)

    def close(self):
        os.close(self.fd)


class SPI(_Closing):
    """An SPI device (feature spi). Bus 0: MOSI GPIO10, MISO GPIO9, SCLK GPIO11, CS0 GPIO8, CS1 GPIO7."""

    __slots__ = ("fd",)

    def __init__(self, bus=0, cs=0, hz=1000000, mode=0):
        self.fd = _p.spi_open(bus, cs, hz, mode)

    def transfer(self, data):
        """Send data and return what came in at the same time."""
        return _p.spi_transfer(self.fd, data, 1)

    def write(self, data):
        _p.spi_transfer(self.fd, data, 0)

    def read(self, n):
        return _p.spi_transfer(self.fd, None, n)

    def close(self):
        os.close(self.fd)


class UART(_Closing):
    """A serial port, raw, 8N1, at any speed. The pins GPIO14 (TX) and
    GPIO15 (RX) are /dev/ttyS0; they are free when the feature console is off."""

    __slots__ = ("fd",)

    def __init__(self, dev="/dev/ttyS0", baud=115200):
        self.fd = _p.uart_open(dev, baud)

    def write(self, data):
        return os.write(self.fd, data)

    def read(self, n=4096, timeout=None):
        """Up to n bytes. Waits for the first byte, for timeout seconds at most. b"" after the timeout."""
        if timeout is not None:
            import select
            if not select.select((self.fd,), (), (), timeout)[0]:
                return b""
        return os.read(self.fd, n)

    def close(self):
        os.close(self.fd)


class Display(_Closing):
    """The screen on HDMI as a block of memory (/dev/fb0).

    buffer holds height * stride bytes; a pixel is bpp bits (16: RGB565).
    """

    __slots__ = ("width", "height", "bpp", "stride", "buffer")

    def __init__(self, fb="fb0"):
        import mmap
        sys = "/sys/class/graphics/" + fb + "/"
        with open(sys + "virtual_size") as f:
            self.width, self.height = (int(v) for v in f.read().split(","))
        with open(sys + "bits_per_pixel") as f:
            self.bpp = int(f.read())
        with open(sys + "stride") as f:
            self.stride = int(f.read())
        fd = os.open("/dev/" + fb, os.O_RDWR)
        try:
            self.buffer = mmap.mmap(fd, self.stride * self.height)
        finally:
            os.close(fd)

    def color(self, r, g, b):
        """The bytes of one pixel, from red, green and blue of 0 to 255."""
        if self.bpp == 16:
            return ((r >> 3) << 11 | (g >> 2) << 5 | b >> 3).to_bytes(2, "little")
        return bytes((b, g, r, 255))[:self.bpp // 8]

    def fill(self, r, g, b):
        row = self.color(r, g, b) * self.width
        row += bytes(self.stride - len(row))
        self.buffer[:] = row * self.height

    def pixel(self, x, y, r, g, b):
        px = self.color(r, g, b)
        at = y * self.stride + x * len(px)
        self.buffer[at:at + len(px)] = px

    def close(self):
        self.buffer.close()
