# Headless: drop the display and audio lines meta-raspberrypi adds for the
# Raspberry Pi 3 (disable_overscan, dtparam=audio=on).
do_deploy:append() {
    sed -i -e '/^# have a properly sized image$/d' -e '/^disable_overscan=1$/d' \
        -e '/^# Enable audio (loads snd_bcm2835)$/d' -e '/^dtparam=audio=on$/d' \
        ${DEPLOYDIR}/${BOOTFILES_DIR_NAME}/config.txt
}
