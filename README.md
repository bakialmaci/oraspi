# oraspi

A minimal Yocto Linux for the Raspberry Pi 3 B+. It boots fast, joins your
Wi-Fi and accepts SSH. Nothing else is installed, so every part of the system
is known and under control.

- Base: Yocto 6.0 "wrynose" LTS (yocto-6.0.5) and meta-raspberrypi, pinned in
  [layers.conf](layers.conf).
- Build: fully in Docker. Works the same on Linux, macOS and Windows.

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) (Docker Engine on Linux,
Docker Desktop on macOS and Windows), about 100 GB of free disk space for
Docker, and at least 8 GB of memory for Docker.

| Step | Linux, macOS | Windows | Runs in |
|---|---|---|---|
| 1. Settings | `./oraspi configure` | `.\oraspi.cmd configure` | Docker |
| 2. Build | `./oraspi build` | `.\oraspi.cmd build` | Docker |
| 3. Flash | `scripts/flash.sh /dev/sdX` (Linux) or Raspberry Pi Imager (macOS) | Raspberry Pi Imager | Host |
| 4. Connect | `ssh root@<address>` | `ssh root@<address>` | Host |
| 5. Update | `scripts/ota.sh <address>` | `scripts/ota.sh <address>` in Git Bash or WSL | Host |

`oraspi` (Linux, macOS) and `oraspi.cmd` (Windows, Command Prompt or
PowerShell) are thin wrappers. They build the container image when it changed,
then run the command in it. Run `./oraspi help` for all commands. The examples
below use the Linux and macOS form.

### 1. Settings

`./oraspi configure` asks for:

- Wi-Fi name and passphrase. The passphrase is hidden while you type.
- Wi-Fi country code, for example `NL` or `DE`.
- Your SSH public key. Show it with `cat ~/.ssh/id_ed25519.pub`. On Windows use
  `type %USERPROFILE%\.ssh\id_ed25519.pub` in Command Prompt, or
  `type ~\.ssh\id_ed25519.pub` in PowerShell. If you have none, create one
  with `ssh-keygen -t ed25519`.

The answers are saved in `.env` in the project folder. Git ignores this file.
You can also copy [.env.example](.env.example) to `.env` and fill it in.

### 2. Build

`./oraspi build` fetches the pinned layers and builds the image. The first build
takes one to a few hours, depending on the machine. Later builds take minutes,
because downloads, the shared state cache and the kernel's compiler cache
(ccache) are kept in the Docker volume `oraspi-work`. Git sources are fetched
at the pinned commit only, not with their whole history.

The results are in `out/`: the SD card image `oraspi-raspberrypi3-64.wic.xz`
(and a `.wic.bmap` file), and the update file `oraspi-raspberrypi3-64.ota` for
step 5. Both contain your Wi-Fi key hash and SSH key. Do not share them.

### 3. Flash

Writing to an SD card is done on the host, because Docker on macOS and Windows
cannot reach the card. The card needs at least 1 GB.

- Linux: `scripts/flash.sh` with no argument lists the removable disks. Then
  `scripts/flash.sh /dev/sdX`. It refuses system disks and partitions, checks
  the image, and asks you to type the device name again before it writes. It
  uses `bmaptool` when installed, otherwise `dd`. To write an image from another
  place, give its path: `scripts/flash.sh /dev/sdX path/to/image.wic.xz` (an
  unpacked `.wic` works too).
