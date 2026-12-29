SUMMARY = "oraspi development environment: Alpine Linux in /data, entered with dev"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://dev file://oraspi-dev.init file://oraspi-dev.conf file://oraspi-datapart.c"
S = "${UNPACKDIR}"

inherit update-rc.d

# Makes /data on partition 4 of the card (see oraspi-datapart.c).
COMPATIBLE_MACHINE = "^rpi$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

# After SSH: the setup runs in the background.
INITSCRIPT_NAME = "oraspi-dev"
INITSCRIPT_PARAMS = "start 20 5 ."

do_compile() {
    ${CC} ${CFLAGS} ${LDFLAGS} -o oraspi-datapart ${S}/oraspi-datapart.c
}

do_install() {
    install -D -m 0755 ${S}/dev ${D}${bindir}/dev
    install -D -m 0755 oraspi-datapart ${D}${sbindir}/oraspi-datapart
    install -D -m 0755 ${S}/oraspi-dev.init ${D}${sysconfdir}/init.d/oraspi-dev
    install -D -m 0644 ${S}/oraspi-dev.conf ${D}${sysconfdir}/oraspi-dev.conf
    install -d -m 0755 ${D}/data
}

FILES:${PN} += "/data"
# oraspi-sdk has the sources of the library that "dev setup" builds.
RDEPENDS:${PN} = "busybox curl ca-certificates e2fsprogs-mke2fs oraspi-config oraspi-sdk"
