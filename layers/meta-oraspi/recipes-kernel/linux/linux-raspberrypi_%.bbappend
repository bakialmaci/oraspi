FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# Plain .ko modules. busybox modprobe hands the file to the kernel first, and a
# compressed module makes the kernel log "Invalid ELF header magic" each time.
SRC_URI += "file://no-module-compress.cfg"
