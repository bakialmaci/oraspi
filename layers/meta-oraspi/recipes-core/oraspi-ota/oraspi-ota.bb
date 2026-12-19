SUMMARY = "oraspi A/B updates over SSH, with fallback to the previous system"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://oraspi-ota file://oraspi-ota.init file://oraspi-tryboot.c"
S = "${UNPACKDIR}"

inherit update-rc.d

# Uses the Raspberry Pi firmware (tryboot, os_prefix) and the SD card layout
# of oraspi.wks.in.
COMPATIBLE_MACHINE = "^rpi$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

# After mountall (S03): the guard reads /boot/config.txt.
INITSCRIPT_NAME = "oraspi-ota"
INITSCRIPT_PARAMS = "start 04 S ."

do_compile() {
    ${CC} ${CFLAGS} ${LDFLAGS} -o oraspi-tryboot ${S}/oraspi-tryboot.c
}

do_install() {
    install -D -m 0755 ${S}/oraspi-ota ${D}${sbindir}/oraspi-ota
    install -D -m 0755 oraspi-tryboot ${D}${sbindir}/oraspi-tryboot
    install -D -m 0755 ${S}/oraspi-ota.init ${D}${sysconfdir}/init.d/oraspi-ota
}

RDEPENDS:${PN} = "busybox"
