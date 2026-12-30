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

# The settings in .env that change files of other packages (oraspi-config
# wrote /etc/oraspi-features.conf): the login on the serial pins, the login on
# the USB serial port, and SSH.
ROOTFS_POSTPROCESS_COMMAND += "oraspi_settings"
oraspi_settings() {
    . ${IMAGE_ROOTFS}${sysconfdir}/oraspi-features.conf
    inittab=${IMAGE_ROOTFS}${sysconfdir}/inittab
    grep -q '^ttyS0:' $inittab || bbfatal "inittab has no login on ttyS0"
    case " $FEATURES " in
    *" console "*) ;;
    *) sed -i '/^ttyS0:/d' $inittab ;;
    esac
    case " $FEATURES " in
    *" usb "*) echo 'ttyGS0::respawn:${sbindir}/ttyrun ttyGS0 ${base_sbindir}/getty -L 115200 ttyGS0' >> $inittab ;;
    esac
    case " $FEATURES " in
    *" ssh "*) ;;
    *) rm ${IMAGE_ROOTFS}${sysconfdir}/rcS.d/S01dropbear ;;
    esac
}

# The clock starts at the build time, not at a date years back: the board has
# no clock chip, and HTTPS refuses certificates until the time is about right.
# The time server corrects it a little later.
ROOTFS_POSTPROCESS_COMMAND:append = " oraspi_build_time"
oraspi_build_time() {
    echo ${DATETIME} > ${IMAGE_ROOTFS}${sysconfdir}/timestamp
}
oraspi_build_time[vardepsexclude] = "DATETIME"

# Install only what is listed here. Nothing comes in as a "recommendation".
NO_RECOMMENDATIONS = "1"

# Remove what is only needed while the root filesystem is assembled
# (ROOTFS_RO_UNNEEDED: base-passwd master files, update-rc.d, and the flock
# tool left over from run-postinsts).
FORCE_RO_REMOVE = "1"
ROOTFS_RO_UNNEEDED:append = " util-linux-flock"

# The drivers of every feature of the menu: the features can then change
# without a new kernel build, and a module that is not loaded costs no memory.
# USB devices load theirs when they are plugged in.
ORASPI_FEATURE_MODULES = " \
    kernel-module-i2c-bcm2835 kernel-module-i2c-dev \
    kernel-module-spi-bcm2835 kernel-module-spidev \
    kernel-module-w1-gpio kernel-module-w1-therm \
    kernel-module-hci-uart kernel-module-rfcomm kernel-module-bnep kernel-module-hidp kernel-module-uhid \
    kernel-module-dwc2 kernel-module-g-serial kernel-module-usb-f-acm \
    kernel-module-cdc-acm kernel-module-ftdi-sio kernel-module-cp210x kernel-module-ch341 kernel-module-pl2303 \
    kernel-module-tun \
"

IMAGE_INSTALL = " \
    packagegroup-core-boot \
    busybox-udhcpc \
    kernel-module-brcmfmac \
    kernel-module-brcmfmac-cyw \
    kernel-module-ipv6 \
    ${ORASPI_FEATURE_MODULES} \
    bluez-firmware-rpidistro-bcm43430a1-hcd \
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
    oraspi-sdk \
"

# Stop the build if a file the board needs to boot and to be reached is missing.
ROOTFS_POSTPROCESS_COMMAND += "oraspi_check_rootfs"
oraspi_check_rootfs() {
    for f in /sbin/init /etc/inittab /etc/init.d/oraspi-network /usr/sbin/wpa_supplicant /usr/sbin/dropbear \
             /usr/sbin/oraspi-ota /usr/sbin/oraspi-tryboot /etc/init.d/oraspi-ota \
             /usr/sbin/oraspi-names /usr/bin/dev /usr/sbin/oraspi-datapart /sbin/mkfs.ext4 \
             /usr/bin/pins /usr/share/oraspi/sdk/oraspi.h /usr/share/oraspi/sdk/oraspi.py \
             /usr/share/oraspi/sdk/examples/README.md /usr/share/oraspi/sdk/examples/Makefile \
             /etc/oraspi-features.conf; do
        p=${IMAGE_ROOTFS}$f
        # Follow a link inside the image. Links can be absolute.
        if [ -L "$p" ]; then
            t=$(readlink "$p")
            case "$t" in
            /*) p=${IMAGE_ROOTFS}$t ;;
            *) p=$(dirname "$p")/$t ;;
            esac
        fi
        [ -f "$p" ] || bbfatal "The image has no $f: the board would not boot, not be reachable, not take updates, not make /data or have no library."
    done
    # Nothing in the image runs with more rights than the user who starts it.
    setuid=$(find ${IMAGE_ROOTFS} -type f -perm /6000)
    [ -z "$setuid" ] || bbfatal "The image has setuid or setgid programs: $setuid"
}
