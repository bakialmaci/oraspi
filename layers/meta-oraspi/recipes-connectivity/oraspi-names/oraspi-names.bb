SUMMARY = "Answers for HOSTNAME.local on the local network (multicast DNS)"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://oraspi-names.c file://oraspi-names.init"
S = "${UNPACKDIR}"

inherit update-rc.d

INITSCRIPT_NAME = "oraspi-names"
INITSCRIPT_PARAMS = "start 15 5 ."

do_compile() {
    ${CC} ${CFLAGS} ${LDFLAGS} -o oraspi-names ${S}/oraspi-names.c
}

do_install() {
    install -D -m 0755 oraspi-names ${D}${sbindir}/oraspi-names
    install -D -m 0755 ${S}/oraspi-names.init ${D}${sysconfdir}/init.d/oraspi-names
}

RDEPENDS:${PN} = "busybox"
