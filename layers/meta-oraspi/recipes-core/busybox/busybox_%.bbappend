FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# ntpd: TLS (curl https) needs a correct clock and the Pi has no RTC.
SRC_URI += "file://ntpd.cfg"

# netstat: show open ports and connections.
SRC_URI += "file://netstat.cfg"

# ifconfig, route, arp, arping: to look at the network by hand.
SRC_URI += "file://net-tools.cfg"

# login: accept the root password on the serial console.
SRC_URI += "file://login-sha.cfg"

# mdev: no automount. The stock rule mounts every SD card partition again,
# the root partition included, and mounts the boot partition read-write.
# The touchscreen helper is not needed and usb.sh does not exist.
do_install:append() {
    sed -i -e 's# \*/etc/mdev/mdev-mount.sh$##' -e 's# @/etc/mdev/find-touchscreen.sh$##' \
        -e 's# \*/etc/mdev/usb.sh$##' ${D}${sysconfdir}/mdev.conf
    rm -r ${D}${sysconfdir}/mdev
}

# No setuid program: every login is root already, so nothing needs to become
# root, and the name service, which runs as "nobody", has no way to.
SRC_URI += "file://no-suid.cfg"
BUSYBOX_SPLIT_SUID = "0"

# init: no "init started" and "starting pid" lines on the console. Errors from
# init still go to the console.
SRC_URI += "file://init-quiet.cfg"
