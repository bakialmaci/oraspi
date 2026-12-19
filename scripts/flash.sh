#!/bin/sh
# Write the oraspi image to an SD card. Linux only, runs on the host (not in
# Docker). On macOS and Windows use Raspberry Pi Imager, see README.md.
# Everything on the card is erased.
#
# Usage: scripts/flash.sh <device> [image.wic.xz]
#   With no device, lists the disks that look like SD cards or USB drives.
set -e

TOP=$(cd "$(dirname "$0")/.." && pwd)
DEV="$1"
IMG="${2:-$TOP/out/oraspi-raspberrypi3-64.wic.xz}"
BMAP="${IMG%.xz}.bmap"

die() {
    echo "error: $*" >&2
    exit 1
}

[ "$(uname -s)" = Linux ] || die "This script is for Linux. Use Raspberry Pi Imager."

if [ -z "$DEV" ]; then
    echo "Usage: $0 <device> [image.wic.xz]"
    echo
    echo "Removable disks:"
    lsblk -d -o NAME,SIZE,MODEL,TRAN,RM | awk 'NR == 1 || $NF == 1 || /usb|mmc/'
    exit 1
fi

[ -b "$DEV" ] || die "$DEV is not a block device."
[ "$(lsblk -dno TYPE "$DEV")" = disk ] || die "$DEV is not a whole disk (use /dev/sdX, not /dev/sdX1)."
[ -f "$IMG" ] || die "No image at $IMG. Run ./oraspi build first."
if lsblk -no MOUNTPOINTS "$DEV" | grep -qE '^/$|^/boot|^/home|^/usr|^/var'; then
    die "$DEV holds a system mount. Refusing."
fi

lsblk -o NAME,SIZE,MODEL,TRAN,MOUNTPOINTS "$DEV"
printf 'All data on %s will be erased. Type the device name again to go on: ' "$DEV"
read -r answer
[ "$answer" = "$DEV" ] || die "Stopped."

for part in $(lsblk -lnpo NAME "$DEV" | tail -n +2); do
    sudo umount "$part" 2> /dev/null || true
done

if command -v bmaptool > /dev/null && [ -f "$BMAP" ]; then
    sudo bmaptool copy --bmap "$BMAP" "$IMG" "$DEV"
else
    xzcat "$IMG" | sudo dd of="$DEV" bs=4M conv=fsync status=progress
fi
sync
echo "Done. Put the card in the Pi and power it on."
