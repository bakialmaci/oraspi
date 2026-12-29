/* pizero: the peripherals of the Raspberry Pi Zero W. See pizero.h. */
#define _GNU_SOURCE
#include "pizero.h"

#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#include <linux/gpio.h>
#include <linux/i2c-dev.h>
#include <linux/i2c.h>
#include <linux/spi/spidev.h>

volatile uint32_t *pz_gpio;
static volatile uint32_t *timer, *pwm, *clk;

/* Register numbers (offset / 4). */
enum { GPPUD = 37, GPPUDCLK = 38 };
enum { TIMER_LO = 1, TIMER_HI = 2 };
enum { PWM_CTL = 0, PWM_RNG1 = 4, PWM_DAT1 = 5, PWM_RNG2 = 8, PWM_DAT2 = 9 };
enum { CM_PWMCTL = 40, CM_PWMDIV = 41 };

#define CM_PASSWORD 0x5a000000u
#define CM_BUSY 0x80u
#define CM_ENABLE 0x10u
#define CM_PLLD 6u
/* PLLD is 500 MHz. Divided by 2 for the PWM. */
#define PWM_CLOCK_HZ 250000000.0

static void *map(int fd, off_t base)
{
    void *p = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, base);

    return p == MAP_FAILED ? NULL : p;
}

/* Where the peripherals are: 0x20000000 on the Zero, from the device tree. */
static off_t peripheral_base(void)
{
    unsigned char b[8];
    off_t base = 0x20000000;
    int fd = open("/proc/device-tree/soc/ranges", O_RDONLY | O_CLOEXEC);

    if (fd >= 0) {
        if (read(fd, b, 8) == 8)
            base = (off_t)b[4] << 24 | b[5] << 16 | b[6] << 8 | b[7];
        close(fd);
    }
    return base;
}

int pz_init(void)
{
    off_t base;
    int fd;

    if (pz_gpio)
        return 0;
    fd = open("/dev/mem", O_RDWR | O_SYNC | O_CLOEXEC);
    if (fd < 0)
        return -1;
    base = peripheral_base();
    timer = map(fd, base + 0x003000);
    clk = map(fd, base + 0x101000);
    pwm = map(fd, base + 0x20c000);
    pz_gpio = map(fd, base + 0x200000);
    close(fd);
    if (!timer || !clk || !pwm || !pz_gpio) {
        pz_gpio = NULL;
        return -1;
    }
    return 0;
}

/* ---- Time ---- */

uint64_t pz_micros(void)
{
    uint32_t hi, lo;

    do {
        hi = timer[TIMER_HI];
        lo = timer[TIMER_LO];
    } while (hi != timer[TIMER_HI]);
    return (uint64_t)hi << 32 | lo;
}

void pz_delay_us(unsigned us)
{
    uint32_t start = timer[TIMER_LO];

    if (us > 300) {
        struct timespec ts = { (us - 200) / 1000000, (us - 200) % 1000000 * 1000L };

        nanosleep(&ts, NULL);
    }
    while (timer[TIMER_LO] - start < us)
        ;
}

/* ---- GPIO ---- */

void pz_gpio_mode(unsigned pin, int mode)
{
    volatile uint32_t *reg = &pz_gpio[pin / 10];
    unsigned shift = pin % 10 * 3;

    *reg = (*reg & ~(7u << shift)) | ((uint32_t)mode & 7) << shift;
}

int pz_gpio_get_mode(unsigned pin)
{
    return pz_gpio[pin / 10] >> pin % 10 * 3 & 7;
}

void pz_gpio_pull(unsigned pin, int pull)
{
    if (pull < 0)
        return;
    /* The chip takes the setting on a clock pulse of 150 cycles or more. */
    pz_gpio[GPPUD] = pull;
    pz_delay_us(5);
    pz_gpio[GPPUDCLK + (pin >> 5)] = 1u << (pin & 31);
    pz_delay_us(5);
    pz_gpio[GPPUD] = 0;
    pz_gpio[GPPUDCLK + (pin >> 5)] = 0;
}

