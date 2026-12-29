SUMMARY = "oraspi device settings: Wi-Fi network, SSH, password for root, pins and features"
DESCRIPTION = "Reads the project .env file at build time. The Wi-Fi passphrase \
is not stored in this layer and is never printed; only its WPA hash is installed."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://oraspi-config.py file://oraspi-features.conf"
S = "${UNPACKDIR}"

inherit allarch

ORASPI_ENV_FILE ?= "${@os.path.normpath(os.path.join(d.getVar('TOPDIR'), '..', '.env'))}"

# Rebuild when the .env file changes. Only its checksum is recorded.
do_install[file-checksums] += "${ORASPI_ENV_FILE}:True"

do_install() {
    python3 ${UNPACKDIR}/oraspi-config.py ${ORASPI_ENV_FILE} ${D} ${ROOT_HOME} ${UNPACKDIR}/oraspi-features.conf
}

FILES:${PN} = " \
    ${sysconfdir}/wpa_supplicant/wpa_supplicant-wlan0.conf \
    ${ROOT_HOME}/.ssh \
    ${sysconfdir}/oraspi-root.hash \
    ${sysconfdir}/oraspi-features.conf \
    ${sysconfdir}/modprobe.d/oraspi-features.conf \
    ${datadir}/oraspi/config.txt \
"
CONFFILES:${PN} = "${sysconfdir}/wpa_supplicant/wpa_supplicant-wlan0.conf"
