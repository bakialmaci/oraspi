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

The result is `out/oraspi-raspberrypi3-64.wic.xz` (and a `.wic.bmap` file).
The image contains your Wi-Fi key hash and SSH key. Do not share it.

### 3. Flash

Writing to an SD card is done on the host, because Docker on macOS and Windows
cannot reach the card.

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

## The system

| Part | Choice |
|---|---|
| Init | busybox init with mdev. No udev, no systemd. |
| Network | `oraspi-network` starts Wi-Fi (wpa_supplicant) and Ethernet in the background. IPv4 address by DHCP (udhcpc), IPv6 addresses from router advertisements. Time sync (ntpd) starts once there is an address, because HTTPS needs a correct clock and the Pi has no RTC. |
| SSH | dropbear, key login only. Host keys are created on the first connection. |
| Tools | busybox (`ping`, `traceroute`, `nslookup`, `ip`, `netstat`, `wget`), `curl`, `wpa_cli`, `ssh`, `scp` |
| Boot | No U-Boot, no splash, `boot_delay=0`, `gpu_mem=16`, kernel `quiet`. The boot partition holds only the Raspberry Pi 3 firmware. |
| Storage | Root file system ext4, read-write. `/boot` is mounted read-only (to edit it: `mount -o remount,rw /boot`). Logs and `/tmp` are in RAM. |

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
  files/wic/oraspi.wks        SD card layout: boot and root partitions
  recipes-core/images/        oraspi-image: the full package list
  recipes-connectivity/       oraspi-config (Wi-Fi, SSH key), oraspi-network
  recipes-*/ (*.bbappend)     changes to busybox, the boot scripts, dropbear,
                              wpa_supplicant, curl, config.txt and the kernel
scripts/flash.sh          write the image to an SD card (Linux, host)
.env.example              settings template
```

## Development

`./oraspi shell` opens a shell in the build environment with `bitbake` and
`devtool` ready. Your layer is at `/work/layers/meta-oraspi` (the same files as
`layers/meta-oraspi` in the project folder), the build is in `/work/build`.

- Add a package: append it to `IMAGE_INSTALL` in
  `layers/meta-oraspi/recipes-core/images/oraspi-image.bb`.
- Change Wi-Fi or SSH settings: `./oraspi configure`, then `./oraspi build`.
- Update Yocto: change the commits in `layers.conf`.
- Start the build output from scratch: `./oraspi clean`. To remove everything,
  including downloads and the cache: `docker volume rm oraspi-work`.
