FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# Plain .ko modules. busybox modprobe hands the file to the kernel first, and a
# compressed module makes the kernel log "Invalid ELF header magic" each time.
SRC_URI += "file://no-module-compress.cfg"

# Swap in RAM, packed (zram): the board has 1 GB and no swap on the card.
# When memory runs short, pages that rest are packed in place of a program
# being stopped. Set up by the oraspi-llm init script.
SRC_URI += "file://zram.cfg"

# The SD slot has no write-protect switch: say so in the device tree, so the
# kernel does not warn about it at boot.
SRC_URI += "file://0001-ARM-dts-bcm2708-rpi-SD-slot-has-no-write-protect-switch.patch"

# The Wi-Fi driver cannot send 802.11k reports and refuses them. That is
# expected, so it is logged at debug level, not as an error at each connection.
SRC_URI += "file://0002-wifi-brcmfmac-do-not-log-refused-action-frames-as-errors.patch"

# ccache: a rebuild after a small change (a patch, the device tree) reuses the
# compiled files that did not change. The output is the same. The cache stays
# in the build volume (tmp/ccache).
inherit ccache
