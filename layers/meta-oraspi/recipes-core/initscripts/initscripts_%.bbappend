# bootmisc.sh sets the clock from /etc/timestamp until NTP runs. Keep the date
# it sets off the console: it is the image build date, not the real time.
#
# sysfs.sh: do not mount debugfs. Nothing here needs it, and it exposes kernel
# internals. (Turning debugfs off on the kernel command line instead makes
# drivers log a warning at boot.)
do_install:append() {
    sed -i '/^[[:space:]]*date -u [$]{TS_MIDDLE8}[$]{TS_YR}\.[$]{TS_SEC}$/s|$| > /dev/null|' \
        ${D}${sysconfdir}/init.d/bootmisc.sh
    grep -q 'TS_SEC} > /dev/null$' ${D}${sysconfdir}/init.d/bootmisc.sh ||
        bbfatal "bootmisc.sh: date line not found"

    sed -i '/^if \[ -e \/sys\/kernel\/debug \] && grep -q debugfs \/proc\/filesystems; then$/,/^fi$/d' \
        ${D}${sysconfdir}/init.d/sysfs.sh
    if grep -q debugfs ${D}${sysconfdir}/init.d/sysfs.sh; then
        bbfatal "sysfs.sh still mounts debugfs"
    fi
}
