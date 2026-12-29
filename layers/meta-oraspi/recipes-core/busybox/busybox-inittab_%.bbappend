# The kernel mounts /dev itself (CONFIG_DEVTMPFS_MOUNT). Mounting it again from
# inittab fails with "Device or resource busy" at every boot.
do_install:append() {
    sed -i '\#^::sysinit:/bin/mount -t devtmpfs devtmpfs /dev$#d' ${D}${sysconfdir}/inittab
    if grep -q devtmpfs ${D}${sysconfdir}/inittab; then
        bbfatal "inittab still mounts devtmpfs"
    fi

    # Load the Wi-Fi driver as the first thing: the chip takes its firmware
    # while the rest of the boot goes on (see oraspi-network).
    sed -i '\#^::sysinit:/bin/mount -t sysfs sysfs /sys$#a ::sysinit:/sbin/modprobe brcmfmac' ${D}${sysconfdir}/inittab
    grep -q 'modprobe brcmfmac' ${D}${sysconfdir}/inittab || bbfatal "inittab does not load the Wi-Fi driver"
}
