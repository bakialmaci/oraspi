FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# Own init script: host keys are made on the first connection (-R) instead of
# an RSA key generation that blocks the first boot.
SRC_URI += "file://oraspi-dropbear.init file://oraspi-dropbear.default"

# The first script of the boot, before the file system checks and the other
# setup: the SSH server is up as soon as the network is.
INITSCRIPT_PARAMS = "start 01 S . stop 10 0 1 6 ."

do_install:append() {
    install -m 0755 ${UNPACKDIR}/oraspi-dropbear.init ${D}${sysconfdir}/init.d/dropbear
    install -m 0644 ${UNPACKDIR}/oraspi-dropbear.default ${D}${sysconfdir}/default/dropbear
}
