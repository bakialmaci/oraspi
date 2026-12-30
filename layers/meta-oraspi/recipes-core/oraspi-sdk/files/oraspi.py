"""oraspi: the hardware of the Raspberry Pi Zero W in one file, for Python.

It holds a name for every pin and bus of the board, the registers of the
BCM2835 chip as its datasheet names them, and short classes for GPIO, PWM,
I2C, SPI, the serial port, 1-Wire, the watchdog and the board.

    from oraspi import *

    led = Pin(GPIO_17, GPIO_OUT)
    led.on()

    button = Pin(PIN_13, GPIO_IN, pull=PULL_UP)
    button.wait(EDGE_FALLING, debounce=0.01)    # sleeps until the button is pressed

    I2C(I2C_1).scan()                           # [0x48, ...]
    I2C(I2C_1).read_reg(0x48, 0x00, 2)
    SPI(SPI_0_CS0, hz=1000000).transfer(b"\\x9f\\x00\\x00")
    PWM(PWM_0, hz=1000, duty=0.25)
    Servo(PWM_0).angle = 90
    UART(UART_1, 115200).write(b"hello")
    board_temperature()

A program that runs for long has a log, and gives its hardware back when it
ends, also after Ctrl-C or an error:

    def main():
        led = Pin(GPIO_17, GPIO_OUT)
        log_info("blinking on GPIO %d", led.pin)
        while True:
            led.toggle()
            delay_ms(500)

    app_run(main)

Task(step, period_us=10000) calls a function every 10 ms while the rest of
the program goes on, with a real-time priority when it is given one.

This file is all a program needs: it has no part in C and nothing to build.
GPIO, PWM and the microsecond clock use the registers of the chip. I2C, SPI,
the serial port, edge events and the watchdog use the Linux drivers. Run as
root.

Pin numbers are GPIO numbers (BCM). PIN_11 and the like give the GPIO number
at a position of the 40 pin header. Errors are OSError and ValueError.

With ORASPI_MEM=FILE in the environment, FILE takes the place of the chip:
the registers are plain memory, so a program can be tested on a PC.

oraspi.h has the same names for C: what an object does here, a function with
the name of the datasheet does there. "python3 -m oraspi bench" times the calls.
"""
import fcntl as _fcntl
import mmap as _mmap
import os as _os
import select as _select
import struct as _struct
import time as _time

# The C parts alone. "functools" and "operator" load much more code, and that
# makes the start of a program on the board slower.
try:
    from _functools import partial as _partial
    from _operator import getitem as _getitem, setitem as _setitem
except ImportError:
    from functools import partial as _partial
    from operator import getitem as _getitem, setitem as _setitem

ORASPI_VERSION = "1.0"

# ==== The board ====

BOARD_NAME = "Raspberry Pi Zero W"
BOARD_SOC = "BCM2835"
BOARD_HEADER_PINS = 40

# ---- GPIO numbers. GPIO_0 to GPIO_27 are on the header. ----

GPIO_0, GPIO_1, GPIO_2, GPIO_3, GPIO_4, GPIO_5, GPIO_6 = 0, 1, 2, 3, 4, 5, 6
GPIO_7, GPIO_8, GPIO_9, GPIO_10, GPIO_11, GPIO_12, GPIO_13 = 7, 8, 9, 10, 11, 12, 13
GPIO_14, GPIO_15, GPIO_16, GPIO_17, GPIO_18, GPIO_19, GPIO_20 = 14, 15, 16, 17, 18, 19, 20
GPIO_21, GPIO_22, GPIO_23, GPIO_24, GPIO_25, GPIO_26, GPIO_27 = 21, 22, 23, 24, 25, 26, 27

# The last GPIO of the chip, and the last one on the header.
GPIO_MAX = 53
GPIO_HEADER_MAX = 27

# GPIO on the board itself, not on the header. Leave them to the kernel.
GPIO_WL_ON = 41     # power of the Wi-Fi chip
GPIO_WIFI_CLK = 43  # 32 kHz clock of the Wi-Fi chip
GPIO_BT_ON = 45     # power of the Bluetooth chip
GPIO_HDMI_HPD = 46  # HDMI cable detect, low when a cable is in
GPIO_LED_ACT = 47   # the green LED, on when the pin is low

# ---- The 40 pin header: the GPIO number at each position ----

# Pins 1 and 17 are 3.3 V, 2 and 4 are 5 V, and 6, 9, 14, 20, 25, 30, 34 and 39 are ground.
PIN_3 = GPIO_2
PIN_5 = GPIO_3
PIN_7 = GPIO_4
PIN_8 = GPIO_14
PIN_10 = GPIO_15
PIN_11 = GPIO_17
PIN_12 = GPIO_18
PIN_13 = GPIO_27
PIN_15 = GPIO_22
PIN_16 = GPIO_23
PIN_18 = GPIO_24
PIN_19 = GPIO_10
PIN_21 = GPIO_9
PIN_22 = GPIO_25
PIN_23 = GPIO_11
PIN_24 = GPIO_8
PIN_26 = GPIO_7
PIN_27 = GPIO_0
PIN_28 = GPIO_1
PIN_29 = GPIO_5
PIN_31 = GPIO_6
PIN_32 = GPIO_12
PIN_33 = GPIO_13
PIN_35 = GPIO_19
PIN_36 = GPIO_16
PIN_37 = GPIO_26
PIN_38 = GPIO_20
PIN_40 = GPIO_21

# What pin_to_gpio returns for a pin that is not a GPIO.
PIN_GND = -2
PIN_3V3 = -3
PIN_5V = -4

# ---- I2C bus 1 (BSC1 in the datasheet). Set the pins to I2C in "oraspi menu". ----

I2C_1 = "/dev/i2c-1"
I2C_1_SDA = GPIO_2
I2C_1_SCL = GPIO_3

# ---- SPI bus 0 (SPI0), with two chip selects. Set the pins to SPI in "oraspi menu". ----

SPI_0_CS0 = "/dev/spidev0.0"
SPI_0_CS1 = "/dev/spidev0.1"
SPI_0_MOSI = GPIO_10
SPI_0_MISO = GPIO_9
SPI_0_SCLK = GPIO_11
SPI_0_CE0 = GPIO_8
SPI_0_CE1 = GPIO_7
# One transfer can be this long (the kernel default is 4096).
SPI_MAX_TRANSFER = 65536

# ---- The serial port of the header (UART1, the mini UART) ----
# Set the pins to UART in "oraspi menu" to use it yourself: as "console" it
# holds the login. UART0 (PL011) is wired to the Bluetooth chip.

UART_1 = "/dev/ttyS0"
UART_1_TX = GPIO_14
UART_1_RX = GPIO_15

# ---- Hardware PWM: two channels, each on one of two header pins ----

PWM_0 = GPIO_18      # channel 0 on header pin 12
PWM_0_ALT = GPIO_12  # channel 0 on header pin 32
PWM_1 = GPIO_19      # channel 1 on header pin 35
PWM_1_ALT = GPIO_13  # channel 1 on header pin 33
# The PWM clock: 500 MHz (PLLD) divided by 2. A period has PWM_CLOCK_HZ / hz steps.
PWM_CLOCK_HZ = 250000000
PWM_MIN_HZ = 0.1
PWM_MAX_HZ = 125000000.0

