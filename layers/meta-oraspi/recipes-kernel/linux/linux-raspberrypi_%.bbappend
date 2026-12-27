FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# Plain .ko modules. busybox modprobe hands the file to the kernel first, and a
# compressed module makes the kernel log "Invalid ELF header magic" each time.
SRC_URI += "file://no-module-compress.cfg"

# Speed: full clock all the time, and a kernel packed with LZ4, which this
# single ARMv6 core unpacks several times faster than gzip.
SRC_URI += "file://fast.cfg"
DEPENDS += "lz4-native"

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
