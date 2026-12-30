# The oraspi library

The hardware of the Raspberry Pi Zero W in two files:

- [oraspi.h](../layers/meta-oraspi/recipes-core/oraspi-sdk/files/oraspi.h) for C and C++
- [oraspi.py](../layers/meta-oraspi/recipes-core/oraspi-sdk/files/oraspi.py) for Python

Each file is complete by itself, and both are one library: the same
constants, the same parts, the same behaviour. What a function does in C
(`gpio_write`, `i2c_open`, `task_start`), an object does in Python (`Pin`,
`I2C`, `Task`). There is one way to do each thing in each language. The
files are the reference: every name has its comment there. This page is the
overview.

[The examples](../layers/meta-oraspi/recipes-core/oraspi-sdk/files/examples/README.md)
show the library at work: a display, sensors, a web API, MQTT and real-time
tasks, one file each. On the board they are in `/work/examples`.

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
- In C, `gpio_write` and `gpio_read` do not check the pin number, to stay
  fast. With any number they stay inside the registers of the GPIO.
  `gpio_mode`, `gpio_get_mode` and `gpio_pull` refuse a number over
  `GPIO_MAX`. Python checks every number.
- With several tasks: a write or a read of a level is one access to a
  register, and safe from any task. The mode and the pull of pins are
  changed in steps: do that from one task, or before the tasks start. A bus
  handle can be used from several tasks: the kernel does one transfer at a
  time.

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

| C | Python | What it does |
|---|---|---|
| `gpio_mode(pin, mode)`, `gpio_get_mode(pin)` | `Pin(pin, mode)`, `pin.mode` | `GPIO_IN`, `GPIO_OUT`, or `GPIO_ALT0` to `GPIO_ALT5` |
| `gpio_pull(pin, pull)` | `Pin(pin, pull=...)`, `pin.pull` | `PULL_UP`, `PULL_DOWN`, `PULL_OFF`. `PULL_KEEP` changes nothing. |
| `gpio_write(pin, value)` | `pin.write(value)`, `pin.on()`, `pin.off()` | High or low |
| `gpio_read(pin)` | `pin.read()` | 1 or 0 |
| `gpio_toggle(pin)` | `pin.toggle()` | The other level |
| `gpio_pulse(pin, us)` | `pin.pulse(us)` | High for a number of microseconds, then low. Does not sleep. |
| `gpio_pulse_in(pin, level, timeout_us)` | `pin.pulse_in(level, timeout_us)` | The length of the next pulse in microseconds. -1 (Python: `None`) on a timeout. |
| `gpio_watch(pin, edges, pull, debounce_us)`, `gpio_wait(fd, timeout_ms, &time_ns)` | `pin.wait(edge, timeout, debounce)` | Sleeps in the kernel until an edge comes. `EDGE_RISING` or `EDGE_FALLING` with the time of the edge, or 0 (Python: `None`) on a timeout. |
| `gpio_set_mask(mask)`, `gpio_clear_mask(mask)` | the same | GPIO 0 to 31 in one access: one bit for each pin |
| `gpio_read_all()` | the same | The levels of GPIO 0 to 31 as one number |
| `pin_to_gpio(position)`, `gpio_to_pin(pin)` | the same | Between header positions and GPIO numbers |
| `gpio_alt_name(pin, mode)` | the same | The datasheet name of a function, like "SDA1" |
| `gpio_reset_pull(pin)` | the same | The pull a pin has after a reset |
| `gpio_consumer(pin, name, size)` | | C only: the name of the kernel driver that holds a pin |

```python
led = Pin(GPIO_17, GPIO_OUT, value=0)       # the level is set before the pin becomes an output
led.on(); led.off(); led.toggle()
led.write(1)

button = Pin(GPIO_27, GPIO_IN, pull=PULL_UP)
button.read()
edge = button.wait(EDGE_FALLING, timeout=5, debounce=0.01)      # None after 5 s
```

```c
gpio_mode(GPIO_17, GPIO_OUT);
gpio_write(GPIO_17, 1);
```