# A hobby servo: 50 Hz, and a pulse of 500 to 2500 us for 0 to 180 degrees.
SERVO_HZ = 50
SERVO_MIN_US = 500
SERVO_MAX_US = 2500

# ---- Other devices of the board ----

GPIO_CHIP = "/dev/gpiochip0"
W1_DEVICES = "/sys/bus/w1/devices"
LED_ACT = "/sys/class/leds/ACT"
WATCHDOG = "/dev/watchdog"
# The longest time the watchdog of the chip can wait, in seconds.
WATCHDOG_MAX_S = 15
BOARD_TEMPERATURE = "/sys/class/thermal/thermal_zone0/temp"
BOARD_SERIAL = "/proc/device-tree/serial-number"

# ==== BCM2835, from the datasheet "BCM2835 ARM Peripherals" ====

# Where the peripherals are in physical memory. The datasheet gives bus
# addresses from 0x7E000000, which is the same place.
BCM2835_PERI_BASE = 0x20000000
BCM2835_PERI_BUS = 0x7E000000

# Offset of each block from the base.
ST_BASE = 0x003000     # system timer
DMA_BASE = 0x007000
IRQ_BASE = 0x00B000    # interrupt controller
PM_BASE = 0x100000     # power management and the watchdog
CM_BASE = 0x101000     # clock manager
GPIO_BASE = 0x200000
UART0_BASE = 0x201000  # PL011 UART
PCM_BASE = 0x203000    # PCM and I2S audio
SPI0_BASE = 0x204000
BSC0_BASE = 0x205000   # I2C bus 0
PWM_BASE = 0x20C000
BSCSL_BASE = 0x214000  # I2C and SPI slave
AUX_BASE = 0x215000    # mini UART (UART1), SPI1 and SPI2
EMMC_BASE = 0x300000   # SD card interface
BSC1_BASE = 0x804000   # I2C bus 1
USB_BASE = 0x980000

# ---- GPIO registers (chapter 6): byte offsets from GPIO_BASE ----

GPFSEL0 = 0x00    # function select: 3 bits for a pin, 10 pins in a register
GPFSEL1 = 0x04
GPFSEL2 = 0x08
GPFSEL3 = 0x0C
GPFSEL4 = 0x10
GPFSEL5 = 0x14
GPSET0 = 0x1C     # write 1 to make a pin high
GPSET1 = 0x20
GPCLR0 = 0x28     # write 1 to make a pin low
GPCLR1 = 0x2C
GPLEV0 = 0x34     # the level of each pin
GPLEV1 = 0x38
GPEDS0 = 0x40     # event detect status
GPEDS1 = 0x44
GPREN0 = 0x4C     # rising edge detect enable
GPREN1 = 0x50
GPFEN0 = 0x58     # falling edge detect enable
GPFEN1 = 0x5C
GPHEN0 = 0x64     # high detect enable
GPHEN1 = 0x68
GPLEN0 = 0x70     # low detect enable
GPLEN1 = 0x74
GPAREN0 = 0x7C    # async rising edge detect enable
GPAREN1 = 0x80
GPAFEN0 = 0x88    # async falling edge detect enable
GPAFEN1 = 0x8C
GPPUD = 0x94      # pull up or down, for the pins clocked next
GPPUDCLK0 = 0x98  # clock the pull setting into a pin
GPPUDCLK1 = 0x9C

# Function select codes of GPFSELn. They are also the modes of gpio_mode.
GPIO_IN = 0
GPIO_OUT = 1
GPIO_ALT0 = 4
GPIO_ALT1 = 5
GPIO_ALT2 = 6
GPIO_ALT3 = 7
GPIO_ALT4 = 3
GPIO_ALT5 = 2

# Codes of GPPUD. They are also the pulls of gpio_pull. PULL_KEEP changes nothing.
PULL_KEEP = -1
PULL_OFF = 0
PULL_DOWN = 1
PULL_UP = 2

# ---- System timer (chapter 12): a counter of microseconds ----

ST_CS = 0x00
ST_CLO = 0x04  # the low 32 bits of the counter
ST_CHI = 0x08  # the high 32 bits
ST_C0 = 0x0C
ST_C1 = 0x10
ST_C2 = 0x14
ST_C3 = 0x18

# ---- PWM (chapter 9) ----

PWM_CTL = 0x00
PWM_STA = 0x04
PWM_DMAC = 0x08
PWM_RNG1 = 0x10  # steps in a period of channel 0
PWM_DAT1 = 0x14  # steps that are high
PWM_FIF1 = 0x18
PWM_RNG2 = 0x20  # the same for channel 1
PWM_DAT2 = 0x24

# Bits of PWM_CTL for channel 0. Channel 1 has the same bits 8 higher.
PWM_CTL_PWEN = 0x01  # channel on
PWM_CTL_MODE = 0x02  # serialiser mode
PWM_CTL_RPTL = 0x04
PWM_CTL_SBIT = 0x08
PWM_CTL_POLA = 0x10  # output upside down
PWM_CTL_USEF = 0x20  # use the FIFO
PWM_CTL_CLRF = 0x40
PWM_CTL_MSEN = 0x80  # mark-space: one pulse in a period

# ---- Clock manager (chapter 6.3, and the PWM clock at 0xA0) ----

CM_GP0CTL = 0x70
CM_GP0DIV = 0x74
CM_GP1CTL = 0x78
CM_GP1DIV = 0x7C
CM_GP2CTL = 0x80
CM_GP2DIV = 0x84
CM_PCMCTL = 0x98
CM_PCMDIV = 0x9C
CM_PWMCTL = 0xA0
CM_PWMDIV = 0xA4

# Every write to a clock manager register needs this in the top byte.
CM_PASSWD = 0x5A000000
CM_CTL_ENAB = 0x10
CM_CTL_KILL = 0x20
CM_CTL_BUSY = 0x80
# Clock sources, in the low 4 bits of a CTL register.
CM_SRC_OSC = 1   # the 19.2 MHz crystal
CM_SRC_PLLA = 4
CM_SRC_PLLC = 5
CM_SRC_PLLD = 6  # 500 MHz
CM_SRC_HDMI = 7
# The whole part of a divider is in bits 12 to 23 of a DIV register.
CM_DIV_INT_SHIFT = 12

# Edges of Pin.wait.
EDGE_RISING = 1
EDGE_FALLING = 2
EDGE_BOTH = 3

# Power state bits of board_throttled.
BOARD_UNDERVOLTAGE = 0x1            # the supply is under 4.63 V now
BOARD_THROTTLED = 0x4               # the chip is slowed down now
BOARD_WAS_UNDERVOLTAGE = 0x10000    # the same, at some time since the start
BOARD_WAS_THROTTLED = 0x40000

# Levels of the log, for log_level. ORASPI_LOG in the environment sets the
# level by name: debug, info, warn, error or off.
LOG_LEVEL_DEBUG = 0
LOG_LEVEL_INFO = 1
LOG_LEVEL_WARN = 2
LOG_LEVEL_ERROR = 3
LOG_LEVEL_OFF = 4

