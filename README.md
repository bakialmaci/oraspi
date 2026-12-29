# oraspi, pizero branch

**A minimal, fast Yocto Linux for the Raspberry Pi Zero W: Wi-Fi, SSH, A/B
updates over SSH with automatic rollback, and a development environment on the
board (gcc, Python, git) with a library for the pins and buses in C and
Python. It builds in Docker.**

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
only type the Wi-Fi password and press `s`. `./oraspi menu` opens it again at
any time:

```
  Wi-Fi name       MyNetwork
> Wi-Fi password   set
  Wi-Fi country    NL
  SSH              on
  SSH key          ssh-ed25519 you@computer
  Root password    not set
  Pins             I2C SPI console
  bluetooth        on
  usb              on
```

Every setting of the image is here, and it is saved in `.env` (never
committed). Passwords are never shown. A password for root is optional: with
it, other computers can log in over SSH too. See [Pins and features](#pins-and-features).

Put the SD card in the reader of your computer and write the image, once:

```sh
./oraspi flash          # asks which card if there are several, then erases it
```

It works on Linux, macOS and Windows. Only SD cards and USB drives are offered,
never the disk of the computer. The image holds the Wi-Fi key hash and your SSH
key: do not share it. Raspberry Pi Imager works too ("Use custom", no OS
customisation, the file `out/oraspi-raspberrypi0-wifi.wic.xz`).

From then on no card reader is needed:

```sh
./oraspi ota            # builds if something changed, then updates the board
./oraspi ssh            # log in as root
./oraspi dev            # the development environment on the board
```

These commands find the board on the local network by themselves and remember
it. If several boards answer, you choose one with the arrow keys.
`./oraspi board` searches again. `ORASPI_BOARD=ADDRESS` skips the search.
`./oraspi ota --status` shows the systems on the board, `--rollback` goes back.

`./oraspi format` makes the project folder as it is on GitHub again, for a new
start: it removes `.env`, the builds and every local change, after you type
`yes`. With `--all` it also removes the build container and its data.

Everything is built in the container. The base image, the Yocto layers and
every source are pinned, so each computer makes the same system. Your computer
needs only Docker, a POSIX shell and OpenSSH.

## The system

| Part | Choice |
|---|---|
| Base | Yocto 6.0 "wrynose" LTS and meta-raspberrypi, pinned in [layers.conf](layers.conf). Machine `raspberrypi0-wifi`, tuned for ARM1176JZF-S with hardware floating point. |
| Init | busybox init with mdev. No systemd, no udev. |
| Speed | The SSH server and Wi-Fi start first: the board answers about 5.5 s after a reset (2.6 s of that is the Raspberry Pi firmware). `performance` CPU governor (always 1 GHz), LZ4 kernel without tracing, no splash, no boot delay, quiet kernel, 16 MB for the GPU, one device tree. The last Wi-Fi channel is tried first, and the board takes the address of its last DHCP lease at once, while DHCP goes on. |
| Pins and buses | GPIO, hardware PWM, I2C, SPI, UART, 1-Wire, Bluetooth and USB, chosen in `./oraspi menu`. Their drivers load after SSH is up, so they do not make the board reachable later. |
| Network | wpa_supplicant, DHCP (udhcpc), IPv6, ntpd. Wi-Fi power save is off, so SSH reacts at once. `oraspi-names` answers for `pizero.local`. |
| SSH | dropbear. Key login only, or also the password of root when `ORASPI_ROOT_PASSWORD` is set in `.env`. |
| Commands | busybox (the usual Linux commands, with `ifconfig`, `route`, `arp`, `arping`), `curl`, `iw`, `wpa_cli`, `ssh`, `scp` |
| Storage | Two root file systems (slot a and b), 256 MB each. `/boot` is read-only. Logs and `/tmp` are in RAM. `/data` takes the rest of the card and is kept by updates. |
| Development | `dev`: Alpine Linux in `/data` with gcc, g++, make, python3, pip, git, nano, tcpdump and the `pizero` library. Your programs can run as services. |
| Console | GPIO 14/15, 115200 baud. `root` has no password there (only for someone with the board in hand), unless `ORASPI_ROOT_PASSWORD` is set. |

To add a package, append it to `IMAGE_INSTALL` in
`layers/meta-oraspi/recipes-core/images/oraspi-image.bb`. `./oraspi shell`
opens a shell with `bitbake` and `devtool`.

## Pins and features

"Pins" in `./oraspi menu` shows the 40 pin header. Move with the arrow keys
and press Space to change the function of a pin:

```
       I2C SDA  GPIO2   3 | 4          5 V
       I2C SCL  GPIO3   5 | 6          ground
        1-Wire  GPIO4   7 | 8  GPIO14  console TX
        ground          9 | 10 GPIO15  console RX
          free  GPIO17 11 | 12 GPIO18  out, high
```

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
serial pins. With SSH off, `ota`, `ssh` and `dev` do not work: the board is
then reached on the serial console only, and a new image needs `flash`.

Not there: sound, and the camera. Both need the full Raspberry Pi firmware
with GPU memory, which this image leaves out to save memory and boot time.

## The pizero library

`dev` has a library for the pins and buses, for Python and for C, with nothing
to install. GPIO, PWM and the microsecond clock use the registers of the chip.
I2C, SPI, the serial port and edge events use the Linux drivers.

```python
import pizero as pz

led = pz.Pin(17, pz.OUT)
led.on()

button = pz.Pin(27, pz.IN, pull=pz.PULL_UP)
button.wait(pz.FALLING, debounce=0.01)      # sleeps until the button is pressed

pz.I2C().scan()                             # addresses that answer
pz.I2C().read_reg(0x48, 0x00, 2)
pz.SPI(0, 0, hz=1000000).transfer(b"\x9f\x00\x00")
pz.PWM(18, hz=1000, duty=0.25)
pz.Servo(18).angle = 90
pz.UART("/dev/ttyS0", 115200).write(b"hello")
pz.temperature()
```

```c
#include <pizero.h>

int main(void)
{
    if (pz_init() < 0)
        return 1;
    pz_gpio_mode(17, PZ_OUT);
    pz_gpio_write(17, 1);
    return 0;
}
```

```sh
./oraspi dev gcc -O2 app.c -lpizero -o app
./oraspi dev pz pins              # the header: function and level of each pin
./oraspi dev pz set 17 1
./oraspi dev pz i2c               # scan the I2C bus
./oraspi dev pz bench
```

Examples are in `/work/examples` on the board. The sources, with every
function described, are in
[pizero.h](layers/meta-oraspi/recipes-core/oraspi-dev/files/pizero/pizero.h)
and
[pizero.py](layers/meta-oraspi/recipes-core/oraspi-dev/files/pizero/pizero.py).

Measured on the board:

| | C | Python |
|---|---|---|
| GPIO write | 61 million a second | 198 thousand a second (`pz.gpio_write`) |
| GPIO read | 21 million a second | 162 thousand a second |
| Memory of a program | 10 kB file, linked to the library | 8 MB, most of it Python itself |

Use C where every microsecond counts. In Python, `pz.gpio_pulse` and
`pz.gpio_pulse_in` time a pulse in C, and `Pin.wait` sleeps until an edge
comes, so a waiting program uses no CPU. PWM comes from the hardware: it stays
exact while your program does other work. One SPI transfer can be 65536 bytes.

## Services

A service is a program of yours that starts at every boot and is started again
when it stops. It runs in `/work` like `dev CMD`:

```sh
dev service add blink python3 examples/blink.py
dev service                       # list
dev service log blink -f          # follow its output
dev service stop blink            # also: start, restart, remove
```

Services are kept in `/data/services`, so updates keep them.

## Development on the board

The main system stays small. The tools are in an Alpine Linux system in
`/data/alpine`, and `dev` runs a command in it:

```sh
./oraspi dev                      # a shell in /work
./oraspi dev gcc -o hello hello.c
./oraspi dev python3 app.py
./oraspi dev tcpdump -i wlan0
```

On the board the command is `dev`. `/work` in the environment is `/data/work`
on the main system. The Python virtual environment `/work/env` is active, so
`python3` and `pip` use it. `apk add NAME` installs one more package by hand.

The Alpine release and the lists of apk and pip packages are in
[oraspi-dev.conf](layers/meta-oraspi/recipes-core/oraspi-dev/files/oraspi-dev.conf).
The features add their tools: `i2c-tools`, `bluez` and `usbutils`.
The board makes the environment in the background at boot, when it has a
network. That takes several minutes the first time. After a change of the
lists, build and send the update: the board installs what is new at the next
boot. `dev status` shows the state, `/run/oraspi-dev.log` the last setup, and
`dev reset` makes the environment again.

A new card has no `/data`. The first boot makes partition 4 over the free space
of the card and an ext4 file system on it. A `/data` that is there already is
kept. Flashing the card again removes partition 4 from the table, but the next
boot finds the file system by its label (`data`) and keeps it.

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

## License

[MIT](LICENSE)
