FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# Plain .ko modules. busybox modprobe hands the file to the kernel first, and a
# compressed module makes the kernel log "Invalid ELF header magic" each time.
SRC_URI += "file://no-module-compress.cfg"

# Speed: full clock all the time, a kernel packed with LZ4, which this single
# ARMv6 core unpacks several times faster than gzip, and no tracing and no
# built-in USB driver, which together take 2.7 s of the kernel start. The usb
# feature loads the dwc2 USB driver as a module, after SSH is up.
SRC_URI += "file://fast.cfg"
DEPENDS += "lz4-native"

# Real time: full preemption, so a task with a real-time priority is held up
# less by the system calls of other programs (measured on the board, see
# docs/sdk.md).
SRC_URI += "file://realtime.cfg"

# The SD slot has no write-protect switch: say so in the device tree, so the
# kernel does not warn about it at boot.
SRC_URI += "file://0001-ARM-dts-bcm2708-rpi-SD-slot-has-no-write-protect-switch.patch"

# The Wi-Fi driver cannot send 802.11k reports and refuses them. That is
# expected, so it is logged at debug level, not as an error at each connection.
SRC_URI += "file://0002-wifi-brcmfmac-do-not-log-refused-action-frames-as-errors.patch"

# Build only the modules the image installs. The Raspberry Pi configuration
# has more than a thousand: compiling and packaging them took 13 of the 17
# minutes of a kernel build, and none of them could be loaded on the board.
# What is built into the kernel does not change.
#
# The drivers of every feature in oraspi-features.conf (oraspi-config) are
# built, so turning a feature on or off does not build the kernel again. A
# module that is not loaded costs no memory and no boot time.
ORASPI_KERNEL_MODULES = " \
    CFG80211 BRCMFMAC BRCMUTIL RFKILL IPV6 TUN \
    I2C_BCM2835 I2C_CHARDEV \
    SPI_BCM2835 SPI_SPIDEV \
    W1 W1_MASTER_GPIO W1_SLAVE_THERM \
    BT BT_HCIUART BT_RFCOMM BT_BNEP BT_HIDP UHID \
    USB_DWC2 USB_G_SERIAL \
    USB_ACM USB_SERIAL USB_SERIAL_FTDI_SIO USB_SERIAL_CP210X USB_SERIAL_CH341 USB_SERIAL_PL2303 \
"
do_kernel_configme:append() {
    keep=$(echo ${ORASPI_KERNEL_MODULES} | sed 's/ /|/g')
    sed -i -E "/^CONFIG_($keep)=m\$/b; s/^(CONFIG_[A-Za-z0-9_]+)=m\$/# \1 is not set/" ${B}/.config
}

# ccache: a rebuild after a small change (a patch, the device tree) reuses the
# compiled files that did not change. The output is the same. The cache stays
# in the build volume (tmp/ccache).
inherit ccache
