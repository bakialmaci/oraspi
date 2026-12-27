SUMMARY = "oraspi start of Tailscale, which the owner installs in /data"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://oraspi-tailscale.init"
S = "${UNPACKDIR}"

inherit update-rc.d

# Needs oraspi-keep from oraspi-llm, which is for this machine only.
COMPATIBLE_MACHINE = "^rpi$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

# After oraspi-llm (S90), which mounts /data.
INITSCRIPT_NAME = "oraspi-tailscale"
INITSCRIPT_PARAMS = "start 95 5 ."

do_install() {
    install -D -m 0755 ${S}/oraspi-tailscale.init ${D}${sysconfdir}/init.d/oraspi-tailscale
    # The program is 70 MB, too much for the root file system. It is in /data.
    install -d ${D}${bindir}
    ln -s /data/tailscale/tailscale ${D}${bindir}/tailscale
}

RDEPENDS:${PN} = "busybox ca-certificates oraspi-llm"
