# oraspi, pizero branch

**A minimal, fast Yocto Linux for the Raspberry Pi Zero W, made for embedded
and IoT projects: Wi-Fi, SSH, A/B updates over SSH with automatic rollback, a
settings menu that shows the board, and a hardware library in one file for C
and one file for Python. It builds in Docker.**

![The settings menu, with the board and its header](docs/img/menu.svg)

- **One command for each step.** `./oraspi build`, `flash`, `ota`, `ssh`,
  `dev` and `pins`. Your computer needs only Docker, a POSIX shell and OpenSSH.
- **A small system that starts fast.** busybox init, no systemd. The board
  answers on SSH about 5.5 s after a reset. The image file is 14 MB.
- **Updates that cannot lock you out.** Two systems on the card. A new one
  must prove itself, or the board goes back to the old one by itself.
- **Every setting in one menu.** Wi-Fi, SSH, the function of each header pin
  and the features, with the board drawn on the screen.
- **One library, two languages.** [oraspi.h](layers/meta-oraspi/recipes-core/oraspi-sdk/files/oraspi.h)
  and [oraspi.py](layers/meta-oraspi/recipes-core/oraspi-sdk/files/oraspi.py)
  have the same names: `GPIO_17`, `PIN_11`, `I2C_1`, `SPI_0_CS0`, `PWM_0`,
  and every register as the BCM2835 datasheet names it.
- **Programs that end safely.** A log with time and level, and `app_run`:
  after Ctrl-C, a stop signal, an error or a crash, the pins of the program
  are inputs again, its PWM is off and its watchdog is stopped.
- **Real-time tasks.** `task_start` calls a function every period with a
  real-time priority, on a kernel with full preemption, and counts every
  period that was lost.
- **Examples that are whole programs.** An OLED and an LCD display, pressure,
  motion, GPS, distance, humidity, analog inputs, a thermostat, a fan, a web
  API and MQTT: [one file each](layers/meta-oraspi/recipes-core/oraspi-sdk/files/examples/README.md),
  in `/work/examples` on the board.
- **Development on the board.** gcc, Python, pip and git in `dev`, and your
  programs run as services that are started again when they end.
- **Tested without a board.** The library runs on a PC against a file in the
  place of the chip, so your programs and the tests of this project do too.

This branch holds only the base system. The language model, the assistant and
the other parts for the Raspberry Pi 3 B+ are on `main`.

## Quick start

You need Docker (about 100 GB of disk space, 4 GB of memory or more) and a
2.4 GHz Wi-Fi network: the Zero W has no 5 GHz radio. It works the same on
Linux, macOS, WSL 2 and Windows (there: `oraspi.cmd`, with Git for Windows).

```sh
./oraspi build          # the first build takes hours, later ones minutes
```

The first time, `build` opens the settings menu. It fills in the Wi-Fi network
your computer is on and its SSH key (it makes one if there is none), so you
only type the Wi-Fi password and press `s`.

Put the SD card in the reader of your computer and write the image, once:

```sh
./oraspi flash          # asks which card if there are several, then erases it
```

It works on Linux, macOS and Windows. Only SD cards and USB drives are offered,
never the disk of the computer. The image, the update file (`out/*.ota`) and
the card hold the Wi-Fi key hash and your SSH key: do not share them. Raspberry Pi Imager works too ("Use custom", no OS
customisation, the file `out/oraspi-raspberrypi0-wifi.wic.xz`).

From then on no card reader is needed:

```sh
./oraspi ota            # builds if something changed, then updates the board
./oraspi ssh            # log in as root
./oraspi dev            # the development environment on the board
./oraspi pins           # the header of the running board
```

These commands find the board on the local network by themselves and remember
it. If several boards answer, you choose one with the arrow keys.
`./oraspi board` searches again. `ORASPI_BOARD=ADDRESS` skips the search.
`./oraspi ota --status` shows the systems on the board, `--rollback` goes back.

The commands share one SSH connection for a minute, so the second command
does not log in again: `./oraspi ssh true` takes 0.36 s the first time and
0.04 s after that. `./oraspi help` lists every command.

`./oraspi format` makes the project folder as it is on GitHub again, for a new
start: it removes `.env`, the builds and every local change, after you type
`yes`. With `--all` it also removes the build container and its data.

Everything is built in the container. The base image, the Yocto layers and
every source are pinned, so each computer makes the same system.