# Tasks: how many at once, and the highest real-time priority.
TASK_MAX = 16
TASK_PRIORITY_MAX = 99

# ==== The registers ====

# The size of the file that takes the place of the chip (ORASPI_MEM).
_MEM_SIZE = 0x1000000


class _NoChip:
    """In the place of the registers when they cannot be reached."""

    __slots__ = ("why",)

    def __init__(self, why):
        self.why = why

    def __getitem__(self, index):
        raise OSError("oraspi: " + self.why)

    def __setitem__(self, index, value):
        raise OSError("oraspi: " + self.why)


def _peri_base():
    """Where the peripherals are, from the device tree: BCM2835_PERI_BASE on the Zero.

    Without such a device tree this is not a Raspberry Pi, and its memory
    must not be written.
    """
    with open("/proc/device-tree/soc/ranges", "rb") as f:
        return int.from_bytes(f.read(8)[4:8], "big")


# The file that takes the place of the chip, if there is one.
_MEM = _os.environ.get("ORASPI_MEM")


def _map():
    """The GPIO, PWM, clock and timer registers, as 32 bit words."""
    path = _MEM
    try:
        if path:
            base = 0
            fd = _os.open(path, _os.O_RDWR | _os.O_CREAT, 0o600)
            _os.ftruncate(fd, _MEM_SIZE)
        else:
            base = _peri_base()
            if not base:
                raise OSError("this is not a Raspberry Pi Zero")
            fd = _os.open("/dev/mem", _os.O_RDWR | _os.O_SYNC)
        try:
            blocks = [memoryview(_mmap.mmap(fd, 4096, offset=base + block)).cast("I")
                      for block in (GPIO_BASE, PWM_BASE, CM_BASE, ST_BASE)]
        finally:
            _os.close(fd)
    except OSError as e:
        none = _NoChip("no way to the registers of the chip (%s). Run as root on the board." % e)
        return none, none, none, None
    # The counter in a file does not count: the clock of the kernel is used.
    if path:
        blocks[3] = None
    return blocks


_gpio, _pwm, _clock, _timer = _map()

# The low 32 bits of the microsecond counter: enough to time up to 71 minutes.
if _timer is None:
    def _now():
        return _time.monotonic_ns() // 1000 & 0xffffffff
