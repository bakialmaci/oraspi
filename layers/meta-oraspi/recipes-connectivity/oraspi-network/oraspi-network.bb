SUMMARY = "oraspi network start: Wi-Fi with DHCP, then time sync"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://oraspi-network file://90oraspi"
S = "${UNPACKDIR}"

inherit allarch update-rc.d

# Among the first scripts, right after SSH (S01dropbear): joining the Wi-Fi
# network takes the longest. /run is mounted from inittab, and that is all the
# script needs.
INITSCRIPT_NAME = "oraspi-network"
INITSCRIPT_PARAMS = "start 01 S . stop 20 0 6 ."

do_install() {
    install -D -m 0755 ${UNPACKDIR}/oraspi-network ${D}${sysconfdir}/init.d/oraspi-network
    install -D -m 0755 ${UNPACKDIR}/90oraspi ${D}${sysconfdir}/udhcpc.d/90oraspi
}

RDEPENDS:${PN} = "busybox busybox-udhcpc wpa-supplicant iw oraspi-config"