void pz_gpio_pulse(unsigned pin, unsigned us)
{
    uint32_t start = timer[TIMER_LO];

    pz_gpio_write(pin, 1);
    while (timer[TIMER_LO] - start < us)
        ;
    pz_gpio_write(pin, 0);
}

long pz_gpio_pulse_in(unsigned pin, int level, unsigned timeout_us)
{
    uint32_t start = timer[TIMER_LO];

    level = !!level;
    /* The end of a pulse that is running, then the start of the next one. */
    while (pz_gpio_read(pin) == level)
        if (timer[TIMER_LO] - start > timeout_us)
            return -1;
    while (pz_gpio_read(pin) != level)
        if (timer[TIMER_LO] - start > timeout_us)
            return -1;
    start = timer[TIMER_LO];
    while (pz_gpio_read(pin) == level)
        if (timer[TIMER_LO] - start > timeout_us)
            return -1;
    return (long)(timer[TIMER_LO] - start);
}

int pz_gpio_watch(unsigned pin, int edges, int pull, unsigned debounce_us)
{
    struct gpio_v2_line_request req;
    int chip, err;

    memset(&req, 0, sizeof req);
    req.offsets[0] = pin;
    req.num_lines = 1;
    strcpy(req.consumer, "pizero");
    req.config.flags = GPIO_V2_LINE_FLAG_INPUT;
    if (edges & PZ_RISING)
        req.config.flags |= GPIO_V2_LINE_FLAG_EDGE_RISING;
    if (edges & PZ_FALLING)
        req.config.flags |= GPIO_V2_LINE_FLAG_EDGE_FALLING;
    if (pull == PZ_PULL_UP)
        req.config.flags |= GPIO_V2_LINE_FLAG_BIAS_PULL_UP;
    else if (pull == PZ_PULL_DOWN)
        req.config.flags |= GPIO_V2_LINE_FLAG_BIAS_PULL_DOWN;
    else if (pull == PZ_PULL_OFF)
        req.config.flags |= GPIO_V2_LINE_FLAG_BIAS_DISABLED;
    if (debounce_us) {
        req.config.num_attrs = 1;
        req.config.attrs[0].mask = 1;
        req.config.attrs[0].attr.id = GPIO_V2_LINE_ATTR_ID_DEBOUNCE;
        req.config.attrs[0].attr.debounce_period_us = debounce_us;
    }
    chip = open("/dev/gpiochip0", O_RDONLY | O_CLOEXEC);
    if (chip < 0)
        return -1;
    err = ioctl(chip, GPIO_V2_GET_LINE_IOCTL, &req);
    close(chip);
    return err < 0 ? -1 : req.fd;
}

int pz_gpio_event(int fd, int timeout_ms, uint64_t *time_ns)
{
    struct pollfd p = { fd, POLLIN, 0 };
    struct gpio_v2_line_event ev;
    int n = poll(&p, 1, timeout_ms);

    if (n <= 0)
        return n;
    if (read(fd, &ev, sizeof ev) != sizeof ev)
        return -1;
    if (time_ns)
        *time_ns = ev.timestamp_ns;
    return ev.id == GPIO_V2_LINE_EVENT_RISING_EDGE ? PZ_RISING : PZ_FALLING;
}

/* ---- PWM ---- */

/* The channel (0 or 1) and the pin function of a PWM pin. */
static int pwm_channel(unsigned pin, int *alt)
{
    switch (pin) {
    case 12: *alt = PZ_ALT0; return 0;
    case 13: *alt = PZ_ALT0; return 1;
    case 18: *alt = PZ_ALT5; return 0;
    case 19: *alt = PZ_ALT5; return 1;
    }
    errno = EINVAL;
    return -1;
}

static void cm_wait(uint32_t busy)
{
    uint32_t start = timer[TIMER_LO];

    while ((clk[CM_PWMCTL] & CM_BUSY) != busy && timer[TIMER_LO] - start < 1000)
        ;
}

