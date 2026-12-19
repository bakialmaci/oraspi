SUMMARY = "oraspi image: minimal Raspberry Pi 3 system with Wi-Fi and SSH"
LICENSE = "MIT"

inherit core-image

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
    linux-firmware-rpidistro-bcm43455 \
    wireless-regdb-static \
    wpa-supplicant \
    wpa-supplicant-cli \
    dropbear \
    curl \
    ca-certificates \
    oraspi-config \
    oraspi-network \
"
