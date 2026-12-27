SUMMARY = "oraspi image: minimal Raspberry Pi 3 system with Wi-Fi and SSH"
LICENSE = "MIT"

inherit core-image oraspi-ota-image

# root has no password on the serial console (physical access only).
# SSH stays key-only (see the dropbear bbappend).
IMAGE_FEATURES = "empty-root-password"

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
    kernel-module-tun \
    linux-firmware-rpidistro-bcm43455 \
    wireless-regdb-static \
    wpa-supplicant \
    wpa-supplicant-cli \
    dropbear \
    curl \
    ca-certificates \
    oraspi-config \
    oraspi-network \
    oraspi-ota \
    oraspi-llm \
    oraspi-tailscale \
"

# Stop the build if a file the board needs to boot and to be reached is missing.
ROOTFS_POSTPROCESS_COMMAND += "oraspi_check_rootfs"
oraspi_check_rootfs() {
    for f in /sbin/init /etc/inittab /etc/init.d/oraspi-network /usr/sbin/wpa_supplicant /usr/sbin/dropbear \
             /usr/sbin/oraspi-ota /usr/sbin/oraspi-tryboot /etc/init.d/oraspi-ota \
             /usr/bin/llama-server /usr/sbin/oraspi-llm /usr/sbin/oraspi-brain /usr/sbin/oraspi-names /usr/sbin/oraspi-datapart /sbin/mkfs.ext4; do
        p=${IMAGE_ROOTFS}$f
        # Follow a link inside the image. Links can be absolute.
        if [ -L "$p" ]; then
            t=$(readlink "$p")
            case "$t" in
            /*) p=${IMAGE_ROOTFS}$t ;;
            *) p=$(dirname "$p")/$t ;;
            esac
        fi
        [ -f "$p" ] || bbfatal "The image has no $f: the board would not boot, not be reachable or not take updates."
    done
}