`Pin(GPIO_14)` with no mode leaves the pin as it is. `on()`, `off()`,
`write()` and `read()` are made when the pin is made, with the register and
the bit of the pin in them: they are the fastest calls in Python.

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

| C | Python | What it does |
|---|---|---|
| `pwm_start(pin, hz, duty)` | `PWM(pin, hz, duty)` | Start a channel. `duty` is 0.0 to 1.0, `hz` is `PWM_MIN_HZ` to `PWM_MAX_HZ`. |
| `pwm_duty(pin, duty)` | `pwm.duty = 0.8` | Change the duty of a running channel |
| `pwm_start` again | `pwm.hz = 2000` | Another frequency. The duty stays. |
| `pwm_stop(pin)` | `pwm.close()` | Stop it. The pin becomes an input. |
| `servo_write(pin, degrees)` | `Servo(pin).angle = 90` | Turn a hobby servo to 0 to 180 degrees |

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

## Log

One line on stderr for each call, with the time, the level and the name of
the program. A service keeps these lines in its log (`dev service log NAME`).

```
2027-01-31 12:00:00.250 INFO  thermostat: relay on at 20.44 C
2027-01-31 12:00:07.012 WARN  thermostat: no reading from the sensor
```

| Call | What it does |
|---|---|
| `log_debug`, `log_info`, `log_warn`, `log_error` | Write a line. The message is a format with its values, as `printf` takes them. |
| `log_level(level)` | Write this level and over only: `LOG_LEVEL_DEBUG`, `LOG_LEVEL_INFO`, `LOG_LEVEL_WARN`, `LOG_LEVEL_ERROR`, `LOG_LEVEL_OFF` |

```python
log_info("%.1f cm", distance)
log_warn("no answer from the sensor at 0x%02x (%s)", addr, error)
```

At the start the level is info. `ORASPI_LOG=debug` (or `info`, `warn`,
`error`, `off`) in the environment sets it without a change of the program.
A line is written with one call of the kernel, so lines of several tasks
and programs do not mix. A log call never stops the program: a message
that cannot be made is written as it is, and in C a line that is too long
is cut. In C `errno` is the same after the call.

## The program: a safe end

`app_run` runs the main function of a program and makes its end safe,
however it ends.

```python
def main():
    relay = Pin(GPIO_17, GPIO_OUT)
    while True:
        ...

app_run(main)
```

```c
static int app(void)
{
    gpio_mode(GPIO_17, GPIO_OUT);
    while (app_running()) {
        ...
    }
    return 0;
}

int main(void)
{
    return app_run(app);
}
```

| The program ends by | What happens |
|---|---|
| The end of its main function | Status as returned |
| Ctrl-C, or a stop signal as `dev service stop` sends | Python: `finally` and `with` blocks run. C: a wait ends and `app_running()` returns 0, so the loop ends. A second signal ends a C program that does not look. |
| An error that nothing caught (Python) | One log line with the place, status 1 |
| A crash, like a bad pointer (C) | One log line with the signal, the address and the place in the code. The program still ends by that signal. |

In every case the tasks of the program are stopped first. Then its
hardware is given back: the pins that it made outputs are inputs again, its
PWM is off and its watchdog is stopped. So a motor or a relay does not stay
on behind a program that is gone. A pin that the program did not set is
not touched.

The line of a crash names the place in the program:

```
ERROR app: stopped by SIGSEGV at address 0x0, code 0x2593
$ addr2line -f -e app 0x2593
read_sensor
app.c:5
```

Build with `-g` for the file and the line. Two cases are left to other
guards, on purpose. A program that ends with no chance to do this (the
kernel ends it when the memory is full) is started again by its service.
A program that hangs is what the watchdog is for: `watchdog_start`, and the
board restarts when the feeding stops.

## Tasks: several things at once, some in real time

A task is a function that the library calls every period, in a thread of
its own, while the rest of the program goes on.

```c
static void control(void *arg)      /* every millisecond */
{
    ...
}

task_start("control", control, NULL, 1000, 80);
```

```python
Task(read_sensor, period_us=100000)                 # every 100 ms
Task(control, period_us=1000, priority=80)
```

