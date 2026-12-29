# A/B update layout and the update file (.ota) for the image.
#
# /boot holds the firmware, config.txt and one folder per slot:
#   slot-a/  kernel.img, device trees, overlays/, cmdline.txt (root on p2)
#   slot-b/  the same with the root file system on p3
# os_prefix in config.txt selects the slot. The board side is in
# recipes-core/oraspi-ota.
#
# This class makes the boot partition content for wic (slot a filled) and the
# .ota file: a tar with a manifest and the gzipped slot files. The root file
# system in it is the same ext4 file that wic puts in partition 2.

IMAGE_FSTYPES:append = " ota"
IMAGE_TYPES += "ota"
IMAGE_TYPEDEP:ota = "ext4"
# wic uses the boot folder and the ext4 copy made by do_image_ota.
IMAGE_TYPEDEP:wic += "ota"
do_image_ota[depends] += "virtual/kernel:do_deploy rpi-bootfiles:do_deploy"

# The board reads the written root file system back in 1 MiB blocks.
IMAGE_ROOTFS_ALIGNMENT = "1024"
# 32 MiB instead of the default 64: an update writes the whole file system and
# reads it back, so half the size is half the time. It grows by itself when
# the system needs more. Your own files go to /data.
IMAGE_ROOTFS_SIZE = "32768"
# Each root partition is 256 MiB (oraspi.wks.in).
IMAGE_ROOTFS_MAXSIZE = "262144"

ORASPI_OTA_DIR = "${WORKDIR}/oraspi-ota"
# Raspberry Pi firmware in the root of /boot. With gpu_mem=16 it loads
# start_cd.elf; start.elf stays as the fallback. Updates do not replace it.
ORASPI_OTA_FIRMWARE = "bootcode.bin start_cd.elf fixup_cd.dat start.elf fixup.dat"
ORASPI_OTA_DTBS = "${@oraspi_ota_dtbs(d)}"

# Device trees from KERNEL_DEVICETREE, named as on the boot partition
# (overlays in overlays/), as meta-raspberrypi's make_dtb_boot_files does.
def oraspi_ota_dtbs(d):
    import os
    out = []
    for dtb in (d.getVar('KERNEL_DEVICETREE') or '').split():
        base = os.path.basename(dtb)
        if dtb.endswith('.dtbo') or base in ('overlay_map.dtb', 'hat_map.dtb'):
            out.append('overlays/' + base)
        else:
            out.append(base)
    return ' '.join(out)

# Manifest line: kind, sha256, size in bytes, path.
oraspi_ota_entry() {
    echo "$1 $(sha256sum $2 | cut -d' ' -f1) $(stat -c %s $2) $3"
}

IMAGE_CMD:ota () {
    dir=${ORASPI_OTA_DIR}
    deploy=${DEPLOY_DIR_IMAGE}
    bootfiles=$deploy/${BOOTFILES_DIR_NAME}
    firmware=$bootfiles
    rm -rf $dir
    mkdir -p $dir/bootfs/slot-a/overlays $dir/bundle/boot/overlays
    slot=$dir/bootfs/slot-a

    # Root file system: a copy with a fixed name, for wic and the bundle.
    cp ${IMGDEPLOYDIR}/${IMAGE_NAME}.ext4 $dir/rootfs.ext4
    size=$(stat -c %s $dir/rootfs.ext4)
    [ "$(expr $size % 1048576)" = 0 ] || bbfatal "rootfs.ext4 is not a whole number of MiB"

    # config.txt and cmdline.txt: the ones of the board, and what the settings
    # in .env add (pins and features, from oraspi-config). Without the
    # console function on the serial pins, the kernel does not write there.
    cat $bootfiles/config.txt ${IMAGE_ROOTFS}${datadir}/oraspi/config.txt > $dir/config.txt
    cp $bootfiles/cmdline.txt $dir/cmdline.txt
    . ${IMAGE_ROOTFS}${sysconfdir}/oraspi-features.conf
    case " $FEATURES " in
    *" console "*) ;;
    *) sed -i 's/console=serial0,115200 //' $dir/cmdline.txt ;;
    esac
    bootfiles=$dir

    # The board sets root= and os_prefix for the slot it writes. The lines it
    # adds are the same as here (oraspi-ota, slot_config and slot_cmdline).
    [ "$(grep -o 'root=[^ ]*' $bootfiles/cmdline.txt)" = "root=/dev/mmcblk0p2" ] ||
        bbfatal "cmdline.txt must have one root=/dev/mmcblk0p2"
    if grep -q -E '^[[:space:]]*(os_prefix|kernel_watchdog_timeout)' $bootfiles/config.txt; then
        bbfatal "config.txt must not set os_prefix or kernel_watchdog_timeout: oraspi-ota sets them"
    fi

    install -m 0644 $deploy/${KERNEL_IMAGETYPE} $slot/${SDIMG_KERNELIMAGE}
    for f in ${ORASPI_OTA_DTBS}; do
        install -m 0644 $deploy/$(basename $f) $slot/$f
    done
    # The firmware reads overlays from the slot only when this file is there.
    # Without it, it looks in /boot/overlays and no overlay loads.
    echo "Device tree overlays of this slot." > $slot/overlays/README
    files="${SDIMG_KERNELIMAGE} ${ORASPI_OTA_DTBS} overlays/README"
    install -m 0644 $bootfiles/cmdline.txt $slot/cmdline.txt
    { cat $bootfiles/config.txt; printf '\n[all]\nos_prefix=slot-a/\n'; } > $slot/config.txt
    cp $slot/config.txt $dir/bootfs/config.txt
    for f in ${ORASPI_OTA_FIRMWARE}; do
        install -m 0644 $firmware/$f $dir/bootfs/$f
    done

    b=$dir/bundle
    {
        echo "oraspi-ota 1"
        echo "machine ${MACHINE}"
        echo "version ${DISTRO_VERSION}${IMAGE_VERSION_SUFFIX}"
        oraspi_ota_entry rootfs $dir/rootfs.ext4 rootfs.ext4
        oraspi_ota_entry config $bootfiles/config.txt config.txt
        oraspi_ota_entry cmdline $bootfiles/cmdline.txt cmdline.txt
        for f in $files; do
            oraspi_ota_entry boot $slot/$f $f
        done
        for f in ${ORASPI_OTA_FIRMWARE}; do
            oraspi_ota_entry firmware $firmware/$f $f
        done
    } > $b/manifest
    cp $b/manifest $slot/manifest

    gzip -9 -n -c $dir/rootfs.ext4 > $b/rootfs.ext4.gz
    gzip -9 -n -c $bootfiles/config.txt > $b/config.txt.gz
    gzip -9 -n -c $bootfiles/cmdline.txt > $b/cmdline.txt.gz
    for f in $files; do
        gzip -9 -n -c $slot/$f > $b/boot/$f.gz
    done
    tar --sort=name --format=ustar --owner=0 --group=0 --numeric-owner \
        --mtime=@${REPRODUCIBLE_TIMESTAMP_ROOTFS} -C $b \
        -cf ${IMGDEPLOYDIR}/${IMAGE_NAME}.ota manifest rootfs.ext4.gz config.txt.gz cmdline.txt.gz boot
}
