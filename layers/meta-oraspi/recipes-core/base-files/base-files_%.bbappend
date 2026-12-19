# The boot partition is read-only at run time: a board that loses power keeps
# a clean FAT. oraspi-ota remounts it to write an update.
do_install:append() {
    printf '/dev/mmcblk0p1\t/boot\tvfat\tro\t0\t0\n' >> ${D}${sysconfdir}/fstab
}
