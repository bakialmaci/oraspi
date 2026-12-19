# Station mode only: WPA2, WPA3 (SAE), OWE, enterprise (EAP), roaming, wpa_cli.
# Features this device does not use are left out, so less code parses frames
# from the air. P2P and WPS process frames even when no network uses them.
# Without D-Bus support the image needs no D-Bus library.

DEPENDS:remove = "dbus"

ORASPI_WPA_DISABLE = " \
    AP CTRL_IFACE_DBUS_INTRO CTRL_IFACE_DBUS_NEW DPP DPP2 DRIVER_MACSEC_LINUX \
    DRIVER_WEXT DRIVER_WIRED HS20 IBSS_RSN INTERWORKING MACSEC P2P SMARTCARD \
    TDLS WIFI_DISPLAY WPS \
"

do_configure:append() {
    for opt in ${ORASPI_WPA_DISABLE}; do
        sed -i "/^CONFIG_$opt=/d" ${S}/wpa_supplicant/.config
    done
}

# oraspi-config provides the configuration and oraspi-network starts the
# daemon, so the sample config and the ifupdown hooks are not shipped.
do_install:append() {
    rm -rf ${D}${sysconfdir}/dbus-1 ${D}${datadir}/dbus-1
    rm -rf ${D}${sysconfdir}/network ${D}${sysconfdir}/wpa_supplicant.conf
}
CONFFILES:${PN}:remove = "${sysconfdir}/wpa_supplicant.conf"
