# The oraspi library

The hardware of the Raspberry Pi Zero W in two files:

- [oraspi.h](../layers/meta-oraspi/recipes-core/oraspi-sdk/files/oraspi.h) for C and C++
- [oraspi.py](../layers/meta-oraspi/recipes-core/oraspi-sdk/files/oraspi.py) for Python

Each file is complete by itself, and both have the same names. A program
that uses `GPIO_17`, `I2C_1` or `gpio_write` reads the same in both
languages. The files are the reference: every name has its comment there.
This page is the overview.

## Using it

Both files are in the development environment (`./oraspi dev`), with
nothing to install.

```sh
./oraspi dev gcc -O2 app.c -loraspi -o app      # C
./oraspi dev python3 app.py                     # Python
```

In C there is a second way, with no library to link. Write
`#define ORASPI_IMPLEMENTATION` before the include in one of your `.c`
files. Then the header is all the program needs:

```c
#define ORASPI_IMPLEMENTATION
#include <oraspi.h>
```

A recipe of your own in the image gets the header and `liboraspi.a` with
`DEPENDS = "oraspi-sdk"`.

Rules that hold for both files:

- A program must run as root. `dev` does.
- Pin numbers are GPIO (BCM) numbers. `PIN_11` and the like give the GPIO
  number at a position of the header.
- In C, call `oraspi_init()` once before the GPIO, PWM and time functions.
  It returns -1 when the registers cannot be reached. In Python the import
  does this.
- In C a function returns -1 on an error, with `errno` set. In Python an
  error is an `OSError`, or a `ValueError` for a wrong pin or value.
- In C the GPIO calls do not check the pin number, to stay fast. Use the
  names. Python checks it.
- The functions are not made for use from several threads at once.

## Names of the board

| Names | Value |
|---|---|
| `GPIO_0` to `GPIO_27` | The GPIO numbers of the header |
| `PIN_3` to `PIN_40` | The GPIO number at a header position. Power and ground positions have no name. |
| `PIN_GND`, `PIN_3V3`, `PIN_5V` | What `pin_to_gpio()` returns for a position without a GPIO |
| `GPIO_MAX`, `GPIO_HEADER_MAX` | 53, the last GPIO of the chip, and 27, the last one on the header |
| `GPIO_LED_ACT`, `GPIO_WL_ON`, `GPIO_WIFI_CLK`, `GPIO_BT_ON`, `GPIO_HDMI_HPD` | Pins of the board that are not on the header |
| `I2C_1` | `/dev/i2c-1`. Its pins: `I2C_1_SDA`, `I2C_1_SCL` |
| `SPI_0_CS0`, `SPI_0_CS1` | `/dev/spidev0.0` and `0.1`. The pins: `SPI_0_MOSI`, `SPI_0_MISO`, `SPI_0_SCLK`, `SPI_0_CE0`, `SPI_0_CE1` |
| `UART_1` | `/dev/ttyS0`, the mini UART. Its pins: `UART_1_TX`, `UART_1_RX` |
| `PWM_0`, `PWM_0_ALT`, `PWM_1`, `PWM_1_ALT` | The pins with hardware PWM: GPIO 18, 12, 19 and 13 |
| `BOARD_NAME`, `BOARD_SOC`, `BOARD_HEADER_PINS` | "Raspberry Pi Zero W", "BCM2835", 40 |
| `ORASPI_VERSION` | The version of the library |

[pinout.md](pinout.md) has the header with all alternate functions.

## GPIO

| Call | What it does |
|---|---|
| `gpio_mode(pin, mode)` | `GPIO_IN`, `GPIO_OUT`, or `GPIO_ALT0` to `GPIO_ALT5` |
| `gpio_get_mode(pin)` | The mode a pin has now |
| `gpio_pull(pin, pull)` | `PULL_UP`, `PULL_DOWN`, `PULL_OFF`. `PULL_KEEP` changes nothing. |
| `gpio_write(pin, value)` | High or low |
| `gpio_read(pin)` | 1 or 0 |
| `gpio_toggle(pin)` | The other level |
| `gpio_set_mask(mask)`, `gpio_clear_mask(mask)` | GPIO 0 to 31 in one access: one bit for each pin |
| `gpio_read_all()` | The levels of GPIO 0 to 31 as one number |
| `gpio_pulse(pin, us)` | High for a number of microseconds, then low. Does not sleep. |
| `gpio_pulse_in(pin, level, timeout_us)` | The length of the next pulse in microseconds. -1 (Python: `None`) on a timeout. |
| `gpio_watch(pin, edges, pull, debounce_us)` | Edge events from the kernel. Returns a file descriptor: close it to stop. |
| `gpio_wait(fd, timeout_ms)` | Sleeps until an edge comes. `EDGE_RISING`, `EDGE_FALLING`, or 0 (Python: `None`) on a timeout. |
| `pin_to_gpio(position)`, `gpio_to_pin(pin)` | Between header positions and GPIO numbers |
| `gpio_alt_name(pin, mode)` | The datasheet name of a function, like "SDA1" |
| `gpio_reset_pull(pin)` | The pull a pin has after a reset |
| `gpio_consumer(pin, name, size)` | C only: the name of the kernel driver that holds a pin |