/* Start the PWM clock, unless it runs as needed: both channels share it. */
static void pwm_clock(void)
{
    uint32_t ctl;

    if ((clk[CM_PWMCTL] & (CM_BUSY | CM_ENABLE | 0xf)) == (CM_BUSY | CM_ENABLE | CM_PLLD) &&
        (clk[CM_PWMDIV] & 0xffffff) == 2u << 12)
        return;
    ctl = pwm[PWM_CTL];
    pwm[PWM_CTL] = 0;
    clk[CM_PWMCTL] = CM_PASSWORD | CM_PLLD;
    cm_wait(0);
    clk[CM_PWMDIV] = CM_PASSWORD | 2u << 12;
    clk[CM_PWMCTL] = CM_PASSWORD | CM_PLLD;
    pz_delay_us(10);
    clk[CM_PWMCTL] = CM_PASSWORD | CM_ENABLE | CM_PLLD;
    cm_wait(CM_BUSY);
    pwm[PWM_CTL] = ctl;
}

static uint32_t pwm_data(double duty, uint32_t range)
{
    if (duty <= 0)
        return 0;
    if (duty >= 1)
        return range;
    return (uint32_t)(duty * range + 0.5);
}

int pz_pwm_start(unsigned pin, double hz, double duty)
{
    int alt, ch = pwm_channel(pin, &alt);
    uint32_t range;

    if (ch < 0)
        return -1;
    if (hz < 0.1 || hz > PWM_CLOCK_HZ / 2) {
        errno = EINVAL;
        return -1;
    }
    pwm_clock();
    range = (uint32_t)(PWM_CLOCK_HZ / hz + 0.5);
    pwm[ch ? PWM_RNG2 : PWM_RNG1] = range;
    pwm[ch ? PWM_DAT2 : PWM_DAT1] = pwm_data(duty, range);
    pz_gpio_mode(pin, alt);
    /* Mark-space mode and enable, for this channel only. */
    pwm[PWM_CTL] = (pwm[PWM_CTL] & ~(0xffu << ch * 8)) | 0x81u << ch * 8;
    pz_delay_us(10);
    return 0;
}

int pz_pwm_duty(unsigned pin, double duty)
{
    int alt, ch = pwm_channel(pin, &alt);

    if (ch < 0)
        return -1;
    pwm[ch ? PWM_DAT2 : PWM_DAT1] = pwm_data(duty, pwm[ch ? PWM_RNG2 : PWM_RNG1]);
    return 0;
}

int pz_pwm_stop(unsigned pin)
{
    int alt, ch = pwm_channel(pin, &alt);

    if (ch < 0)
        return -1;
    pwm[PWM_CTL] &= ~(0xffu << ch * 8);
    pz_delay_us(10);
    pz_gpio_mode(pin, PZ_IN);
    return 0;
}

/* ---- I2C ---- */

int pz_i2c_open(int bus)
{
    char path[32];

    snprintf(path, sizeof path, "/dev/i2c-%d", bus);
    return open(path, O_RDWR | O_CLOEXEC);
}

int pz_i2c_transfer(int fd, int addr, const void *tx, size_t ntx, void *rx, size_t nrx)
{
    struct i2c_msg msg[2];
    struct i2c_rdwr_ioctl_data data = { msg, 0 };

    if (ntx) {
        msg[data.nmsgs].addr = addr;
        msg[data.nmsgs].flags = 0;
        msg[data.nmsgs].len = ntx;
        msg[data.nmsgs++].buf = (void *)tx;
    }
    if (nrx) {
        msg[data.nmsgs].addr = addr;
        msg[data.nmsgs].flags = I2C_M_RD;
        msg[data.nmsgs].len = nrx;
        msg[data.nmsgs++].buf = rx;
    }
    if (!data.nmsgs) {
        errno = EINVAL;
        return -1;
    }
    return ioctl(fd, I2C_RDWR, &data) < 0 ? -1 : 0;
}

int pz_i2c_probe(int fd, int addr)
{
    unsigned char byte;

    return pz_i2c_transfer(fd, addr, NULL, 0, &byte, 1) == 0;
}

/* ---- SPI ---- */

