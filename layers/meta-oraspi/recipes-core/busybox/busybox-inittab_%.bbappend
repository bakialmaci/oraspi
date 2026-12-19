# The kernel mounts /dev itself (CONFIG_DEVTMPFS_MOUNT). Mounting it again from
# inittab fails with "Device or resource busy" at every boot.
do_install:append() {
    sed -i '\#^::sysinit:/bin/mount -t devtmpfs devtmpfs /dev$#d' ${D}${sysconfdir}/inittab
    if grep -q devtmpfs ${D}${sysconfdir}/inittab; then
        bbfatal "inittab still mounts devtmpfs"
    fi
}
