SUMMARY = "oraspi local language model and assistant, model and memory in /data"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://oraspi-llm file://oraspi-llm.init file://oraspi-brain file://oraspi-osint file://oraspi-keep file://oraspi-pair file://oraspi-compact \
           file://oraspi-datapart.c file://oraspi-names.c file://index.html"
S = "${UNPACKDIR}"

inherit update-rc.d useradd

# Makes /data on partition 4 of the card (see oraspi-datapart.c).
COMPATIBLE_MACHINE = "^rpi$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

# The server runs as its own user, not as root.
USERADD_PACKAGES = "${PN}"
USERADD_PARAM:${PN} = "--system --no-create-home --home-dir /nonexistent --shell /bin/false --user-group llm"

# After SSH: the model loads in the background.
INITSCRIPT_NAME = "oraspi-llm"
INITSCRIPT_PARAMS = "start 90 5 ."

do_compile() {
    ${CC} ${CFLAGS} ${LDFLAGS} -o oraspi-datapart ${S}/oraspi-datapart.c
    ${CC} ${CFLAGS} ${LDFLAGS} -o oraspi-names ${S}/oraspi-names.c
}

do_install() {
    install -D -m 0755 ${S}/oraspi-llm ${D}${sbindir}/oraspi-llm
    install -D -m 0755 ${S}/oraspi-brain ${D}${sbindir}/oraspi-brain
    install -D -m 0755 ${S}/oraspi-osint ${D}${sbindir}/oraspi-osint
    install -D -m 0755 ${S}/oraspi-keep ${D}${sbindir}/oraspi-keep
    install -D -m 0755 ${S}/oraspi-compact ${D}${sbindir}/oraspi-compact
    install -D -m 0755 ${S}/oraspi-pair ${D}${sbindir}/oraspi-pair
    install -D -m 0755 oraspi-datapart ${D}${sbindir}/oraspi-datapart
    install -D -m 0755 oraspi-names ${D}${sbindir}/oraspi-names
    install -D -m 0755 ${S}/oraspi-llm.init ${D}${sysconfdir}/init.d/oraspi-llm
    install -D -m 0644 ${S}/index.html ${D}${datadir}/oraspi-llm/index.html
    install -d -m 0755 ${D}/data
}

FILES:${PN} += "/data"
RDEPENDS:${PN} = "llama-cpp e2fsprogs-mke2fs curl openssl-bin busybox \
    python3-core python3-io python3-json python3-netclient python3-netserver python3-html \
    python3-compression python3-pypdf"