`gpio_wait` also gives the time of the edge in nanoseconds: in C through
its last argument, in Python as the second part of the result.

Python has a class for one pin:

```python
led = Pin(GPIO_17, GPIO_OUT, value=0)       # the level is set before the pin becomes an output
led.on(); led.off(); led.toggle()
led.write(1); led.value = 0

button = Pin(GPIO_27, GPIO_IN, pull=PULL_UP)
button.read()                               # also: button.value
edge = button.wait(EDGE_FALLING, timeout=5, debounce=0.01)      # None after 5 s
```

`Pin(GPIO_14)` with no mode leaves the pin as it is. `on()`, `off()` and
`read()` are the fastest calls in Python.

## Time

| Call | What it does |
|---|---|
| `micros()`, `millis()` | Time since the board started, from the timer of the chip |
| `delay_us(us)`, `delay_ms(ms)` | Exact wait. It sleeps for most of a long wait and spins for the end. |

Measured on the board: `delay_us(1500)` took 1501 us in C. In Python,
`delay_us(1000)` took 1086 us and `delay_us(20000)` took 20072 us, with the
two clock reads of the measurement in it.

## PWM

Hardware PWM, so the signal stays exact while the program does other work.

| Call | What it does |
|---|---|
| `pwm_start(pin, hz, duty)` | Start a channel. `duty` is 0.0 to 1.0, `hz` is `PWM_MIN_HZ` to `PWM_MAX_HZ`. |
| `pwm_duty(pin, duty)` | Change the duty of a running channel |
| `pwm_stop(pin)` | Stop it. The pin becomes an input. |
| `servo_write(pin, degrees)` | C: turn a hobby servo to 0 to 180 degrees |

```python
fan = PWM(PWM_0, hz=25000, duty=0.4)
fan.duty = 0.8
fan.close()

arm = Servo(PWM_1)          # SERVO_HZ, pulses of SERVO_MIN_US to SERVO_MAX_US
arm.angle = 90
```

The chip has two channels. `PWM_0` and `PWM_0_ALT` carry the same signal,
and so do `PWM_1` and `PWM_1_ALT`. Both channels share one clock of
`PWM_CLOCK_HZ`.

## I2C

| C | Python | What it does |
|---|---|---|
| `i2c_open(I2C_1)` | `I2C(I2C_1)` | Open the bus |
| `i2c_transfer(fd, addr, tx, ntx, rx, nrx)` | `bus.transfer(addr, data, n)` | Write, then read, with no stop in between |
| `i2c_write`, `i2c_read` | `bus.write(addr, data)`, `bus.read(addr, n)` | One direction |
| `i2c_read_reg`, `i2c_write_reg` | `bus.read_reg(addr, reg, n)`, `bus.write_reg(addr, reg, data)` | A register of a device |
| `i2c_probe(fd, addr)` | `bus.probe(addr)` | Does a device answer? |
| `i2c_scan(fd, found)` | `bus.scan()` | The addresses that answer, 0x08 to 0x77 |
| `i2c_close(fd)` | `bus.close()` | |

The I2C function must be on for GPIO 2 and 3 in `./oraspi menu`. It is by
default.

## SPI

| C | Python | What it does |
|---|---|---|
| `spi_open(SPI_0_CS0, hz, mode)` | `SPI(SPI_0_CS0, hz=1000000, mode=0)` | Open a device. `mode` is 0 to 3. |
| `spi_transfer(fd, tx, rx, n)` | `dev.transfer(data)` | Send and receive at once |
| `spi_write`, `spi_read` | `dev.write(data)`, `dev.read(n)` | One direction |
| `spi_close(fd)` | `dev.close()` | |

One transfer can be `SPI_MAX_TRANSFER` bytes (65536).

## Serial port

| C | Python | What it does |
|---|---|---|
| `uart_open(UART_1, baud)` | `UART(UART_1, 115200)` | Open a port raw, 8N1, at any speed |
| `uart_read(fd, data, n, timeout_ms)` | `port.read(n, timeout)` | Up to n bytes. Waits for the first one. |
| `uart_write(fd, data, n)` | `port.write(data)` | |
| `uart_close(fd)` | `port.close()` | |