| C | Python | What it does |
|---|---|---|
| `task_start(name, step, arg, period_us, priority)` | `Task(step, period_us, priority, name, args)` | Start a task. Returns its number (Python: the object). |
| `task_stats(task, &stats)` | `task.stats()` | `runs`, `missed`, `late_us_max`, `run_us_max` |
| `task_stop(task)` | `task.close()` | Stop after the step that runs now, and wait for it |

- The steps are on a fixed grid: the time that a step takes does not move
  the next ones. A step that takes longer than its period loses the periods
  that came in that time. They are counted in `missed`, so a loop that
  cannot keep its rate is seen, not guessed.
- `priority` 0 is a normal thread. 1 to `TASK_PRIORITY_MAX` (99) is a
  real-time priority: the task runs before every normal program of the
  board and before the tasks with a lower number. The program is then kept
  in memory, so a step does not wait for the SD card. This needs root.
- With a period of 0 the step is called once. Such a task holds its own
  loop.
- The kernel keeps 5% of the time for normal programs. So a real-time task
  that never waits slows the board down, but does not lock you out.
- Up to `TASK_MAX` (16) tasks at once. They end with the program, before
  the hardware is given back.
- In Python an error in a step ends the program, with the name of the task
  in the log. A task that is gone must not go unseen.

What to expect on this board. Linux here is not a hard real-time system:
no time is promised. The kernel of the image is built with full preemption
and high resolution timers. Measured on a Pi Zero W with a task in C at
1 kHz and priority 80, for 60 seconds each:

| | latest start of a step | lost periods |
|---|---|---|
| Board idle | 0.17 ms | none of 61 thousand |
| Processor and SD card busy with other programs | 0.74 ms | none of 61 thousand |

`examples/realtime_tasks.c` prints these numbers for your board. In all
runs of the tests the latest start stayed under 1 ms. Full preemption helps
most next to programs that make many system calls: 6% of the steps started
more than 0.1 ms late then, against 21% with voluntary preemption, the
usual setting. With the SD card busy it changes nothing: that delay comes
from the driver of the card.

In Python all tasks of a program share one interpreter, so a step waits
while another thread calculates. With a real-time task in the program, such
a thread hands the interpreter over after 0.1 ms. Measured with a task at
1 kHz and priority 80, for 10 seconds each: while the other threads waited,
no period was lost and the latest start was 0.64 ms. Next to a thread that
calculated all the time, the share of lost periods went from 0.1% to 13%
between runs, and a step started up to 11 ms late. So in Python let the
other threads wait (a sleep, a read), or give the task a period well over
those 11 ms. Write a loop that needs more in C.

Between tasks, share data under a lock (`pthread_mutex_t` in C,
`threading.Lock` in Python). A real-time task should not wait for a slower
one: `examples/realtime_tasks.c` shows a control loop that takes the last
value when the lock is held.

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
| A write: `gpio_write`, `Pin.on()` | 61 million a second | 217 thousand a second |
| A write with a value: `Pin.write(value)` | | 130 thousand a second |
| A read: `gpio_read`, `Pin.read()` | 20 million a second | 123 thousand a second |
| `import oraspi` | | 73 ms |

`pins bench` and `python3 -m oraspi bench` measure this on your board. They
change no pin. With a GPIO number (`pins bench 17`) the test runs on that
pin, which then becomes an output for the time of the test.

In C the GPIO calls are inline: a write is one store to a register. In
Python a call costs some microseconds on this processor, whatever it does.
So for a pulse or a protocol with exact timing, use `Pin.pulse` and
`Pin.pulse_in` (they run in C when `liboraspi.so` is there, as it is in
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
- A function of C has a form in Python: the same name, or a member of an
  object. The same test checks this, and that Python has no function for
  what an object does. One way to do each thing.
- In C, a name that a program should not use starts with `oraspi_`. In
  Python it starts with `_`.
- Add the registers a new part writes to the tests: `tests/test_oraspi.c`
  and `tests/test_oraspi.py` read them back from the file in the place of
  the chip.
