/*
 * Set the Raspberry Pi firmware's one-shot tryboot flag: the next boot reads
 * tryboot.txt instead of config.txt. The firmware clears the flag at that
 * boot, so any later reset starts from config.txt again.
 *
 * The request goes to the firmware through /dev/vcio (mailbox property
 * interface, tag SET_REBOOT_FLAGS). The kernel keeps the flag when it reboots.
 */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define IOCTL_MBOX_PROPERTY _IOWR(100, 0, char *)
#define TAG_SET_REBOOT_FLAGS 0x00038064
#define REBOOT_FLAG_TRYBOOT 0x1
#define RESPONSE_SUCCESS 0x80000000

int main(void)
{
    uint32_t msg[7] __attribute__((aligned(16))) = {
        sizeof(msg), 0,
        TAG_SET_REBOOT_FLAGS, 4, 0, REBOOT_FLAG_TRYBOOT,
        0,
    };
    int fd = open("/dev/vcio", O_RDWR);

    if (fd < 0 || ioctl(fd, IOCTL_MBOX_PROPERTY, msg) < 0) {
        perror("oraspi-tryboot: /dev/vcio");
        return 1;
    }
    close(fd);
    /* The firmware marks a tag that it knows: an older one without tryboot leaves it as it was sent. */
    if (msg[1] != RESPONSE_SUCCESS || !(msg[4] & RESPONSE_SUCCESS)) {
        fprintf(stderr, "oraspi-tryboot: the firmware did not accept the request\n");
        return 1;
    }
    return 0;
}
