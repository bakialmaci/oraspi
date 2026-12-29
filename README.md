# oraspi, pizero branch

**A minimal, fast Yocto Linux for the Raspberry Pi Zero W: Wi-Fi, SSH, A/B
updates over SSH with automatic rollback, and a development environment on the
board (gcc, Python, git). It builds in Docker.**

This branch holds only the base system. The language model, the assistant and
the other parts for the Raspberry Pi 3 B+ are on `main`.

## Quick start

You need Docker (about 100 GB of disk space, 4 GB of memory or more) and a
2.4 GHz Wi-Fi network: the Zero W has no 5 GHz radio. It works the same on
Linux, macOS, WSL 2 and Windows (there: `oraspi.cmd`, with Git for Windows).

```sh
./oraspi build          # the first build takes hours, later ones minutes
```

The first time, `build` asks for the Wi-Fi name and passphrase and saves them
in `.env` (never committed). It takes the SSH key of your computer, and makes
one if there is none. A password for root is optional: with it, other computers
can log in over SSH too.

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
| USB | Off: the host driver takes 0.9 s of every boot. To use the USB port, remove `CONFIG_USB_DWCOTG` from `fast.cfg`. |
| Network | wpa_supplicant, DHCP (udhcpc), IPv6, ntpd. Wi-Fi power save is off, so SSH reacts at once. `oraspi-names` answers for `pizero.local`. |
| SSH | dropbear. Key login only, or also the password of root when `ORASPI_ROOT_PASSWORD` is set in `.env`. |
| Commands | busybox (the usual Linux commands, with `ifconfig`, `route`, `arp`, `arping`), `curl`, `iw`, `wpa_cli`, `ssh`, `scp` |
| Storage | Two root file systems (slot a and b), 256 MB each. `/boot` is read-only. Logs and `/tmp` are in RAM. `/data` takes the rest of the card and is kept by updates. |
| Development | `dev`: Alpine Linux in `/data` with gcc, g++, make, python3, pip, git, nano and tcpdump. |
| Console | GPIO 14/15, 115200 baud. `root` has no password there (only for someone with the board in hand), unless `ORASPI_ROOT_PASSWORD` is set. |

To add a package, append it to `IMAGE_INSTALL` in
`layers/meta-oraspi/recipes-core/images/oraspi-image.bb`. `./oraspi shell`
opens a shell with `bitbake` and `devtool`.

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
