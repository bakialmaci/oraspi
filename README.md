# oraspi, pizero branch

**A minimal, fast Yocto Linux for the Raspberry Pi Zero W: Wi-Fi, SSH, A/B
updates over SSH with automatic rollback, and a development environment on the
board (gcc, Python, git). It builds in Docker.**

This branch holds only the base system. The language model, the assistant and
the other parts for the Raspberry Pi 3 B+ are on `main`.

## Quick start

You need Docker (about 100 GB of disk space, 4 GB of memory or more), an SSH
key and a 2.4 GHz Wi-Fi network: the Zero W has no 5 GHz radio.

```sh
./oraspi configure      # Wi-Fi and SSH key, saved in .env (never committed)
./oraspi build          # the first build takes hours, later ones minutes
./oraspi ssh            # log in as root@pizero.local
./oraspi dev            # the development environment on the board
```

Write `out/oraspi-raspberrypi0-wifi.wic.xz` to the SD card with
`scripts/flash.sh` (Linux) or Raspberry Pi Imager ("Use custom", no OS
customisation). Everything on the card is erased. The image holds the Wi-Fi key
hash and your SSH key: do not share it.

After a change, no card reader is needed:

```sh
./oraspi build
./oraspi ota              # --status shows the slots, --rollback goes back
```

The commands use `pizero.local`. Set `ORASPI_BOARD` for another name or address.

## The system

| Part | Choice |
|---|---|
| Base | Yocto 6.0 "wrynose" LTS and meta-raspberrypi, pinned in [layers.conf](layers.conf). Machine `raspberrypi0-wifi`, tuned for ARM1176JZF-S with hardware floating point. |
| Init | busybox init with mdev. No systemd, no udev. |
| Speed | `performance` CPU governor (always 1 GHz), LZ4 kernel, no splash, no boot delay, quiet kernel, 16 MB for the GPU, one device tree. The network starts in the background. |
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

1. `ota.sh` sends the update's file list. The board answers with the free slot
   and the boot files it already has.
2. `ota.sh` sends only the missing files, as one stream over SSH.
3. The board checks every file by SHA-256, writes the root file system to the
   free partition and the boot files to its folder, and reads everything back
   from the card. The slot is marked complete only after that.
4. The board sets the firmware's one-shot `tryboot` flag and restarts. For this
   one boot the firmware reads `tryboot.txt` (the new slot, with the hardware
   watchdog on) instead of `config.txt`.
5. On the new system, `oraspi-ota watch` keeps the watchdog fed. `ota.sh` logs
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