## The settings menu

`./oraspi menu` opens the menu at any time. Every setting of the image is
here, and it is saved in `.env` (never committed). Passwords are never shown.
A password for root is optional: with it, other computers can log in over SSH
too.

- Arrow keys move, Enter changes a setting, `p` opens the pins, `s` saves and
  leaves, `q` leaves. The keys are always on the last line of the screen.
- A wrong value is marked at once, with the reason. `s` jumps to it.
- In a window of 36 lines or more the board is drawn above the settings. A
  smaller window shows the settings alone.
- `NO_COLOR=1` turns the colours off, and `ORASPI_ASCII=1` draws with plain
  characters, for a terminal without UTF-8.

`p`, or Enter on the "Pins" row, opens the 40 pin header. When the board is
on the screen, the Up key from the first row goes to it too. Move over the
pins with the arrow keys and press Space to give a pin its next function.
The pins of a bus change together. `s` saves from here as well, and `b`
goes back to the settings.

![The pin view of the menu](docs/img/menu-pins.svg)

For each pin the view shows the header position, the GPIO number, what the
pin can be, its pull at reset, and its six alternate functions from the
datasheet. See [Pins and features](#pins-and-features) for what each
function gives you.

## The oraspi library

Every program for the board uses the same short names, in C and in Python.
The library is two files, and each one is complete by itself:

| File | Language | How a program gets it |
|---|---|---|
| [oraspi.h](layers/meta-oraspi/recipes-core/oraspi-sdk/files/oraspi.h) | C and C++ | `#include <oraspi.h>`, link with `-loraspi`. Or with no library: `#define ORASPI_IMPLEMENTATION` before the include in one file. |
| [oraspi.py](layers/meta-oraspi/recipes-core/oraspi-sdk/files/oraspi.py) | Python | `from oraspi import *`. Pure Python: nothing to build. |

Both are in `dev` with nothing to install. GPIO, PWM and the microsecond
clock use the registers of the chip. I2C, SPI, the serial port, edge events
and the watchdog use the Linux drivers. What a function does in C, an object
does in Python: there is one way to do each thing.

```python
from oraspi import *

led = Pin(GPIO_17, GPIO_OUT)
led.on()

button = Pin(PIN_13, GPIO_IN, pull=PULL_UP)
button.wait(EDGE_FALLING, debounce=0.01)    # sleeps until the button is pressed

I2C(I2C_1).scan()                           # addresses that answer
I2C(I2C_1).read_reg(0x48, 0x00, 2)
SPI(SPI_0_CS0, hz=1000000).transfer(b"\x9f\x00\x00")
PWM(PWM_0, hz=1000, duty=0.25)
Servo(PWM_0).angle = 90
UART(UART_1, 115200).write(b"hello")
board_temperature()
```

```c
#include <oraspi.h>

int main(void)
{
    if (oraspi_init() < 0)
        return 1;
    gpio_mode(GPIO_17, GPIO_OUT);
    gpio_write(GPIO_17, 1);

    int bus = i2c_open(I2C_1);
    uint8_t value;
    i2c_read_reg(bus, 0x48, 0x00, &value, 1);
    return 0;
}
```

A program that runs for long has a log, tasks, and an end that leaves the
hardware safe:

```python
from oraspi import *

def sample():
    log_info("the chip is at %.1f C", board_temperature())

def main():
    led = Pin(GPIO_17, GPIO_OUT)
    Task(sample, period_us=5000000)             # every 5 s, next to the loop below
    while True:
        led.toggle()
        delay_ms(500)

app_run(main)       # Ctrl-C, a stop signal or an error: the pin is an input again
```

In C the same parts are `log_info`, `task_start`, `app_run` and
`app_running`. A crash of a C program writes one line with the place in the
code, and still gives the pins back.

```sh
./oraspi dev gcc -O2 app.c -loraspi -o app
./oraspi dev python3 app.py
```

The names:

| Names | What they are |
|---|---|
| `GPIO_0` to `GPIO_27` | The GPIO (BCM) numbers of the header. Functions take these. |
| `PIN_3` to `PIN_40` | The GPIO number at a position of the header: `PIN_11` is `GPIO_17`. |
| `I2C_1`, `SPI_0_CS0`, `SPI_0_CS1`, `UART_1` | The buses, to open them. `I2C_1_SDA`, `SPI_0_MOSI`, `UART_1_TX` and the like are their pins. |
| `PWM_0`, `PWM_0_ALT`, `PWM_1`, `PWM_1_ALT` | The four pins with hardware PWM: GPIO 18, 12, 19 and 13. |
| `GPIO_LED_ACT`, `GPIO_WL_ON`, `GPIO_BT_ON`, `GPIO_HDMI_HPD` | Pins of the board that are not on the header. |
| `GPFSEL0`, `GPSET0`, `GPLEV0`, `PWM_CTL`, `CM_PWMCTL`, `ST_CLO` ... | The registers and their bits, as the BCM2835 datasheet names them. |

[docs/sdk.md](docs/sdk.md) describes every function. [docs/pinout.md](docs/pinout.md)
has the header with all alternate functions.

Measured on the board:

| | C | Python |
|---|---|---|
| GPIO write | 61 million a second | 217 thousand a second with `Pin.on()`, 130 thousand with `Pin.write(value)` |
| GPIO read | 20 million a second | 123 thousand a second with `Pin.read()` |
| A real-time task at 1 kHz for a minute, processor and SD card busy | No period lost. The latest start of a step: 0.74 ms. | No period lost while the other threads of the program wait. More in [docs/sdk.md](docs/sdk.md). |
| Start | `pins` is a 42 kB program | `import oraspi` takes 73 ms |

Use C where every microsecond counts. In Python, `Pin.pulse` and
`Pin.pulse_in` time a pulse in C, and `Pin.wait` sleeps until an edge comes,
so a waiting program uses no CPU. PWM comes from the hardware: it stays exact
while your program does other work. One SPI transfer can be 65536 bytes.

### Examples

Type `dev` on the board and you are in `/work`, with the examples in
`/work/examples`:

```sh
./oraspi dev python3 examples/display_ssd1306.py    # from the PC
dev python3 examples/gps_nmea.py                    # on the board
```

Each one is a whole program in one file, with the wiring at its top: the
driver of the chip, the checks of what comes from outside, the log, and a
clean end. [The list](layers/meta-oraspi/recipes-core/oraspi-sdk/files/examples/README.md)
says what each one shows. A file that you change or remove in
`/work/examples` stays as you left it when the board gets an update.

### The pins tool

`pins` shows the header of the running board: the function and the level of
each pin, read from the chip. It is in the main system, so it works before
the development environment is there.

![The pins tool](docs/img/pins.svg)

```sh
./oraspi pins                 # the board (the picture above, made on a PC)
./oraspi pins watch           # the same, live
./oraspi pins list            # one line for each pin, with the driver that holds it
./oraspi pins set 17 1        # also: get, mode, pull, pwm, servo
./oraspi pins i2c             # the addresses that answer on the I2C bus
./oraspi pins info            # serial number, temperature, power
./oraspi pins bench           # the speed of the GPIO calls
```

A pin is a GPIO number like `17`, or a header position like `p11`.

### On a PC, without a board

With `ORASPI_MEM=FILE` in the environment, the file takes the place of the
chip. The registers are then plain memory, so a program, and what it wrote to
the registers, can be checked on a PC:

```sh
ORASPI_MEM=/tmp/chip python3 app.py     # the same works for a C program
```

Without that variable the library touches memory only on a Raspberry Pi.

## The system

| Part | Choice |
|---|---|
| Base | Yocto 6.0 "wrynose" LTS and meta-raspberrypi, pinned in [layers.conf](layers.conf). Machine `raspberrypi0-wifi`, tuned for ARM1176JZF-S with hardware floating point. |
| Init | busybox init with mdev. No systemd, no udev. |
| Speed | The SSH server and Wi-Fi start first: the board answers about 5.5 s after a reset (2.6 s of that is the Raspberry Pi firmware). `performance` CPU governor (always 1 GHz), LZ4 kernel without tracing, no splash, no boot delay, quiet kernel, 16 MB for the GPU, one device tree. The last Wi-Fi channel is tried first, and the board takes the address of its last DHCP lease at once, while DHCP goes on. |
| Real time | A kernel with full preemption and high resolution timers. A task in C with a real-time priority at 1 kHz lost no period in the tests and started less than 1 ms late, also with the processor and the SD card busy (numbers in [docs/sdk.md](docs/sdk.md)). This is Linux, not a hard real-time system. |
| Pins and buses | GPIO, hardware PWM, I2C, SPI, UART, 1-Wire, Bluetooth and USB, chosen in `./oraspi menu`. Their drivers load after SSH is up, so they do not make the board reachable later. |
| Network | wpa_supplicant, DHCP (udhcpc), IPv6, ntpd. Wi-Fi power save is off, so SSH reacts at once. `oraspi-names` answers for `pizero.local`. |
| SSH | dropbear. Key login only, or also the password of root when `ORASPI_ROOT_PASSWORD` is set in `.env`. |
| Commands | busybox (the usual Linux commands, with `ifconfig`, `route`, `arp`, `arping`), `curl`, `iw`, `wpa_cli`, `ssh`, `scp`, `pins` |
| Storage | Two root file systems (slot a and b), 256 MB each. `/boot` is read-only. Logs and `/tmp` are in RAM. `/data` takes the rest of the card and is kept by updates. |
| Development | `dev`: Alpine Linux in `/data` with gcc, g++, make, python3, pip, git, nano, tcpdump and the oraspi library. Your programs can run as services. |
| Console | GPIO 14/15, 115200 baud. `root` has no password there (only for someone with the board in hand), unless `ORASPI_ROOT_PASSWORD` is set. |

To add a package, append it to `IMAGE_INSTALL` in
`layers/meta-oraspi/recipes-core/images/oraspi-image.bb`. `./oraspi shell`
opens a shell with `bitbake` and `devtool`. A recipe of your own gets the
library with `DEPENDS = "oraspi-sdk"`: then `#include <oraspi.h>` and link
with `-loraspi`.

## Pins and features

The numbers next to the pins are header positions. `GPIO17` is the GPIO (BCM)
number, the one the library uses. WiringPi numbers are not used.

| Function | Pins | What you get | Cost when on |
|---|---|---|---|
| I2C | GPIO2, 3 | `/dev/i2c-1` | 24 kB of memory |
| SPI | GPIO9, 10, 11, and GPIO8, 7 as chip selects | `/dev/spidev0.0` and `0.1`. A chip select you set free is a normal pin again. | 36 kB |
| console | GPIO14, 15 | Login and kernel messages, 115200 baud | none |
| UART | GPIO14, 15 | `/dev/ttyS0` for your own use, no login on it | none |
| 1-Wire | any one pin | DS18B20 temperature sensors | 64 kB |
| free | any | An input until your program uses it. Hardware PWM works on GPIO12, 13, 18 and 19 with no setting. | none |
| in pull-up, in pull-down, out low, out high | any | The firmware sets the pin about one second after power-on, before Linux starts. | none |
| bluetooth | (no pin) | Bluetooth and BLE (`hci0`), with BlueZ in `dev` | 644 kB |
| usb | (USB port) | Plugged into a PC: a serial port with a login. With an OTG adapter: USB sticks, keyboards and USB serial adapters. | 284 kB |

The costs were measured on the board. A function that is off costs nothing:
its driver is in the image but not loaded. The drivers load in the background
after the SSH server is up, in 0.1 s each (USB 0.9 s, Bluetooth 1 s). With
everything on, the board still answers 5.5 s after a reset.

Changing a setting does not build the kernel again: `./oraspi ota` takes
about a minute. Without the console function there is no rescue login on the
serial pins. With SSH off, `ota`, `ssh`, `dev` and `pins` do not work: the
board is then reached on the serial console only, and a new image needs
`flash`.

Not there: sound, and the camera. Both need the full Raspberry Pi firmware
with GPU memory, which this image leaves out to save memory and boot time.

## Services

A service is a program of yours that starts at every boot and is started again
when it stops. It runs in `/work` like `dev CMD`:

```sh
dev service add blink python3 blink.py
dev service                       # list
dev service log blink -f          # follow its output
dev service stop blink            # also: start, restart, remove
```

Services are kept in `/data/services`, so updates keep them.

A service that ends is started again after 2 s. While it keeps ending
early, the wait doubles up to a minute, and each end is a line in its log
with the status. The log is 1 MiB at most, with the 1 MiB before it in
`log.old`: a service cannot fill the card. `dev service stop` sends a stop
signal first, so a program in `app_run` gives its pins back.

## What keeps the board running

| Case | What happens |
|---|---|
| Your program crashes or ends with an error | Its pins are given back (`app_run`), and its service starts it again |
| Your program hangs | With `watchdog_start` in it, the board restarts when the feeding stops |
| The memory is full | The kernel is told to end a service first, then a program started with `dev`, before a part of the system |
| The kernel stops with a panic | The board restarts after 5 s |
| An update does not start, or cannot be reached | The board goes back to the system before it (see below) |
| The power is cut | `/boot` is read-only and the logs are in RAM. An update is written to the other system, never to the one that runs. |

## Development on the board

The main system stays small. The tools are in an Alpine Linux system in
`/data/alpine`, and `dev` runs a command in it:

```sh
./oraspi dev                      # a shell in /work
./oraspi dev gcc -o hello hello.c
./oraspi dev python3 app.py
./oraspi dev tcpdump -i wlan0
```

On the board the command is `dev`, from any folder: it always leads to
`/work`. In the environment it does the same. On the PC, a link to `oraspi`
in a folder of your `PATH` (`ln -s "$PWD/oraspi" ~/.local/bin/oraspi`) makes
`oraspi dev` work from any folder too. `/work` in the environment is `/data/work`
on the main system. The Python virtual environment `/work/env` is active, so
`python3` and `pip` use it. `apk add NAME` installs one more package by hand.
Starting a command costs little: `dev` itself adds about 0.04 s on the board.

The Alpine release and the lists of apk and pip packages are in
[oraspi-dev.conf](layers/meta-oraspi/recipes-core/oraspi-dev/files/oraspi-dev.conf).
The features add their tools: `i2c-tools`, `bluez` and `usbutils`.
The board makes the environment in the background at boot, when it has a
network. That takes several minutes the first time. After a change of the
lists, build and send the update: the board installs what is new at the next
boot. `dev status` shows the state, `/run/oraspi-dev.log` the last setup, and
`dev reset` makes the environment again. The setup also builds the oraspi
library, which takes about half a minute on the board.

A new card has no `/data`. The first boot makes partition 4 over the free space
of the card and an ext4 file system on it. A `/data` that is there already is
kept. Flashing the card again removes partition 4 from the table, but the next
boot finds the file system by its label (`data`) and keeps it. So before you
give a card away, erase all of it, not only the first part.

## How updates work

```
SD card
  p1  /boot (FAT, read-only)   firmware, config.txt, tryboot.txt during a trial
        slot-a/                kernel, device trees, cmdline.txt of slot a
        slot-b/                kernel, device trees, cmdline.txt of slot b
  p2  root file system of slot a (ext4)
  p3  root file system of slot b (ext4)
  p4  /data (ext4)             development environment, your files
```

`os_prefix` in `config.txt` tells the firmware which slot to start. An update
goes like this:

1. `./oraspi ota` sends the update's file list. The board answers with the free slot
   and the boot files it already has.
2. `./oraspi ota` sends only the missing files, as one stream over SSH.
3. The board checks every file by SHA-256, writes the root file system to the
   free partition and the boot files to its folder, and reads everything back
   from the card. The slot is marked complete only after that.
4. The board sets the firmware's one-shot `tryboot` flag and restarts. For this
   one boot the firmware reads `tryboot.txt` (the new slot, with the hardware
   watchdog on) instead of `config.txt`.
5. On the new system, `oraspi-ota watch` keeps the watchdog fed. `./oraspi ota` logs
   in and runs `oraspi-ota commit`, which makes the new slot the default in
   `config.txt`.
6. If there is no commit within 120 s, the board restarts. If the kernel or the
   system hangs, the watchdog resets the board. Either way the firmware reads
   `config.txt` again and starts the previous system. A power cut during the
   trial does the same.

On the board, updates need only a busybox shell script (`oraspi-ota`) and a
small C program that sets the `tryboot` flag. No other package is installed.

An update replaces the whole root file system. Only the SSH host keys are
copied over. Keep your own files in `/data`.

## Tests

```sh
tests/run.sh
```

The tests run on a PC in under a minute, with no board and no Docker. They
need gcc and python3. They build `oraspi.h` as C99, C11 and C++17 with
warnings as errors, check every register that the C and the Python library
write (against a file in the place of the chip), check that both files hold
the same names and tables, and that a program ends with its pins given back
after a stop signal, an error and a crash. They run the examples against the
values of the datasheets, with objects of the test in the place of the bus,
the sensor, the display and the MQTT broker. And they drive the settings
menu through a terminal of its own, with a `.env` of the test, in each of
dash, bash and the busybox shell that the computer has.

## License

[MIT](LICENSE)
