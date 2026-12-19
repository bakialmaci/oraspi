FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# Plain .ko modules. busybox modprobe hands the file to the kernel first, and a
# compressed module makes the kernel log "Invalid ELF header magic" each time.
SRC_URI += "file://no-module-compress.cfg"

# The SD slot has no write-protect switch: say so in the device tree, so the
# kernel does not warn about it at boot.
SRC_URI += "file://0001-ARM-dts-bcm2708-rpi-SD-slot-has-no-write-protect-switch.patch"

# ccache: a rebuild after a small change (a patch, the device tree) reuses the
# compiled files that did not change. The output is the same. The cache stays
# in the build volume (tmp/ccache).
inherit ccache
