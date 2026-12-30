SUMMARY = "oraspi library for the pins and buses of the board (oraspi.h and oraspi.py), and the pins tool"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://oraspi.h file://oraspi.py file://pins.c file://Makefile file://examples"
S = "${UNPACKDIR}"

# The registers and the header of the Raspberry Pi Zero W.
COMPATIBLE_MACHINE = "^rpi$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

do_compile() {
    ${CC} ${CFLAGS} -x c -DORASPI_IMPLEMENTATION -c ${S}/oraspi.h -o oraspi.o
    ${AR} rcs liboraspi.a oraspi.o
    ${CC} ${CFLAGS} ${LDFLAGS} -o pins ${S}/pins.c
}

do_install() {
    # The tool, in the main system: it works before the development
    # environment is there, and on a board with no internet.
    install -D -m 0755 pins ${D}${bindir}/pins
    # For a program that is built with the image: DEPENDS = "oraspi-sdk",
    # then #include <oraspi.h> and link with -loraspi.
    install -D -m 0644 ${S}/oraspi.h ${D}${includedir}/oraspi.h
    install -D -m 0644 liboraspi.a ${D}${libdir}/liboraspi.a
    # The sources. "dev setup" builds them in the development environment,
    # with its compiler, and installs oraspi.py for its Python.
    install -d ${D}${datadir}/oraspi/sdk
    install -m 0644 ${S}/oraspi.h ${S}/oraspi.py ${S}/pins.c ${S}/Makefile ${D}${datadir}/oraspi/sdk/
    # The examples. "dev setup" copies them to /work/examples.
    install -d ${D}${datadir}/oraspi/sdk/examples
    install -m 0644 ${S}/examples/* ${D}${datadir}/oraspi/sdk/examples/
}

FILES:${PN} += "${datadir}/oraspi/sdk"
