SUMMARY = "oraspi image: minimal Raspberry Pi Zero W system with Wi-Fi and SSH"
LICENSE = "MIT"

inherit core-image oraspi-ota-image

# root has no password on the serial console (physical access only), and SSH
# is key-only (see the dropbear bbappend). With ORASPI_ROOT_PASSWORD in .env,
# root has that password on the console and SSH accepts it too.
IMAGE_FEATURES = "empty-root-password"

ROOTFS_POSTPROCESS_COMMAND += "oraspi_root_password"
oraspi_root_password() {
    f=${IMAGE_ROOTFS}${sysconfdir}/oraspi-root.hash
    [ -f $f ] || return 0
    sed -i "s|^root:[^:]*:|root:$(cat $f):|" ${IMAGE_ROOTFS}${sysconfdir}/passwd
    sed -i 's|^DROPBEAR_EXTRA_ARGS="-s"$|DROPBEAR_EXTRA_ARGS=""|' ${IMAGE_ROOTFS}${sysconfdir}/default/dropbear
    rm $f
    grep -q '^root:[$]6[$]' ${IMAGE_ROOTFS}${sysconfdir}/passwd && grep -qx 'DROPBEAR_EXTRA_ARGS=""' ${IMAGE_ROOTFS}${sysconfdir}/default/dropbear ||
        bbfatal "The root password was not set in the image."
}

# Install only what is listed here. Nothing comes in as a "recommendation".
NO_RECOMMENDATIONS = "1"

# Remove what is only needed while the root filesystem is assembled
# (ROOTFS_RO_UNNEEDED: base-passwd master files, update-rc.d, and the flock
# tool left over from run-postinsts).
FORCE_RO_REMOVE = "1"
ROOTFS_RO_UNNEEDED:append = " util-linux-flock"

IMAGE_INSTALL = " \
    packagegroup-core-boot \
    busybox-udhcpc \
    kernel-module-brcmfmac \
    kernel-module-brcmfmac-cyw \
    kernel-module-ipv6 \
    linux-firmware-rpidistro-bcm43430 \
    wireless-regdb-static \
    wpa-supplicant \
    wpa-supplicant-cli \
    dropbear \
    curl \
    ca-certificates \
    oraspi-config \
    oraspi-network \
    oraspi-ota \
    oraspi-names \
    oraspi-dev \
"

# Stop the build if a file the board needs to boot and to be reached is missing.
ROOTFS_POSTPROCESS_COMMAND += "oraspi_check_rootfs"
oraspi_check_rootfs() {
    for f in /sbin/init /etc/inittab /etc/init.d/oraspi-network /usr/sbin/wpa_supplicant /usr/sbin/dropbear \
             /usr/sbin/oraspi-ota /usr/sbin/oraspi-tryboot /etc/init.d/oraspi-ota \
             /usr/sbin/oraspi-names /usr/bin/dev /usr/sbin/oraspi-datapart /sbin/mkfs.ext4; do
        p=${IMAGE_ROOTFS}$f
        # Follow a link inside the image. Links can be absolute.
        if [ -L "$p" ]; then
            t=$(readlink "$p")
            case "$t" in
            /*) p=${IMAGE_ROOTFS}$t ;;
            *) p=$(dirname "$p")/$t ;;
            esac
        fi
        [ -f "$p" ] || bbfatal "The image has no $f: the board would not boot, not be reachable, not take updates or not make /data."
    done
}