- macOS and Windows: [Raspberry Pi Imager](https://www.raspberrypi.com/software/).
  Choose "Use custom", select the `.wic.xz` file, choose the card, and answer
  "No" when it offers OS customisation.

### 4. Connect

When the Pi gets an address it prints it on the serial console, for example
`oraspi: wlan0 192.168.1.23`. Without a serial cable, look for the host name
`oraspi` in your router's DHCP list.

```
ssh root@192.168.1.23
```

### 5. Update over SSH

After a new build, send it to the running board:

```
scripts/ota.sh 192.168.1.23
```

The board keeps two systems, in slot a and slot b. The update is written to the
slot that is not running. Every file is checked (SHA-256) when it arrives and
read back from the card after it is written. Then the board restarts into the
new system once, as a trial. The new system becomes the default only when
`ota.sh` can log in to it. If the kernel does not start, the system hangs, the
network does not come up or the login fails, the board restarts into the
previous system by itself, within about two minutes. Until the new system is
confirmed, any reset or power cut also brings back the previous system.

- `scripts/ota.sh <address> --status` shows the system in each slot.
- `scripts/ota.sh <address> --rollback` goes back to the system in the other
  slot, with the same trial and check.
- Boot files that are already on the board, for example an unchanged kernel,
  are not sent again. Over Wi-Fi an update with an unchanged kernel takes about
  40 s, from the start to the confirmed new system.
- The SSH host key stays the same, so `ssh` does not warn after an update.
- If an update stops halfway, for example when the network drops, the running
  system is not touched. Run `ota.sh` again.
- To send another update file, give its path: `scripts/ota.sh <address> file.ota`.
- If your key is not the default one, set the ssh options in
  `ORASPI_SSH_OPTS`, for example `ORASPI_SSH_OPTS="-i $HOME/.ssh/oraspi"`.

An update does not change the boot firmware (`bootcode.bin`, `start*.elf`) or
the partition layout. To change those, flash the card. A board flashed with an
image from before update support needs to be flashed once.

How it works: `/boot` holds the firmware, `config.txt` and one folder per slot
(`slot-a/`, `slot-b/`) with the kernel, the device trees and `cmdline.txt`.
Partitions 2 and 3 hold the root file systems. `os_prefix` in `config.txt`
selects the slot. For the trial, the board sets the firmware's one-shot
`tryboot` flag: for one boot the firmware reads `tryboot.txt` (the new slot,
with the hardware watchdog on) instead of `config.txt`. The board side is a
busybox shell script, `oraspi-ota`, and a small C program that sets the flag.
No other package is installed for updates.

## The system

| Part | Choice |
|---|---|
| Init | busybox init with mdev. No udev, no systemd. |
| Network | `oraspi-network` starts Wi-Fi (wpa_supplicant) and Ethernet in the background. IPv4 address by DHCP (udhcpc), IPv6 addresses from router advertisements. Time sync (ntpd) starts once there is an address, because HTTPS needs a correct clock and the Pi has no RTC. |
| SSH | dropbear, key login only. Host keys are created on the first connection. |
| Tools | busybox (`ping`, `traceroute`, `nslookup`, `ip`, `netstat`, `wget`), `curl`, `wpa_cli`, `ssh`, `scp` |
| Boot | No U-Boot, no splash, `boot_delay=0`, `gpu_mem=16`, kernel `quiet`. The boot partition holds the Raspberry Pi 3 firmware and the kernel files of each slot. |
| Storage | Two root file systems (slot a and b), ext4, read-write. `/boot` is mounted read-only (to edit it: `mount -o remount,rw /boot`). Logs and `/tmp` are in RAM. |
| Updates | A/B over SSH with `scripts/ota.sh`, trial boot with the firmware's `tryboot` flag and the hardware watchdog, automatic return to the previous system. |

### Security

- SSH accepts keys only. Password login over SSH is off.
- Only SSH (TCP port 22) accepts connections. Check with `netstat -ltnup`. The
  DHCP and NTP clients only send requests.
- `root` has no password on the serial console (GPIO 14/15, 115200 baud). Only
  someone with physical access to the board can use it.
- Only the WPA hash of the Wi-Fi passphrase goes into the image. The passphrase
  itself is not stored in the image, the layer or the build logs.
- wpa_supplicant is built without D-Bus, WPS, P2P, access point mode and
  Hotspot 2.0, so less code faces the network.
- debugfs is not mounted, so kernel internals are not exposed.
- The boot partition is read-only, so a power cut does not leave it dirty.
- Updates come only over SSH, with the root key. The board checks every file of
  an update by SHA-256.
- All upstream sources are pinned by commit, and every download is checked
  against its checksum.

## Project layout

```
oraspi, oraspi.cmd        command line wrappers (Linux and macOS, Windows)
layers.conf               pinned upstream layers
docker/                   build container: Dockerfile and entrypoint
layers/meta-oraspi/       this project's Yocto layer
  conf/distro/oraspi.conf     distro settings and Raspberry Pi boot options
  conf/templates/default/     local.conf and bblayers.conf for new builds
  classes-recipe/             oraspi-ota-image: boot partition and update file
  files/wic/oraspi.wks.in     SD card layout: boot partition, two root partitions
  recipes-core/images/        oraspi-image: the full package list
  recipes-core/oraspi-ota/    update tool on the board (oraspi-ota)
  recipes-connectivity/       oraspi-config (Wi-Fi, SSH key), oraspi-network
  recipes-*/ (*.bbappend)     changes to busybox, the boot scripts, dropbear,
                              wpa_supplicant, curl, config.txt, fstab and the
                              kernel
scripts/flash.sh          write the image to an SD card (Linux, host)
scripts/ota.sh            update a running board over SSH (host)
.env.example              settings template
```

## Development

`./oraspi shell` opens a shell in the build environment with `bitbake` and
`devtool` ready. Your layer is at `/work/layers/meta-oraspi` (the same files as
`layers/meta-oraspi` in the project folder), the build is in `/work/build`.

- Add a package: append it to `IMAGE_INSTALL` in
  `layers/meta-oraspi/recipes-core/images/oraspi-image.bb`.
- Change Wi-Fi or SSH settings: `./oraspi configure`, then `./oraspi build`
  and `scripts/ota.sh <address>`.
- Update Yocto: change the commits in `layers.conf`.
- Start the build output from scratch: `./oraspi clean`. To remove everything,
  including downloads and the cache: `docker volume rm oraspi-work`.
