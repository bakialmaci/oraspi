/*
 * Add partition 4 of the SD card over the free space after the last
 * partition, and tell the running kernel about it. The other partitions stay
 * mounted. "dev" calls it once, to make the /data partition.
 *
 * If the partition table has a partition 4 already, only the kernel is told.
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/blkpg.h>
#include <linux/fs.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define DISK "/dev/mmcblk0"
#define ALIGN 8192u /* sectors: 4 MiB, as in oraspi.wks.in */

static uint32_t get32(const unsigned char *p)
{
    return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24;
}

static void put32(unsigned char *p, uint32_t v)
{
    p[0] = v;
    p[1] = v >> 8;
    p[2] = v >> 16;
    p[3] = v >> 24;
}

static int fail(const char *what)
{
    fprintf(stderr, "oraspi-datapart: %s\n", what);
    return 1;
}

int main(void)
{
    unsigned char mbr[512], *e, *p4 = mbr + 446 + 3 * 16;
    uint64_t bytes, start, last, end = 0;
    uint32_t size;
    int fd, i;

    fd = open(DISK, O_RDWR | O_CLOEXEC);
    if (fd < 0 || pread(fd, mbr, sizeof(mbr), 0) != sizeof(mbr) ||
        ioctl(fd, BLKGETSIZE64, &bytes) < 0) {
        perror("oraspi-datapart: " DISK);
        return 1;
    }
    if (mbr[510] != 0x55 || mbr[511] != 0xaa)
        return fail(DISK " has no MBR partition table.");

    if (p4[4] == 0) {
        for (i = 0; i < 3; i++) {
            e = mbr + 446 + i * 16;
            if (e[4] == 0 || e[4] == 0x05 || e[4] == 0x0f || e[4] == 0x85)
                return fail("The card does not have the oraspi layout (partitions 1 to 3).");
            if ((uint64_t)get32(e + 8) + get32(e + 12) > end)
                end = (uint64_t)get32(e + 8) + get32(e + 12);
        }
        /* A table that says more than the card holds is damaged: nothing is written by it. */
        if (end > bytes / 512)
            return fail("A partition of the card ends after the end of the card.");
        start = (end + ALIGN - 1) / ALIGN * ALIGN;
        /* An MBR entry ends below 2 TiB. */
        last = bytes / 512;
        if (last > UINT32_MAX)
            last = UINT32_MAX;
        last = last / ALIGN * ALIGN;
        if (last < start + 64 * ALIGN)
            return fail("The card has less than 256 MiB free after partition 3.");
        size = (uint32_t)(last - start);

        memset(p4, 0, 16);
        /* No CHS address: the firmware and Linux use the LBA fields. */
        p4[1] = p4[5] = 0xfe;
        p4[2] = p4[3] = p4[6] = p4[7] = 0xff;
        p4[4] = 0x83;
        put32(p4 + 8, (uint32_t)start);
        put32(p4 + 12, size);
        if (pwrite(fd, mbr, sizeof(mbr), 0) != sizeof(mbr) || fsync(fd) < 0) {
            perror("oraspi-datapart: write " DISK);
            return 1;
        }
    } else if (p4[4] != 0x83) {
        return fail("Partition 4 of the card is not a Linux partition.");
    }

    struct blkpg_partition part = {
        .start = (long long)get32(p4 + 8) * 512,
        .length = (long long)get32(p4 + 12) * 512,
        .pno = 4,
    };
    struct blkpg_ioctl_arg arg = {
        .op = BLKPG_ADD_PARTITION,
        .datalen = sizeof(part),
        .data = &part,
    };
    /* EBUSY: the kernel knows the partition already. */
    if (ioctl(fd, BLKPG, &arg) < 0 && errno != EBUSY) {
        perror("oraspi-datapart: add partition 4");
        return 1;
    }
    close(fd);
    return 0;
}