int pz_spi_open(int bus, int cs, unsigned hz, int mode)
{
    char path[32];
    uint8_t m = mode, bits = 8;
    int fd;

    snprintf(path, sizeof path, "/dev/spidev%d.%d", bus, cs);
    fd = open(path, O_RDWR | O_CLOEXEC);
    if (fd < 0)
        return -1;
    if (ioctl(fd, SPI_IOC_WR_MODE, &m) < 0 || ioctl(fd, SPI_IOC_WR_BITS_PER_WORD, &bits) < 0 ||
        ioctl(fd, SPI_IOC_WR_MAX_SPEED_HZ, &hz) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

int pz_spi_transfer(int fd, const void *tx, void *rx, size_t n)
{
    struct spi_ioc_transfer t;

    memset(&t, 0, sizeof t);
    t.tx_buf = (uintptr_t)tx;
    t.rx_buf = (uintptr_t)rx;
    t.len = n;
    return ioctl(fd, SPI_IOC_MESSAGE(1), &t) < 0 ? -1 : 0;
}

/* ---- Serial port ---- */

/*
 * The kernel's termios2, which takes any speed. It is written out here
 * because its header does not go together with the one of the C library.
 */
struct pz_termios2 {
    unsigned c_iflag, c_oflag, c_cflag, c_lflag;
    unsigned char c_line, c_cc[19];
    unsigned c_ispeed, c_ospeed;
};
#define PZ_TCSETS2 _IOW('T', 0x2b, struct pz_termios2)
#define PZ_CS8 060
#define PZ_CREAD 0200
#define PZ_CLOCAL 04000
#define PZ_BOTHER 010000
#define PZ_VMIN 6

int pz_uart_open(const char *dev, unsigned baud)
{
    struct pz_termios2 t;
    int fd = open(dev, O_RDWR | O_NOCTTY | O_CLOEXEC);

    if (fd < 0)
        return -1;
    memset(&t, 0, sizeof t);
    t.c_cflag = PZ_CS8 | PZ_CREAD | PZ_CLOCAL | PZ_BOTHER;
    t.c_cc[PZ_VMIN] = 1;
    t.c_ispeed = t.c_ospeed = baud;
    if (ioctl(fd, PZ_TCSETS2, &t) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

/* ---- Board ---- */

static int read_number(const char *path, double *value)
{
    char buf[32];
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n;

    if (fd < 0)
        return -1;
    n = read(fd, buf, sizeof buf - 1);
    close(fd);
    if (n <= 0)
        return -1;
    buf[n] = 0;
    *value = atof(buf);
    return 0;
}

static int write_text(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    ssize_t n;

    if (fd < 0)
        return -1;
    n = write(fd, text, strlen(text));
    close(fd);
    return n < 0 ? -1 : 0;
}

double pz_temperature(void)
{
    double milli;

    if (read_number("/sys/class/thermal/thermal_zone0/temp", &milli) < 0)
        return -1;
    return milli / 1000;
}

int pz_led(int on)
{
    if (on < 0)
        return write_text("/sys/class/leds/ACT/trigger", "mmc0");
    if (write_text("/sys/class/leds/ACT/trigger", "none") < 0)
        return -1;
    return write_text("/sys/class/leds/ACT/brightness", on ? "1" : "0");
}

int pz_throttled(void)
{
    /* Firmware property "get throttled": size, request, tag, value size, request, value, end. */
    uint32_t msg[7] = { sizeof msg, 0, 0x00030046, 4, 0, 0, 0 };
    int fd = open("/dev/vcio", O_RDONLY | O_CLOEXEC);
    int err;

    if (fd < 0)
        return -1;
    err = ioctl(fd, _IOWR(100, 0, char *), msg);
    close(fd);
    return err < 0 ? -1 : (int)(msg[5] & 0xf000f);
}

int pz_w1_temperature(const char *id, double *celsius)
{
    char path[80];
    glob_t g;
    double milli;
    int err;

    snprintf(path, sizeof path, "/sys/bus/w1/devices/%s/temperature", id ? id : "28-*");
    if (glob(path, 0, NULL, &g) != 0) {
        errno = ENODEV;
        return -1;
    }
    err = read_number(g.gl_pathv[0], &milli);
    globfree(&g);
    if (err < 0)
        return -1;
    *celsius = milli / 1000;
    return 0;
}