`UART_1` is on GPIO 14 and 15. Give these pins the UART function in
`./oraspi menu` first: by default they are the login console. A USB serial
adapter works the same way with its own path, like `/dev/ttyUSB0`.

## 1-Wire, watchdog and the board

| Call | What it does |
|---|---|
| `w1_temperature(id, &celsius)`, Python `w1_temperature(id)` | A DS18B20 sensor. With no id: the first one. |
| `watchdog_start(seconds)` | The board restarts when the program stops feeding it. 1 to `WATCHDOG_MAX_S` seconds. |
| `watchdog_feed()` | Call it more often than the time that was set |
| `watchdog_stop()` | Without this, the board restarts when the program ends |
| `board_temperature()` | Temperature of the chip in degrees Celsius |
| `board_throttled()` | Power state bits: `BOARD_UNDERVOLTAGE`, `BOARD_THROTTLED`, `BOARD_WAS_UNDERVOLTAGE`, `BOARD_WAS_THROTTLED`. 0 when all is good. |
| `board_serial()` | The serial number of the board: a fixed name for one device |
| `led_set(on)` | The green LED: on, off, or (C: -1, Python: `None`) back to the kernel |

Python also has `Display`, the screen on HDMI as a block of memory
(`/dev/fb0`), with `fill()` and `pixel()`.

In Python every class closes with `close()`, or by itself at the end of a
`with` block:

```python
with I2C(I2C_1) as bus, PWM(PWM_0, hz=1000, duty=0.5):
    print(bus.scan())
```

## The registers

Both files hold the register blocks of the BCM2835 and the offsets and bits
in them, with the names of the datasheet: `GPIO_BASE`, `GPFSEL0`, `GPSET0`,
`GPLEV0`, `GPPUD`, `PWM_BASE`, `PWM_CTL`, `PWM_RNG1`, `CM_BASE`,
`CM_PWMCTL`, `ST_BASE`, `ST_CLO` and the rest. So a program can do what the
library has no function for:

```c
REG32(oraspi_pwm, PWM_CTL) |= PWM_CTL_POLA;     /* channel 0 upside down */
```

`oraspi_gpio`, `oraspi_pwm`, `oraspi_clock` and `oraspi_timer` point to the
blocks after `oraspi_init()`.

## On a PC, without a board

With `ORASPI_MEM=FILE` in the environment, the file takes the place of the
chip in both files. The registers are then plain memory: what a program
wrote can be read back, and the time comes from the clock of the kernel.
The tests of this project work this way (`tests/run.sh`).

```sh
ORASPI_MEM=/tmp/chip python3 app.py
python3 -m oraspi                   # the header, as text
```

The file takes the place of the registers only. The watchdog is not started
then, so a test cannot restart the computer. The bus, LED and sensor calls
still use the devices of the computer they run on.

Without that variable the library maps `/dev/mem` only on a Raspberry Pi:
on any other computer `oraspi_init()` fails, and Python raises an `OSError`
at the first use of a pin.

## Speed

Measured on the board (Pi Zero W, 1 GHz):

| | C | Python |
|---|---|---|
| `gpio_write` | 61 million a second | 115 thousand a second |
| `Pin.on()`, `Pin.off()` | | 200 thousand a second |
| `gpio_read` | 20 million a second | 90 thousand a second |
| `Pin.read()` | | 110 thousand a second |
| `import oraspi` | | 70 ms |

`pins bench` and `python3 -m oraspi bench` measure this on your board. They
change no pin. With a GPIO number (`pins bench 17`) the test runs on that
pin, which then becomes an output for the time of the test.

In C the GPIO calls are inline: a write is one store to a register. In
Python a call costs some microseconds on this processor, whatever it does.
So for a pulse or a protocol with exact timing, use `gpio_pulse` and
`gpio_pulse_in` (they run in C when `liboraspi.so` is there, as it is in
`dev`), hardware PWM, or a C program. The first call of one of the two
loads that library, which takes about 0.1 s on the board. Make one call
at the start of the program if the first pulse must not be missed.

## Adding to the library

The two files grow together:

- A new part is a new section in both files, with the same names. Mark it
  as the other sections are marked (`/* ---- Name ---- */` and
  `# ---- Name ----`).
- A constant goes into both files. `tests/test_oraspi.py` fails when a name
  or a value is in one file and not in the other.
- In C, a name that a program should not use starts with `oraspi_`. In
  Python it starts with `_`.
- Add the registers a new part writes to the tests: `tests/test_oraspi.c`
  and `tests/test_oraspi.py` read them back from the file in the place of
  the chip.