else:
    _now = _partial(_getitem, _timer, ST_CLO // 4)


def _pack(fmt, *values):
    """struct.pack for the kernel. A value that does not fit is a ValueError."""
    try:
        return _struct.pack(fmt, *values)
    except _struct.error as e:
        raise ValueError(str(e)) from None


def _array(code, values):
    """An array: the kernel gets its address. Loaded at the first use, for a fast start."""
    from array import array
    return array(code, values)

# ---- Time ----


def micros():
    """Microseconds since the board started, from the timer of the chip."""
    if _timer is None:
        return _time.monotonic_ns() // 1000
    while True:
        hi = _timer[ST_CHI // 4]
        lo = _timer[ST_CLO // 4]
        if hi == _timer[ST_CHI // 4]:
            return hi << 32 | lo


def millis():
    return micros() // 1000


def delay_us(us):
    """Exact wait. It sleeps for most of a long wait and spins for the end."""
    # A very long wait in parts: the 32 bit counter must not come round to the start.
    while us > 4000000000:
        delay_us(4000000000)
        us -= 4000000000
    start = _now()
    if us > 1000:
        _time.sleep((us - 500) / 1e6)
    while (_now() - start) & 0xffffffff < us:
        pass


def delay_ms(ms):
    delay_us(ms * 1000)


# ---- GPIO ----


# For each pin, made once: the calls that make it high and low, and where its
# level is. A Pin then does no sums. These forms were the fastest of those
# timed on the board.
_SET = {p: _partial(_setitem, _gpio, GPSET0 // 4 + (p >> 5), 1 << (p & 31)) for p in range(GPIO_MAX + 1)}
_CLR = {p: _partial(_setitem, _gpio, GPCLR0 // 4 + (p >> 5), 1 << (p & 31)) for p in _SET}
_LEV = {p: (GPLEV0 // 4 + (p >> 5), p & 31) for p in _SET}

# What this program took and app_run gives back: the pins it made outputs,
# and the pins with its PWM.
_outputs = set()
_pwm_pins = set()


def _check(pin):
    if pin not in _LEV:
        raise ValueError("a GPIO number is 0 to %d, not %r" % (GPIO_MAX, pin))


def _mode(pin, mode):
    reg = GPFSEL0 // 4 + pin // 10
    shift = pin % 10 * 3
    _gpio[reg] = _gpio[reg] & ~(7 << shift) | (mode & 7) << shift
    if mode == GPIO_OUT:
        _outputs.add(pin)
    else:
        _outputs.discard(pin)


def _pull(pin, pull):
    if pull is None or pull < 0:
        return
    clk = GPPUDCLK0 // 4 + (pin >> 5)
    # The chip takes the setting on a clock pulse of 150 cycles or more.
    _gpio[GPPUD // 4] = pull
    delay_us(5)
    _gpio[clk] = 1 << (pin & 31)
    delay_us(5)
    _gpio[GPPUD // 4] = 0
    _gpio[clk] = 0


# GPIO 0 to 31 in one access: one bit for each pin.
gpio_set_mask = _partial(_setitem, _gpio, GPSET0 // 4)
gpio_clear_mask = _partial(_setitem, _gpio, GPCLR0 // 4)
gpio_read_all = _partial(_getitem, _gpio, GPLEV0 // 4)

# liboraspi.so times a pulse in C when it is there. False: not looked for yet.
_lib = False


def _native():
    global _lib
    if _lib is False:
        _lib = None
        try:
            import ctypes
            lib = ctypes.CDLL("liboraspi.so")
            lib.gpio_pulse.argtypes = (ctypes.c_uint, ctypes.c_uint)
            lib.gpio_pulse.restype = None
            lib.gpio_pulse_in.argtypes = (ctypes.c_uint, ctypes.c_int, ctypes.c_uint)
            lib.gpio_pulse_in.restype = ctypes.c_long
            if lib.oraspi_init() == 0:
                _lib = lib
        except (ImportError, OSError, AttributeError):
            pass
    return _lib


# struct gpio_v2_line_request of the kernel: 592 bytes. Offsets of its parts.
_LINE_REQUEST = 0xC250B407
_LINE_CONSUMER, _LINE_FLAGS, _LINE_ATTR, _LINE_COUNT, _LINE_FD = 256, 288, 320, 560, 588
_LINE_INPUT, _LINE_RISING, _LINE_FALLING = 1 << 2, 1 << 4, 1 << 5
_LINE_PULL = {PULL_UP: 1 << 8, PULL_DOWN: 1 << 9, PULL_OFF: 1 << 10}
_LINE_DEBOUNCE = 3


def _watch(pin, edges, pull, debounce_us):
    """Ask the kernel for the edges of a pin. Returns a file descriptor: close it to stop.

    The pin becomes an input.
    """
    flags = _LINE_INPUT | _LINE_PULL.get(pull, 0)
    if edges & EDGE_RISING:
        flags |= _LINE_RISING
    if edges & EDGE_FALLING:
        flags |= _LINE_FALLING
    req = bytearray(592)
    _struct.pack_into("I", req, 0, pin)
    req[_LINE_CONSUMER:_LINE_CONSUMER + 6] = b"oraspi"
    _struct.pack_into("QI", req, _LINE_FLAGS, flags, 1 if debounce_us else 0)
    if debounce_us:
        # One attribute: its number, the time, and the lines it is for (the first one).
        _struct.pack_into("IIQQ", req, _LINE_ATTR, _LINE_DEBOUNCE, 0, debounce_us, 1)
    _struct.pack_into("I", req, _LINE_COUNT, 1)
    chip = _os.open(GPIO_CHIP, _os.O_RDONLY)
    try:
        _fcntl.ioctl(chip, _LINE_REQUEST, req)
    finally:
        _os.close(chip)
    _outputs.discard(pin)
    return _struct.unpack_from("i", req, _LINE_FD)[0]


_HEADER = (
    PIN_3V3, PIN_5V, GPIO_2, PIN_5V, GPIO_3, PIN_GND, GPIO_4, GPIO_14, PIN_GND, GPIO_15,
    GPIO_17, GPIO_18, GPIO_27, PIN_GND, GPIO_22, GPIO_23, PIN_3V3, GPIO_24, GPIO_10, PIN_GND,
    GPIO_9, GPIO_25, GPIO_11, GPIO_8, PIN_GND, GPIO_7, GPIO_0, GPIO_1, GPIO_5, PIN_GND,
    GPIO_6, GPIO_12, GPIO_13, PIN_GND, GPIO_19, GPIO_16, GPIO_26, GPIO_20, PIN_GND, GPIO_21,
)

# Table 6-31 of the datasheet: ALT0 to ALT5 of GPIO 0 to 27.
_ALT = (
    ("SDA0", "SA5", None, None, None, None),
    ("SCL0", "SA4", None, None, None, None),
    ("SDA1", "SA3", None, None, None, None),
    ("SCL1", "SA2", None, None, None, None),
    ("GPCLK0", "SA1", None, None, None, "ARM_TDI"),
    ("GPCLK1", "SA0", None, None, None, "ARM_TDO"),
    ("GPCLK2", "SOE_N", None, None, None, "ARM_RTCK"),
    ("SPI0_CE1_N", "SWE_N", None, None, None, None),
    ("SPI0_CE0_N", "SD0", None, None, None, None),
    ("SPI0_MISO", "SD1", None, None, None, None),
    ("SPI0_MOSI", "SD2", None, None, None, None),
    ("SPI0_SCLK", "SD3", None, None, None, None),
    ("PWM0", "SD4", None, None, None, "ARM_TMS"),
    ("PWM1", "SD5", None, None, None, "ARM_TCK"),
    ("TXD0", "SD6", None, None, None, "TXD1"),
    ("RXD0", "SD7", None, None, None, "RXD1"),
    (None, "SD8", None, "CTS0", "SPI1_CE2_N", "CTS1"),
    (None, "SD9", None, "RTS0", "SPI1_CE1_N", "RTS1"),
    ("PCM_CLK", "SD10", None, "BSCSL_SDA", "SPI1_CE0_N", "PWM0"),
    ("PCM_FS", "SD11", None, "BSCSL_SCL", "SPI1_MISO", "PWM1"),
    ("PCM_DIN", "SD12", None, "BSCSL_MISO", "SPI1_MOSI", "GPCLK0"),
    ("PCM_DOUT", "SD13", None, "BSCSL_CE_N", "SPI1_SCLK", "GPCLK1"),
    (None, "SD14", None, "SD1_CLK", "ARM_TRST", None),
    (None, "SD15", None, "SD1_CMD", "ARM_RTCK", None),
    (None, "SD16", None, "SD1_DAT0", "ARM_TDO", None),
    (None, "SD17", None, "SD1_DAT1", "ARM_TCK", None),
    (None, None, None, "SD1_DAT2", "ARM_TDI", None),
    (None, None, None, "SD1_DAT3", "ARM_TMS", None),
)
# The place of each function select code in the table.
_ALT_COLUMN = {GPIO_ALT0: 0, GPIO_ALT1: 1, GPIO_ALT2: 2, GPIO_ALT3: 3, GPIO_ALT4: 4, GPIO_ALT5: 5}


def pin_to_gpio(position):
    """The GPIO number at a header position (1 to 40), or PIN_GND, PIN_3V3 or PIN_5V."""
    if not 1 <= position <= BOARD_HEADER_PINS:
        raise ValueError("a header position is 1 to %d, not %r" % (BOARD_HEADER_PINS, position))
    return _HEADER[position - 1]


def gpio_to_pin(pin):
    """The header position of a GPIO, or 0 when it is not on the header."""
    return _HEADER.index(pin) + 1 if 0 <= pin <= GPIO_HEADER_MAX else 0


def gpio_alt_name(pin, mode):
    """The datasheet name of what a pin does in a mode, like "SDA1". None when it has none."""
    if 0 <= pin <= GPIO_HEADER_MAX and mode in _ALT_COLUMN:
        return _ALT[pin][_ALT_COLUMN[mode]]
    return None


def gpio_reset_pull(pin):
    """The pull a pin has after a reset: PULL_UP for GPIO 0 to 8, PULL_DOWN for the others."""
    return PULL_UP if pin <= 8 else PULL_DOWN


class _Closing:
    __slots__ = ()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class _Device(_Closing):
    """A device file of the kernel in fd. It closes with close(), at the end
    of a with block, or when the program holds the object no more."""

    __slots__ = ("fd",)

    def close(self):
        fd = getattr(self, "fd", -1)
        if fd >= 0:
            self.fd = -1
            _os.close(fd)

    __del__ = close


class Pin(_Closing):
    """One GPIO pin: Pin(GPIO_17, GPIO_OUT). Without a mode the pin stays as it is.

    on(), off(), read() and write(value) are made for the pin when the object
    is made, so a call does no sums. on() and off() are single calls into C,
    with no Python code in between.
    """

    __slots__ = ("pin", "on", "off", "read", "write", "_pull", "_fd", "_watch")

    def __init__(self, pin, mode=None, pull=None, value=None):
        _check(pin)
        self.pin = pin
        self.on = _SET[pin]
        self.off = _CLR[pin]
        self.read = lambda reg=_gpio, at=_LEV[pin][0], bit=_LEV[pin][1]: reg[at] >> bit & 1
        self.write = lambda value, on=_SET[pin], off=_CLR[pin]: on() if value else off()
        self._fd = -1
        self._watch = None
        self.pull = pull
        # The level first, so an output does not start with the wrong one.
        if value is not None:
            self.write(value)
        if mode is not None:
            _mode(pin, mode)

    @property
    def mode(self):
        """What the pin does: GPIO_IN, GPIO_OUT, or GPIO_ALT0 to GPIO_ALT5. Set it to change that."""
        return _gpio[GPFSEL0 // 4 + self.pin // 10] >> self.pin % 10 * 3 & 7

    @mode.setter
    def mode(self, mode):
        _mode(self.pin, mode)

    @property
    def pull(self):
        """The pull that was set through this object, or None. The chip cannot be asked for it."""
        return self._pull

    @pull.setter
    def pull(self, pull):
        self._pull = pull
        _pull(self.pin, pull)

    def toggle(self):
        self.write(not self.read())

    def pulse(self, us):
        """High for a number of microseconds, then low. Does not sleep.

        With liboraspi.so (it is in the development environment) the time is
        exact. Without it, the pulse is some 20 us longer.
        """
        lib = _native()
        if lib:
            lib.gpio_pulse(self.pin, us)
            return
        start = _now()
        self.on()
        while (_now() - start) & 0xffffffff < us:
            pass
        self.off()

    def pulse_in(self, level, timeout_us):
        """The length in microseconds of the next pulse at a level. None on a timeout.

        With liboraspi.so the result is exact to a microsecond. Without it, to
        some 20 us. The first call of pulse or pulse_in loads that library,
        which takes about 0.1 s on the board: a pulse in that time is not
        seen. Make one call at the start of a program where that counts.
        """
        lib = _native()
        if lib:
            us = lib.gpio_pulse_in(self.pin, 1 if level else 0, timeout_us)
            return None if us < 0 else us
        read, level = self.read, 1 if level else 0
        start = _now()
        # The end of a pulse that is running, then the start of the next one.
        while read() == level:
            if (_now() - start) & 0xffffffff > timeout_us:
                return None
        while read() != level:
            if (_now() - start) & 0xffffffff > timeout_us:
                return None
        start = _now()
        while read() == level:
            if (_now() - start) & 0xffffffff > timeout_us:
                return None
        return (_now() - start) & 0xffffffff

    def wait(self, edge=EDGE_BOTH, timeout=None, debounce=0.0):
        """Sleep until the level changes. timeout and debounce are in seconds.

        The pin becomes an input. Returns (EDGE_RISING or EDGE_FALLING, time
        in ns), or None after the timeout. Changes between two calls are kept
        and returned by the next calls, as long as edge and debounce stay the
        same: with new ones the pin is asked for again, and a change in that
        moment is lost.
        """
        watch = (edge, debounce)
        if self._watch != watch:
            self.close()
            self._fd = _watch(self.pin, edge, PULL_KEEP if self._pull is None else self._pull, int(debounce * 1e6))
            self._watch = watch
        if timeout is not None and not _select.select((self._fd,), (), (), timeout)[0]:
            return None
        time_ns, kind = _struct.unpack_from("QI", _os.read(self._fd, 48))
        return (EDGE_RISING if kind == 1 else EDGE_FALLING), time_ns

    def close(self):
        """Stop watching for edges. The mode and the level of the pin stay."""
        fd = getattr(self, "_fd", -1)
        if fd >= 0:
            self._fd = -1
            self._watch = None
            _os.close(fd)

    __del__ = close


# ---- PWM ----

_PWM_PINS = {PWM_0_ALT: (0, GPIO_ALT0), PWM_1_ALT: (1, GPIO_ALT0), PWM_0: (0, GPIO_ALT5), PWM_1: (1, GPIO_ALT5)}


def _pwm_channel(pin):
    """The channel (0 or 1) and the pin function of a PWM pin."""
    try:
        return _PWM_PINS[pin]
    except (KeyError, TypeError):
        raise ValueError("PWM is on PWM_0, PWM_0_ALT, PWM_1 and PWM_1_ALT (GPIO 18, 12, 19 and 13)") from None


def _cm_wait(busy):
    start = _now()
    while _clock[CM_PWMCTL // 4] & CM_CTL_BUSY != busy and (_now() - start) & 0xffffffff < 1000:
        pass


def _pwm_clock():
    """Start the PWM clock, unless it runs as needed: both channels share it."""
    div = 2 << CM_DIV_INT_SHIFT
    running = CM_CTL_BUSY | CM_CTL_ENAB | CM_SRC_PLLD
    if _clock[CM_PWMCTL // 4] & (CM_CTL_BUSY | CM_CTL_ENAB | 0xf) == running and \
            _clock[CM_PWMDIV // 4] & 0xffffff == div:
        return
    ctl = _pwm[PWM_CTL // 4]
    _pwm[PWM_CTL // 4] = 0
    # Stop the clock with its source as it is: the source may change only while it stands still.
    _clock[CM_PWMCTL // 4] = CM_PASSWD | _clock[CM_PWMCTL // 4] & 0x70f
    _cm_wait(0)
    if _clock[CM_PWMCTL // 4] & CM_CTL_BUSY:
        _clock[CM_PWMCTL // 4] = CM_PASSWD | CM_CTL_KILL
        _cm_wait(0)
    _clock[CM_PWMDIV // 4] = CM_PASSWD | div
    _clock[CM_PWMCTL // 4] = CM_PASSWD | CM_SRC_PLLD
    delay_us(10)
    _clock[CM_PWMCTL // 4] = CM_PASSWD | CM_CTL_ENAB | CM_SRC_PLLD
    _cm_wait(CM_CTL_BUSY)
    _pwm[PWM_CTL // 4] = ctl


def _pwm_data(duty, steps):
    return 0 if duty <= 0 else steps if duty >= 1 else int(duty * steps + 0.5)


def _pwm_off(pin):
    ch, _ = _PWM_PINS[pin]
    _pwm[PWM_CTL // 4] = _pwm[PWM_CTL // 4] & ~(0xff << ch * 8)
    delay_us(10)
    _mode(pin, GPIO_IN)
    _pwm_pins.discard(pin)


class PWM(_Closing):
    """Hardware PWM on PWM_0, PWM_0_ALT, PWM_1 or PWM_1_ALT. duty is 0.0 to 1.0.

    hz and duty can be set while it runs. The two pins of a channel carry the
    same signal. close() stops it and makes the pin an input.
    """

    __slots__ = ("pin", "_ch", "_hz", "_duty")

    def __init__(self, pin=PWM_0, hz=1000.0, duty=0.0):
        self._ch, alt = _pwm_channel(pin)
        self.pin = pin
        self._duty = duty
        self.hz = hz
        _mode(pin, alt)
        _pwm_pins.add(pin)
        # Mark-space mode and on, for this channel only.
        shift = self._ch * 8
        _pwm[PWM_CTL // 4] = _pwm[PWM_CTL // 4] & ~(0xff << shift) | (PWM_CTL_MSEN | PWM_CTL_PWEN) << shift
        delay_us(10)

    @property
    def hz(self):
        return self._hz

    @hz.setter
    def hz(self, hz):
        if not PWM_MIN_HZ <= hz <= PWM_MAX_HZ:
            raise ValueError("the PWM frequency is %s to %s Hz" % (PWM_MIN_HZ, PWM_MAX_HZ))
        _pwm_clock()
        steps = int(PWM_CLOCK_HZ / hz + 0.5)
        _pwm[(PWM_RNG2 if self._ch else PWM_RNG1) // 4] = steps
        _pwm[(PWM_DAT2 if self._ch else PWM_DAT1) // 4] = _pwm_data(self._duty, steps)
        self._hz = hz

    @property
    def duty(self):
        return self._duty

    @duty.setter
    def duty(self, duty):
        self._duty = duty
        _pwm[(PWM_DAT2 if self._ch else PWM_DAT1) // 4] = \
            _pwm_data(duty, _pwm[(PWM_RNG2 if self._ch else PWM_RNG1) // 4])

    def close(self):
        _pwm_off(self.pin)


class Servo(PWM):
    """A hobby servo on a PWM pin: SERVO_HZ, and a pulse of min_us to max_us for 0 to 180 degrees."""

    __slots__ = ("min_us", "max_us", "_angle")

    def __init__(self, pin=PWM_0, min_us=SERVO_MIN_US, max_us=SERVO_MAX_US):
        self.min_us = min_us
        self.max_us = max_us
        self._angle = None
        super().__init__(pin, SERVO_HZ, 0.0)

    @property
    def angle(self):
        return self._angle

    @angle.setter
    def angle(self, angle):
        self._angle = angle = min(max(angle, 0), 180)
        self.duty = (self.min_us + (self.max_us - self.min_us) * angle / 180.0) * SERVO_HZ / 1e6


# ---- I2C ----

_I2C_RDWR = 0x0707
_I2C_READ = 1
# struct i2c_msg of the kernel: address, flags, length, and where the bytes are.
_I2C_MSG = "HHHP"


class I2C(_Device):
    """An I2C bus: I2C(I2C_1). The pins are I2C_1_SDA and I2C_1_SCL."""

    __slots__ = ()

    def __init__(self, dev=I2C_1):
        self.fd = _os.open(dev, _os.O_RDWR)

    def transfer(self, addr, data=None, n=0):
        """Write data, then read n bytes, with no stop in between. Either may be left out.

        Returns the bytes that were read, or None when n is 0.
        """
        msgs = b""
        tx = rx = None
        if data:
            tx = _array("B", data)
            msgs += _pack(_I2C_MSG, addr, 0, len(tx), tx.buffer_info()[0])
        if n:
            rx = _array("B", bytes(n))
            msgs += _pack(_I2C_MSG, addr, _I2C_READ, n, rx.buffer_info()[0])
        if not msgs:
            raise ValueError("nothing to write or to read")
        table = _array("B", msgs)
        _fcntl.ioctl(self.fd, _I2C_RDWR,
                     _struct.pack("PI", table.buffer_info()[0], len(msgs) // _struct.calcsize(_I2C_MSG)))
        return rx.tobytes() if rx else None

    def write(self, addr, data):
        self.transfer(addr, data)

    def read(self, addr, n):
        return self.transfer(addr, None, n)

    def read_reg(self, addr, reg, n=1):
        """n bytes from a register of a device: the register number is sent first."""
        return self.transfer(addr, bytes((reg,)), n)

    def write_reg(self, addr, reg, data):
        if isinstance(data, int):
            data = (data,)
        self.transfer(addr, bytes((reg,)) + bytes(data))

    def probe(self, addr):
        """True when a device answers at the address."""
        try:
            self.transfer(addr, None, 1)
        except OSError:
            return False
        return True

    def scan(self):
        """The addresses that answer, 0x08 to 0x77."""
        return [addr for addr in range(0x08, 0x78) if self.probe(addr)]


# ---- SPI ----

_SPI_WR_MODE, _SPI_WR_BITS, _SPI_WR_SPEED, _SPI_MESSAGE = 0x40016B01, 0x40016B03, 0x40046B04, 0x40206B00
# struct spi_ioc_transfer of the kernel: where the bytes go out and come in, and how many.
_SPI_TRANSFER = _struct.Struct("=QQI12x")


class SPI(_Device):
    """An SPI device: SPI(SPI_0_CS0). mode is 0 to 3: clock polarity in bit 1, clock phase in bit 0."""

    __slots__ = ()

    def __init__(self, dev=SPI_0_CS0, hz=1000000, mode=0):
        mode, hz = _pack("B", mode), _pack("I", hz)
        self.fd = _os.open(dev, _os.O_RDWR)
        try:
            _fcntl.ioctl(self.fd, _SPI_WR_MODE, mode)
            _fcntl.ioctl(self.fd, _SPI_WR_BITS, b"\x08")
            _fcntl.ioctl(self.fd, _SPI_WR_SPEED, hz)
        except OSError:
            self.close()
            raise

    def _transfer(self, tx, rx, n):
        if n > SPI_MAX_TRANSFER:
            raise ValueError("one SPI transfer is %d bytes at most" % SPI_MAX_TRANSFER)
        _fcntl.ioctl(self.fd, _SPI_MESSAGE, _SPI_TRANSFER.pack(
            tx.buffer_info()[0] if tx else 0, rx.buffer_info()[0] if rx else 0, n))

    def transfer(self, data):
        """Send data and return what came in at the same time."""
        tx = _array("B", data)
        rx = _array("B", bytes(len(tx)))
        self._transfer(tx, rx, len(tx))
        return rx.tobytes()

    def write(self, data):
        tx = _array("B", data)
        self._transfer(tx, None, len(tx))

    def read(self, n):
        rx = _array("B", bytes(n))
        self._transfer(None, rx, n)
        return rx.tobytes()


# ---- Serial port ----

_TCSETS2 = 0x402C542B
# c_cflag of the kernel's termios2: 8 data bits, receiver on, no modem lines, speed as a number.
_UART_CFLAG = 0o60 | 0o200 | 0o4000 | 0o10000
_UART_VMIN = 6


class UART(_Device):
    """A serial port, raw, 8N1, at any speed: UART(UART_1, 115200).

    The pins are UART_1_TX and UART_1_RX. Set them to UART in "oraspi menu":
    as "console" they hold the login.
    """

    __slots__ = ()

    def __init__(self, dev=UART_1, baud=115200):
        cc = bytearray(19)
        cc[_UART_VMIN] = 1
        termios = _pack("IIIIB19sII", 0, 0, _UART_CFLAG, 0, 0, bytes(cc), baud, baud)
        self.fd = _os.open(dev, _os.O_RDWR | _os.O_NOCTTY)
        try:
            _fcntl.ioctl(self.fd, _TCSETS2, termios)
        except OSError:
            self.close()
            raise

    def write(self, data):
        return _os.write(self.fd, data)

    def read(self, n=4096, timeout=None):
        """Up to n bytes. Waits for the first byte, for timeout seconds at most. b"" after the timeout."""
        if timeout is not None and not _select.select((self.fd,), (), (), timeout)[0]:
            return b""
        return _os.read(self.fd, n)


# ---- 1-Wire ----


def _read_text(path):
    with open(path) as f:
        return f.read().strip("\0\n ")


def w1_temperature(sensor=None):
    """Degrees Celsius of a DS18B20 sensor. sensor is like "28-0123456789ab", or None for the first one."""
    if sensor is None:
        found = sorted(name for name in _os.listdir(W1_DEVICES) if name.startswith("28-"))
        if not found:
            raise OSError("no DS18B20 sensor in " + W1_DEVICES)
        sensor = found[0]
    return int(_read_text("%s/%s/temperature" % (W1_DEVICES, sensor))) / 1000


# ---- Watchdog: the board restarts when the program stops feeding it ----

_WDIOC_SETTIMEOUT = 0xC0045706
_watchdog = -1


def watchdog_start(seconds):
    """Start it with a time of 1 to WATCHDOG_MAX_S seconds. Returns the time that was set."""
    global _watchdog
    # Checked first: the open below starts the watchdog.
    seconds = int(seconds)
    if not 1 <= seconds <= WATCHDOG_MAX_S:
        raise ValueError("the watchdog time is 1 to %d seconds, not %d" % (WATCHDOG_MAX_S, seconds))
    # With a file in the place of the chip this is a PC: its own watchdog must stay off.
    if _MEM:
        return seconds
    value = _array("i", (seconds,))
    opened = _watchdog < 0
    if opened:
        _watchdog = _os.open(WATCHDOG, _os.O_WRONLY)
    try:
        _fcntl.ioctl(_watchdog, _WDIOC_SETTIMEOUT, value)
    except OSError:
        # A watchdog that this call started must not stay on with a time nobody chose.
        if opened:
            watchdog_stop()
        raise
    return value[0]


def watchdog_feed():
    if not _MEM:
        _os.write(_watchdog, b"\0")


def watchdog_stop():
    """Stop it. Without this, the board restarts when the program ends."""
    global _watchdog
    if _MEM:
        return
    fd, _watchdog = _watchdog, -1
    try:
        # The kernel stops the watchdog only when "V" comes before the close.
        _os.write(fd, b"V")
    finally:
        _os.close(fd)


# ---- Board ----


def board_temperature():
    """Temperature of the chip in degrees Celsius."""
    return int(_read_text(BOARD_TEMPERATURE)) / 1000


def board_throttled():
    """Power state bits: BOARD_UNDERVOLTAGE and the like. 0 when all is good."""
    # Firmware property "get throttled": size, request, tag, value size, request, value, end.
    msg = _array("I", (28, 0, 0x00030046, 4, 0, 0, 0))
    fd = _os.open("/dev/vcio", _os.O_RDONLY)
    try:
        _fcntl.ioctl(fd, 0xC0006400 | _struct.calcsize("P") << 16, msg)
    finally:
        _os.close(fd)
    return msg[5] & 0xf000f


def board_serial():
    """The serial number of the board, 16 hex digits: a fixed name for one device."""
    return _read_text(BOARD_SERIAL)


def led_set(on):
    """The green LED: True on, False off, None back to what the kernel shows on it."""
    if on is None or on < 0:
        # Back to the kernel: the trigger of the device tree, or SD card activity.
        with open(LED_ACT + "/trigger") as f:
            trigger = "actpwr" if "actpwr" in f.read() else "mmc0"
        with open(LED_ACT + "/trigger", "w") as f:
            f.write(trigger)
        return
    with open(LED_ACT + "/trigger", "w") as f:
        f.write("none")
    with open(LED_ACT + "/brightness", "w") as f:
        f.write("1" if on else "0")


class Display(_Closing):
    """The screen on HDMI as a block of memory (/dev/fb0).

    buffer holds height * stride bytes; a pixel is bpp bits (16: RGB565).
    """

    __slots__ = ("width", "height", "bpp", "stride", "buffer")

    def __init__(self, fb="fb0"):
        sys = "/sys/class/graphics/" + fb + "/"
        self.width, self.height = (int(v) for v in _read_text(sys + "virtual_size").split(","))
        self.bpp = int(_read_text(sys + "bits_per_pixel"))
        self.stride = int(_read_text(sys + "stride"))
        fd = _os.open("/dev/" + fb, _os.O_RDWR)
        try:
            self.buffer = _mmap.mmap(fd, self.stride * self.height)
        finally:
            _os.close(fd)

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


# ---- Log: one line on stderr for each call ----

_LOG_NAMES = ("DEBUG", "INFO ", "WARN ", "ERROR")
_log_min = {"debug": LOG_LEVEL_DEBUG, "warn": LOG_LEVEL_WARN, "error": LOG_LEVEL_ERROR, "off": LOG_LEVEL_OFF}.get(
    _os.environ.get("ORASPI_LOG", "").lower(), LOG_LEVEL_INFO)
_log_program = None


def log_level(level):
    """Write the lines of this level and over only: LOG_LEVEL_DEBUG to LOG_LEVEL_OFF.

    At the start the level is LOG_LEVEL_INFO, or the one that ORASPI_LOG names.
    """
    global _log_min
    _log_min = level


def _log(level, message, *values):
    """A line like "2027-01-31 12:00:00.250 INFO  app: message". values fill the % places of message."""
    global _log_program
    if level < _log_min:
        return
    if _log_program is None:
        import sys
        name = _os.path.basename(getattr(sys, "argv", None) and sys.argv[0] or "") or "python"
        _log_program = name[:-3] if name.endswith(".py") else name
    if values:
        try:
            message = message % values
        except (TypeError, ValueError):
            # A log call must never stop the program.
            message = "%s %r" % (message, values)
    now = _time.time()
    line = "%s.%03d %s %s: %s\n" % (_time.strftime("%Y-%m-%d %H:%M:%S", _time.localtime(now)),
                                    int(now * 1000) % 1000, _LOG_NAMES[level], _log_program, message)
    try:
        # One write for a line: lines of several threads and programs do not mix.
        _os.write(2, line.encode("utf-8", "replace"))
    except OSError:
        pass


log_debug = _partial(_log, LOG_LEVEL_DEBUG)
log_info = _partial(_log, LOG_LEVEL_INFO)
log_warn = _partial(_log, LOG_LEVEL_WARN)
log_error = _partial(_log, LOG_LEVEL_ERROR)

# ---- Tasks: functions that run at the same time, each in a thread of its own ----

_tasks = []
_task_failed = False


def _realtime(priority):
    """Give the thread that calls a real-time priority, and keep the program in memory."""
    import ctypes
    libc = ctypes.CDLL(None)
    libc.pthread_self.restype = ctypes.c_void_p
    libc.pthread_setschedparam.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
    param = ctypes.create_string_buffer(64)
    _struct.pack_into("i", param, 0, priority)
    # 1 is SCHED_FIFO: the thread runs until it waits, or one with a higher priority is ready.
    error = libc.pthread_setschedparam(libc.pthread_self(), 1, param)
    if error:
        raise OSError(error, _os.strerror(error) + ": a real-time priority needs root")
    # MCL_CURRENT | MCL_FUTURE: a step never waits for the SD card to bring a page back.
    libc.mlockall(3)


class Task(_Closing):
    """A function that runs at the same time as the rest: Task(read_sensor, period_us=10000).

    step(*args) is called every period_us on a fixed grid: the time that a
    step takes does not move the next ones. With a period of 0 it is called
    once, for a job that waits by itself.

    priority 0 is a normal thread. 1 to TASK_PRIORITY_MAX is a real-time
    thread: it runs before every normal program of the board and before the
    tasks with a lower number, and the program is kept in memory. This needs
    root. The kernel keeps 5% of the time for the rest, so the board still
    answers when such a task never waits.

    All tasks of a Python program share one interpreter: a step waits while
    another thread calculates. With a real-time task in the program, such a
    thread hands the interpreter over after 0.1 ms (sys.setswitchinterval).
    Still expect a step to start some milliseconds late now and then, and
    write a task that needs less in C (task_start in oraspi.h).

    An error in a step is written to the log and ends the program: a task
    that is gone must not go unseen. The tasks stop when the program ends
    (app_run), or with close().
    """
    __slots__ = ("name", "period_us", "priority", "_step", "_args", "_thread", "_ready", "_error", "_stop",
                 "_runs", "_missed", "_late", "_long")

    def __init__(self, step, period_us=0, priority=0, name=None, args=()):
        if not callable(step):
            raise TypeError("the step of a task is a function")
        if period_us < 0:
            raise ValueError("the period is 0 or more microseconds, not %d" % period_us)
        if not 0 <= priority <= TASK_PRIORITY_MAX:
            raise ValueError("the priority is 0 to %d, not %d" % (TASK_PRIORITY_MAX, priority))
        if len(_tasks) >= TASK_MAX:
            import errno
            raise OSError(errno.EAGAIN, "no more than %d tasks at once" % TASK_MAX)
        import threading
        self.name = name or getattr(step, "__name__", "task")
        self.period_us = period_us
        self.priority = priority
        self._step = step
        self._args = args
        self._error = None
        self._stop = False
        self._runs = self._missed = self._late = self._long = 0
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name=self.name, daemon=True)
        self._thread.start()
        # The step does not run before the priority is known to be set.
        self._ready.wait()
        if self._error:
            self._thread.join()
            raise self._error
        _tasks.append(self)

    def _run(self):
        global _task_failed
        try:
            if self.priority:
                import sys
                _realtime(self.priority)
                # A thread that calculates hands the interpreter over after 0.1 ms, not after 5 ms.
                sys.setswitchinterval(min(sys.getswitchinterval(), 0.0001))
        except OSError as e:
            self._error = e
            return
        finally:
            self._ready.set()
        step, args, period, clock = self._step, self._args, self.period_us * 1000, _time.monotonic_ns
        try:
            due = clock()
            while True:
                start = clock()
                step(*args)
                end = clock()
                self._runs += 1
                if start - due > self._late:
                    self._late = start - due
                if end - start > self._long:
                    self._long = end - start
                if not period:
                    return
                due += period
                if end >= due:
                    lost = (end - due) // period + 1
                    self._missed += lost
                    due += lost * period
                # In parts, so close() does not wait for a long period to end.
                while not self._stop:
                    wait = due - clock()
                    if wait <= 0:
                        break
                    _time.sleep(min(wait, 100000000) / 1e9)
                if self._stop:
                    return
        except BaseException as e:
            import signal
            import threading
            import traceback
            log_error("task %s stopped by %s: %s\n%s", self.name, type(e).__name__, e, traceback.format_exc().rstrip())
            _task_failed = True
            # The main thread ends where it is, also in the middle of a wait.
            signal.pthread_kill(threading.main_thread().ident, signal.SIGINT)

    def stats(self):
        """What the task did so far, as a dict.

        runs: the steps that were run. missed: the periods that were lost,
        because a step took too long or the task was held up. late_us_max:
        the longest time between the moment of a step and its start.
        run_us_max: the longest step.
        """
        return {"runs": self._runs, "missed": self._missed, "late_us_max": self._late // 1000,
                "run_us_max": self._long // 1000}

    def close(self):
        """Stop after the step that runs now, and wait until it is done: two seconds at most."""
        import threading
        self._stop = True
        if self._thread is not threading.current_thread():
            self._thread.join(2.0)
        if self in _tasks:
            _tasks.remove(self)


# ---- The program ----


def _release():
    """Give back what this program took: its tasks and PWM stop, its outputs become inputs, its watchdog stops."""
    for task in tuple(_tasks):
        task.close()
    for give_back, taken in ((_pwm_off, _pwm_pins), (lambda pin: _mode(pin, GPIO_IN), _outputs)):
        for pin in tuple(taken):
            try:
                give_back(pin)
            except OSError:
                pass
    if _watchdog >= 0:
        try:
            watchdog_stop()
        except OSError:
            pass


def app_run(main, *args):
    """Run main(*args) as the program and end with its status. Write this as the last line.

    However the program ends, its tasks are stopped and its hardware is
    given back: the pins that it made outputs are inputs again, its PWM is
    off and its watchdog is stopped.

    - main returns: the status is what it returned, or 0.
    - Ctrl-C or a stop signal (SIGTERM, as "dev service stop" sends): the
      program ends where it is, "finally" and "with" blocks run, status 0.
    - An error that nothing caught, in main or in a task: it is written to
      the log with the place where it came from, status 1. A service is then
      started again.

    The watchdog is for a program that hangs, or ends with no chance to do
    this: then the board restarts.
    """
    import signal
    import sys

    def stop(number, frame):
        raise SystemExit(0)

    stops = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
    status = 1
    try:
        for number in stops:
            signal.signal(number, stop)
        status = main(*args)
    except SystemExit as e:
        status = e.code
    except BaseException as e:
        import traceback
        log_error("stopped by %s: %s\n%s", type(e).__name__, e, traceback.format_exc().rstrip())
    finally:
        # Not stopped half way by a second signal.
        for number in stops:
            signal.signal(number, signal.SIG_IGN)
        _release()
    sys.exit(1 if _task_failed else status)


# ---- python3 -m oraspi bench ----


def _bench(pin):
    """How many calls a second a program gets, as it would write them."""
    n = 200000
    led = Pin(pin)
    start = micros()
    for _ in range(n):
        led.on()
    a = micros()
    for _ in range(n):
        led.write(1)
    b = micros()
    for _ in range(n):
        led.read()
    c = micros()
    for name, us in (("Pin.on() and Pin.off()", a - start), ("Pin.write()", b - a), ("Pin.read()", c - b)):
        print("%-24s %4.0f thousand a second" % (name, n * 1000 / us))


def _main(args):
    if args[:1] == ["bench"] and len(args) <= 2:
        if len(args) == 2:
            pin = Pin(int(args[1]), GPIO_OUT)
            print("GPIO%d becomes an output and ends as an input." % pin.pin)
            _bench(pin.pin)
            pin.off()
            pin.mode = GPIO_IN
        else:
            # No pin changes: the writes go through a mask with no bit. Only with a pin number one is set.
            pin = GPIO_26
            _SET[pin] = _partial(_setitem, _gpio, GPSET0 // 4, 0)
            _CLR[pin] = _partial(_setitem, _gpio, GPCLR0 // 4, 0)
            _bench(pin)
        return 0
    print("oraspi %s for the %s (%s)" % (ORASPI_VERSION, BOARD_NAME, BOARD_SOC))
    print("usage: python3 -m oraspi bench [PIN]    time the calls of a Pin")
    print("The pins of the board, and what is on them: pins")
    return 2 if args else 0


if __name__ == "__main__":
    import sys
    sys.exit(_main(sys.argv[1:]))
