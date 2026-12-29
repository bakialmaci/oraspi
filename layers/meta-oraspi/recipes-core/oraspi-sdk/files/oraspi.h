/*
 * oraspi.h: the hardware of the Raspberry Pi Zero W in one file, for C and C++.
 *
 * It holds a name for every pin and bus of the board, the registers of the
 * BCM2835 chip as its datasheet names them, and short functions for GPIO,
 * PWM, I2C, SPI, the serial port, 1-Wire, the watchdog and the board.
 *
 *     #include <oraspi.h>
 *
 *     int main(void)
 *     {
 *         if (oraspi_init() < 0)
 *             return 1;
 *         gpio_mode(GPIO_17, GPIO_OUT);
 *         gpio_write(GPIO_17, 1);
 *
 *         int bus = i2c_open(I2C_1);
 *         uint8_t value;
 *         i2c_read_reg(bus, 0x48, 0x00, &value, 1);
 *         return 0;
 *     }
 *
 * Build: gcc -O2 app.c -loraspi
 *
 * Or with no library at all: write "#define ORASPI_IMPLEMENTATION" before the
 * include in one of your .c files. Then this file is all a program needs.
 *
 * GPIO, PWM and the microsecond clock use the registers of the chip, so a
 * call is a few machine instructions. I2C, SPI, the serial port, edge events
 * and the watchdog use the Linux drivers. The program must run as root.
 *
 * Pin numbers are GPIO numbers (BCM). PIN_11 and the like give the GPIO
 * number at a position of the 40 pin header. Functions return -1 on an
 * error, with errno set. The functions are not made for use from several
 * threads at once.
 *
 * oraspi.py has the same names for Python.
 */
/* The implementation uses Linux calls. In that file, include oraspi.h first. */
#if defined(ORASPI_IMPLEMENTATION) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif

#ifndef ORASPI_H
#define ORASPI_H

#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>
#include <unistd.h>

#ifdef __cplusplus
extern "C" {
#endif

#define ORASPI_VERSION "1.0"

/* ==== The board ==== */

#define BOARD_NAME "Raspberry Pi Zero W"
#define BOARD_SOC "BCM2835"
#define BOARD_HEADER_PINS 40

/* ---- GPIO numbers. GPIO_0 to GPIO_27 are on the header. ---- */

#define GPIO_0 0
#define GPIO_1 1
#define GPIO_2 2
#define GPIO_3 3
#define GPIO_4 4
#define GPIO_5 5
#define GPIO_6 6
#define GPIO_7 7
#define GPIO_8 8
#define GPIO_9 9
#define GPIO_10 10
#define GPIO_11 11
#define GPIO_12 12
#define GPIO_13 13
#define GPIO_14 14
#define GPIO_15 15
#define GPIO_16 16
#define GPIO_17 17
#define GPIO_18 18
#define GPIO_19 19
#define GPIO_20 20
#define GPIO_21 21
#define GPIO_22 22
#define GPIO_23 23
#define GPIO_24 24
#define GPIO_25 25
#define GPIO_26 26
#define GPIO_27 27

/* The last GPIO of the chip, and the last one on the header. */
#define GPIO_MAX 53
#define GPIO_HEADER_MAX 27

/* GPIO on the board itself, not on the header. Leave them to the kernel. */
#define GPIO_WL_ON 41    /* power of the Wi-Fi chip */
#define GPIO_WIFI_CLK 43 /* 32 kHz clock of the Wi-Fi chip */
#define GPIO_BT_ON 45    /* power of the Bluetooth chip */
#define GPIO_HDMI_HPD 46 /* HDMI cable detect, low when a cable is in */
#define GPIO_LED_ACT 47  /* the green LED, on when the pin is low */

/* ---- The 40 pin header: the GPIO number at each position ---- */

/* Pins 1 and 17 are 3.3 V, 2 and 4 are 5 V, and 6, 9, 14, 20, 25, 30, 34 and 39 are ground. */
#define PIN_3 GPIO_2
#define PIN_5 GPIO_3
#define PIN_7 GPIO_4
#define PIN_8 GPIO_14
#define PIN_10 GPIO_15
#define PIN_11 GPIO_17
#define PIN_12 GPIO_18
#define PIN_13 GPIO_27
#define PIN_15 GPIO_22
#define PIN_16 GPIO_23
#define PIN_18 GPIO_24
#define PIN_19 GPIO_10
#define PIN_21 GPIO_9
#define PIN_22 GPIO_25
#define PIN_23 GPIO_11
#define PIN_24 GPIO_8
#define PIN_26 GPIO_7
#define PIN_27 GPIO_0
#define PIN_28 GPIO_1
#define PIN_29 GPIO_5
#define PIN_31 GPIO_6
#define PIN_32 GPIO_12
#define PIN_33 GPIO_13
#define PIN_35 GPIO_19
#define PIN_36 GPIO_16
#define PIN_37 GPIO_26
#define PIN_38 GPIO_20
#define PIN_40 GPIO_21

/* What pin_to_gpio returns for a pin that is not a GPIO. */
#define PIN_GND (-2)
#define PIN_3V3 (-3)
#define PIN_5V (-4)

/* ---- I2C bus 1 (BSC1 in the datasheet). Set the pins to I2C in "oraspi menu". ---- */

#define I2C_1 "/dev/i2c-1"
#define I2C_1_SDA GPIO_2
#define I2C_1_SCL GPIO_3

/* ---- SPI bus 0 (SPI0), with two chip selects. Set the pins to SPI in "oraspi menu". ---- */

#define SPI_0_CS0 "/dev/spidev0.0"
#define SPI_0_CS1 "/dev/spidev0.1"
#define SPI_0_MOSI GPIO_10
#define SPI_0_MISO GPIO_9
#define SPI_0_SCLK GPIO_11
#define SPI_0_CE0 GPIO_8
#define SPI_0_CE1 GPIO_7
/* One transfer can be this long (the kernel default is 4096). */
#define SPI_MAX_TRANSFER 65536

/*
 * ---- The serial port of the header (UART1, the mini UART) ----
 * Set the pins to UART in "oraspi menu" to use it yourself: as "console" it
 * holds the login. UART0 (PL011) is wired to the Bluetooth chip.
 */

#define UART_1 "/dev/ttyS0"
#define UART_1_TX GPIO_14
#define UART_1_RX GPIO_15

/* ---- Hardware PWM: two channels, each on one of two header pins ---- */

#define PWM_0 GPIO_18     /* channel 0 on header pin 12 */
#define PWM_0_ALT GPIO_12 /* channel 0 on header pin 32 */
#define PWM_1 GPIO_19     /* channel 1 on header pin 35 */
#define PWM_1_ALT GPIO_13 /* channel 1 on header pin 33 */
/* The PWM clock: 500 MHz (PLLD) divided by 2. A period has PWM_CLOCK_HZ / hz steps. */
#define PWM_CLOCK_HZ 250000000
#define PWM_MIN_HZ 0.1
#define PWM_MAX_HZ 125000000.0

/* A hobby servo: 50 Hz, and a pulse of 500 to 2500 us for 0 to 180 degrees. */
#define SERVO_HZ 50
#define SERVO_MIN_US 500
#define SERVO_MAX_US 2500

/* ---- Other devices of the board ---- */

#define GPIO_CHIP "/dev/gpiochip0"
#define W1_DEVICES "/sys/bus/w1/devices"
#define LED_ACT "/sys/class/leds/ACT"
#define WATCHDOG "/dev/watchdog"
/* The longest time the watchdog of the chip can wait, in seconds. */
#define WATCHDOG_MAX_S 15
#define BOARD_TEMPERATURE "/sys/class/thermal/thermal_zone0/temp"
#define BOARD_SERIAL "/proc/device-tree/serial-number"

/* ==== BCM2835, from the datasheet "BCM2835 ARM Peripherals" ==== */

/*
 * Where the peripherals are in physical memory. The datasheet gives bus
 * addresses from 0x7E000000, which is the same place.
 */
#define BCM2835_PERI_BASE 0x20000000
#define BCM2835_PERI_BUS 0x7E000000

/* Offset of each block from the base. */
#define ST_BASE 0x003000    /* system timer */
#define DMA_BASE 0x007000
#define IRQ_BASE 0x00B000   /* interrupt controller */
#define PM_BASE 0x100000    /* power management and the watchdog */
#define CM_BASE 0x101000    /* clock manager */
#define GPIO_BASE 0x200000
#define UART0_BASE 0x201000 /* PL011 UART */
#define PCM_BASE 0x203000   /* PCM and I2S audio */
#define SPI0_BASE 0x204000
#define BSC0_BASE 0x205000  /* I2C bus 0 */
#define PWM_BASE 0x20C000
#define BSCSL_BASE 0x214000 /* I2C and SPI slave */
#define AUX_BASE 0x215000   /* mini UART (UART1), SPI1 and SPI2 */
#define EMMC_BASE 0x300000  /* SD card interface */
#define BSC1_BASE 0x804000  /* I2C bus 1 */
#define USB_BASE 0x980000

/* ---- GPIO registers (chapter 6): byte offsets from GPIO_BASE ---- */

#define GPFSEL0 0x00   /* function select: 3 bits for a pin, 10 pins in a register */
#define GPFSEL1 0x04
#define GPFSEL2 0x08
#define GPFSEL3 0x0C
#define GPFSEL4 0x10
#define GPFSEL5 0x14
#define GPSET0 0x1C    /* write 1 to make a pin high */
#define GPSET1 0x20
#define GPCLR0 0x28    /* write 1 to make a pin low */
#define GPCLR1 0x2C
#define GPLEV0 0x34    /* the level of each pin */
#define GPLEV1 0x38
#define GPEDS0 0x40    /* event detect status */
#define GPEDS1 0x44
#define GPREN0 0x4C    /* rising edge detect enable */
#define GPREN1 0x50
#define GPFEN0 0x58    /* falling edge detect enable */
#define GPFEN1 0x5C
#define GPHEN0 0x64    /* high detect enable */
#define GPHEN1 0x68
#define GPLEN0 0x70    /* low detect enable */
#define GPLEN1 0x74
#define GPAREN0 0x7C   /* async rising edge detect enable */
#define GPAREN1 0x80
#define GPAFEN0 0x88   /* async falling edge detect enable */
#define GPAFEN1 0x8C
#define GPPUD 0x94     /* pull up or down, for the pins clocked next */
#define GPPUDCLK0 0x98 /* clock the pull setting into a pin */
#define GPPUDCLK1 0x9C

/* Function select codes of GPFSELn. They are also the modes of gpio_mode. */
#define GPIO_IN 0
#define GPIO_OUT 1
#define GPIO_ALT0 4
#define GPIO_ALT1 5
#define GPIO_ALT2 6
#define GPIO_ALT3 7
#define GPIO_ALT4 3
#define GPIO_ALT5 2

/* Codes of GPPUD. They are also the pulls of gpio_pull. PULL_KEEP changes nothing. */
#define PULL_KEEP (-1)
#define PULL_OFF 0
#define PULL_DOWN 1
#define PULL_UP 2

/* ---- System timer (chapter 12): a counter of microseconds ---- */

#define ST_CS 0x00
#define ST_CLO 0x04 /* the low 32 bits of the counter */
#define ST_CHI 0x08 /* the high 32 bits */
#define ST_C0 0x0C
#define ST_C1 0x10
#define ST_C2 0x14
#define ST_C3 0x18

/* ---- PWM (chapter 9) ---- */

#define PWM_CTL 0x00
#define PWM_STA 0x04
#define PWM_DMAC 0x08
#define PWM_RNG1 0x10 /* steps in a period of channel 0 */
#define PWM_DAT1 0x14 /* steps that are high */
#define PWM_FIF1 0x18
#define PWM_RNG2 0x20 /* the same for channel 1 */
#define PWM_DAT2 0x24

/* Bits of PWM_CTL for channel 0. Channel 1 has the same bits 8 higher. */
#define PWM_CTL_PWEN 0x01 /* channel on */
#define PWM_CTL_MODE 0x02 /* serialiser mode */
#define PWM_CTL_RPTL 0x04
#define PWM_CTL_SBIT 0x08
#define PWM_CTL_POLA 0x10 /* output upside down */
#define PWM_CTL_USEF 0x20 /* use the FIFO */
#define PWM_CTL_CLRF 0x40
#define PWM_CTL_MSEN 0x80 /* mark-space: one pulse in a period */

/* ---- Clock manager (chapter 6.3, and the PWM clock at 0xA0) ---- */

#define CM_GP0CTL 0x70
#define CM_GP0DIV 0x74
#define CM_GP1CTL 0x78
#define CM_GP1DIV 0x7C
#define CM_GP2CTL 0x80
#define CM_GP2DIV 0x84
#define CM_PCMCTL 0x98
#define CM_PCMDIV 0x9C
#define CM_PWMCTL 0xA0
#define CM_PWMDIV 0xA4

/* Every write to a clock manager register needs this in the top byte. */
#define CM_PASSWD 0x5A000000
#define CM_CTL_ENAB 0x10
#define CM_CTL_KILL 0x20
#define CM_CTL_BUSY 0x80
/* Clock sources, in the low 4 bits of a CTL register. */
#define CM_SRC_OSC 1  /* the 19.2 MHz crystal */
#define CM_SRC_PLLA 4
#define CM_SRC_PLLC 5
#define CM_SRC_PLLD 6 /* 500 MHz */
#define CM_SRC_HDMI 7
/* The whole part of a divider is in bits 12 to 23 of a DIV register. */
#define CM_DIV_INT_SHIFT 12

/* ==== Functions ==== */

/*
 * Map the registers. Call it once, before the GPIO, PWM and time functions.
 *
 * With ORASPI_MEM=FILE in the environment, FILE takes the place of the chip:
 * the registers are plain memory, so a program can be tested on a PC.
 */
int oraspi_init(void);

/*
 * The mapped registers, as 32 bit words: use REG32(oraspi_gpio, GPSET0).
 * They are NULL before oraspi_init. oraspi_timer is also NULL with ORASPI_MEM.
 */
extern volatile uint32_t *oraspi_gpio;
extern volatile uint32_t *oraspi_timer;
extern volatile uint32_t *oraspi_pwm;
extern volatile uint32_t *oraspi_clock;

#define REG32(block, offset) ((block)[(offset) / 4])

/* ---- GPIO ---- */

void gpio_mode(unsigned pin, int mode);
int gpio_get_mode(unsigned pin);
void gpio_pull(unsigned pin, int pull);

static inline void gpio_write(unsigned pin, int value)
{
    oraspi_gpio[(value ? GPSET0 : GPCLR0) / 4 + (pin >> 5)] = 1u << (pin & 31);
}

static inline int gpio_read(unsigned pin)
{
    return (oraspi_gpio[GPLEV0 / 4 + (pin >> 5)] >> (pin & 31)) & 1;
}

static inline void gpio_toggle(unsigned pin)
{
    gpio_write(pin, !gpio_read(pin));
}

/* GPIO 0 to 31 in one access: one bit for each pin. */
static inline void gpio_set_mask(uint32_t mask)
{
    oraspi_gpio[GPSET0 / 4] = mask;
}

static inline void gpio_clear_mask(uint32_t mask)
{
    oraspi_gpio[GPCLR0 / 4] = mask;
}

static inline uint32_t gpio_read_all(void)
{
    return oraspi_gpio[GPLEV0 / 4];
}

/* High for a number of microseconds, then low. Does not sleep. */
void gpio_pulse(unsigned pin, unsigned us);
/* The length in microseconds of the next pulse at a level. -1 on a timeout. */
long gpio_pulse_in(unsigned pin, int level, unsigned timeout_us);

/*
 * Edge events from the kernel: the program sleeps until the pin changes.
 * gpio_watch makes the pin an input and returns a file descriptor (close it
 * to stop). gpio_wait waits and returns EDGE_RISING or EDGE_FALLING, or 0 on
 * a timeout. timeout_ms -1 waits without end. time_ns may be NULL.
 */
#define EDGE_RISING 1
#define EDGE_FALLING 2
#define EDGE_BOTH 3

int gpio_watch(unsigned pin, int edges, int pull, unsigned debounce_us);
int gpio_wait(int fd, int timeout_ms, uint64_t *time_ns);

/* The GPIO number at a header position (1 to 40), or PIN_GND, PIN_3V3 or PIN_5V. */
int pin_to_gpio(unsigned position);
/* The header position of a GPIO, or 0 when it is not on the header. */
int gpio_to_pin(unsigned pin);
/* The datasheet name of what a pin does in a mode, like "SDA1". NULL when it has none. */
const char *gpio_alt_name(unsigned pin, int mode);
/* The pull a pin has after a reset: PULL_UP for GPIO 0 to 8, PULL_DOWN for the others. */
int gpio_reset_pull(unsigned pin);
/* The name of the kernel driver that holds a pin, "" when none does. */
int gpio_consumer(unsigned pin, char *name, size_t size);

/* ---- Time ---- */

/* Microseconds since the board started, from the timer of the chip. */
uint64_t micros(void);
uint64_t millis(void);
/* Exact wait. It sleeps for most of a long wait and spins for the end. */
void delay_us(unsigned us);
void delay_ms(unsigned ms);

/* ---- PWM: hardware PWM on PWM_0, PWM_0_ALT, PWM_1 or PWM_1_ALT ---- */

/* duty is 0.0 to 1.0. The two pins of a channel carry the same signal. */
int pwm_start(unsigned pin, double hz, double duty);
int pwm_duty(unsigned pin, double duty);
int pwm_stop(unsigned pin);
/* Turn a servo to 0 to 180 degrees. Starts the PWM when needed. */
int servo_write(unsigned pin, double degrees);

/* ---- I2C: i2c_open(I2C_1) ---- */

int i2c_open(const char *dev);
/* Write ntx bytes, then read nrx bytes, with no stop in between. Either may be 0. */
int i2c_transfer(int fd, int addr, const void *tx, size_t ntx, void *rx, size_t nrx);
int i2c_write(int fd, int addr, const void *data, size_t n);
int i2c_read(int fd, int addr, void *data, size_t n);
/* A register of a device: the register number is sent first. At most 255 bytes in a write. */
int i2c_read_reg(int fd, int addr, uint8_t reg, void *data, size_t n);
int i2c_write_reg(int fd, int addr, uint8_t reg, const void *data, size_t n);
/* 1 when a device answers at the address. */
int i2c_probe(int fd, int addr);
/* The addresses that answer, 0x08 to 0x77. Returns how many: found has room for 112. */
int i2c_scan(int fd, uint8_t *found);

static inline int i2c_close(int fd)
{
    return close(fd);
}

/* ---- SPI: spi_open(SPI_0_CS0, 1000000, 0) ---- */

/* mode is 0 to 3: clock polarity in bit 1, clock phase in bit 0. */
int spi_open(const char *dev, unsigned hz, int mode);
/* Send and receive n bytes at once. tx or rx may be NULL. At most SPI_MAX_TRANSFER bytes. */
int spi_transfer(int fd, const void *tx, void *rx, size_t n);

static inline int spi_write(int fd, const void *data, size_t n)
{
    return spi_transfer(fd, data, NULL, n);
}

static inline int spi_read(int fd, void *data, size_t n)
{
    return spi_transfer(fd, NULL, data, n);
}

static inline int spi_close(int fd)
{
    return close(fd);
}

/* ---- Serial port: uart_open(UART_1, 115200) ---- */

/* Open a port raw, 8N1, at any speed. */
int uart_open(const char *dev, unsigned baud);
/* Up to n bytes. Waits for the first one, for timeout_ms at most (-1: without end). 0 on a timeout. */
ssize_t uart_read(int fd, void *data, size_t n, int timeout_ms);

static inline ssize_t uart_write(int fd, const void *data, size_t n)
{
    return write(fd, data, n);
}

static inline int uart_close(int fd)
{
    return close(fd);
}

/* ---- 1-Wire ---- */

/* A DS18B20 sensor. id is like "28-0123456789ab", or NULL for the first one. */
int w1_temperature(const char *id, double *celsius);

/* ---- Watchdog: the board restarts when the program stops feeding it ---- */

/* Start it with a time of 1 to WATCHDOG_MAX_S seconds. Returns the time that was set. */
int watchdog_start(int seconds);
int watchdog_feed(void);
/* Stop it. Without this, the board restarts when the program ends. */
int watchdog_stop(void);

/* ---- Board ---- */

/* Temperature of the chip in degrees Celsius. */
double board_temperature(void);
/* Power state bits. 0 when all is good. */
#define BOARD_UNDERVOLTAGE 0x1       /* the supply is under 4.63 V now */
#define BOARD_THROTTLED 0x4          /* the chip is slowed down now */
#define BOARD_WAS_UNDERVOLTAGE 0x10000 /* the same, at some time since the start */
#define BOARD_WAS_THROTTLED 0x40000
int board_throttled(void);
/* The serial number of the board, 16 hex digits: a fixed name for one device. */
int board_serial(char *serial, size_t size);
/* The green LED: 1 on, 0 off, -1 back to what the kernel shows on it. */
int led_set(int on);

#ifdef __cplusplus
}
#endif

#endif /* ORASPI_H */

/* ==== Implementation ==== */

#if defined(ORASPI_IMPLEMENTATION) && !defined(ORASPI_IMPLEMENTATION_DONE)
#define ORASPI_IMPLEMENTATION_DONE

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

#include <linux/gpio.h>
#include <linux/i2c-dev.h>
#include <linux/i2c.h>
#include <linux/spi/spidev.h>
#include <linux/watchdog.h>

#ifdef __cplusplus
extern "C" {
#endif

volatile uint32_t *oraspi_gpio;
volatile uint32_t *oraspi_timer;
volatile uint32_t *oraspi_pwm;
volatile uint32_t *oraspi_clock;

/* The size of the file that takes the place of the chip (ORASPI_MEM). */
#define ORASPI_MEM_SIZE 0x1000000

static volatile uint32_t *oraspi_map(int fd, off_t offset)
{
    void *p = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, offset);

    return p == MAP_FAILED ? NULL : (volatile uint32_t *)p;
}

/*
 * Where the peripherals are, from the device tree: BCM2835_PERI_BASE on the
 * Zero. 0 when there is no such device tree: this is then not a Raspberry Pi,
 * and its memory must not be written.
 */
static off_t oraspi_peri_base(void)
{
    unsigned char b[8];
    off_t base = 0;
    int fd = open("/proc/device-tree/soc/ranges", O_RDONLY | O_CLOEXEC);

    if (fd >= 0) {
        if (read(fd, b, 8) == 8)
            base = (off_t)b[4] << 24 | b[5] << 16 | b[6] << 8 | b[7];
        close(fd);
    }
    return base;
}

int oraspi_init(void)
{
    const char *file = getenv("ORASPI_MEM");
    volatile uint32_t *timer;
    off_t base = 0;
    int fd;

    if (oraspi_gpio)
        return 0;
    if (file && !*file)
        file = NULL;
    if (file) {
        fd = open(file, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
        if (fd >= 0 && ftruncate(fd, ORASPI_MEM_SIZE) < 0) {
            close(fd);
            return -1;
        }
    } else {
        base = oraspi_peri_base();
        if (!base) {
            errno = ENODEV;
            return -1;
        }
        fd = open("/dev/mem", O_RDWR | O_SYNC | O_CLOEXEC);
    }
    if (fd < 0)
        return -1;
    timer = oraspi_map(fd, base + ST_BASE);
    oraspi_clock = oraspi_map(fd, base + CM_BASE);
    oraspi_pwm = oraspi_map(fd, base + PWM_BASE);
    oraspi_gpio = oraspi_map(fd, base + GPIO_BASE);
    close(fd);
    if (!timer || !oraspi_clock || !oraspi_pwm || !oraspi_gpio) {
        if (timer)
            munmap((void *)timer, 4096);
        if (oraspi_clock)
            munmap((void *)oraspi_clock, 4096);
        if (oraspi_pwm)
            munmap((void *)oraspi_pwm, 4096);
        if (oraspi_gpio)
            munmap((void *)oraspi_gpio, 4096);
        oraspi_gpio = oraspi_pwm = oraspi_clock = NULL;
        return -1;
    }
    /* The counter in a file does not count: the clock of the kernel is used. */
    oraspi_timer = file ? NULL : timer;
    return 0;
}

/* ---- Time ---- */

static uint64_t oraspi_kernel_us(void)
{
    struct timespec ts;

    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000u + (uint64_t)ts.tv_nsec / 1000u;
}

/* The low 32 bits of the microsecond counter: enough to time up to 71 minutes. */
static inline uint32_t oraspi_now(void)
{
    return oraspi_timer ? oraspi_timer[ST_CLO / 4] : (uint32_t)oraspi_kernel_us();
}

uint64_t micros(void)
{
    uint32_t hi, lo;

    if (!oraspi_timer)
        return oraspi_kernel_us();
    do {
        hi = oraspi_timer[ST_CHI / 4];
        lo = oraspi_timer[ST_CLO / 4];
    } while (hi != oraspi_timer[ST_CHI / 4]);
    return (uint64_t)hi << 32 | lo;
}

uint64_t millis(void)
{
    return micros() / 1000u;
}

void delay_us(unsigned us)
{
    uint32_t start;

    /* A very long wait in parts: the 32 bit counter must not come round to the start. */
    while (us > 4000000000u) {
        delay_us(4000000000u);
        us -= 4000000000u;
    }
    start = oraspi_now();
    if (us > 300) {
        struct timespec ts;

        ts.tv_sec = (us - 200) / 1000000u;
        ts.tv_nsec = (long)((us - 200) % 1000000u) * 1000L;
        nanosleep(&ts, NULL);
    }
    while (oraspi_now() - start < us)
        ;
}

void delay_ms(unsigned ms)
{
    while (ms > 4000000u) {
        delay_us(4000000000u);
        ms -= 4000000u;
    }
    delay_us(ms * 1000u);
}

/* ---- GPIO ---- */

void gpio_mode(unsigned pin, int mode)
{
    volatile uint32_t *reg = &oraspi_gpio[GPFSEL0 / 4 + pin / 10];
    unsigned shift = pin % 10 * 3;

    *reg = (*reg & ~(7u << shift)) | ((uint32_t)mode & 7u) << shift;
}

int gpio_get_mode(unsigned pin)
{
    return (int)(oraspi_gpio[GPFSEL0 / 4 + pin / 10] >> pin % 10 * 3 & 7u);
}

void gpio_pull(unsigned pin, int pull)
{
    if (pull < 0)
        return;
    /* The chip takes the setting on a clock pulse of 150 cycles or more. */
    oraspi_gpio[GPPUD / 4] = (uint32_t)pull;
    delay_us(5);
    oraspi_gpio[GPPUDCLK0 / 4 + (pin >> 5)] = 1u << (pin & 31);
    delay_us(5);
    oraspi_gpio[GPPUD / 4] = 0;
    oraspi_gpio[GPPUDCLK0 / 4 + (pin >> 5)] = 0;
}

void gpio_pulse(unsigned pin, unsigned us)
{
    uint32_t start = oraspi_now();

    gpio_write(pin, 1);
    while (oraspi_now() - start < us)
        ;
    gpio_write(pin, 0);
}

long gpio_pulse_in(unsigned pin, int level, unsigned timeout_us)
{
    uint32_t start = oraspi_now();

    level = !!level;
    /* The end of a pulse that is running, then the start of the next one. */
    while (gpio_read(pin) == level)
        if (oraspi_now() - start > timeout_us)
            return -1;
    while (gpio_read(pin) != level)
        if (oraspi_now() - start > timeout_us)
            return -1;
    start = oraspi_now();
    while (gpio_read(pin) == level)
        if (oraspi_now() - start > timeout_us)
            return -1;
    return (long)(oraspi_now() - start);
}

int gpio_watch(unsigned pin, int edges, int pull, unsigned debounce_us)
{
    struct gpio_v2_line_request req;
    int chip, err;

    memset(&req, 0, sizeof req);
    req.offsets[0] = pin;
    req.num_lines = 1;
    strcpy(req.consumer, "oraspi");
    req.config.flags = GPIO_V2_LINE_FLAG_INPUT;
    if (edges & EDGE_RISING)
        req.config.flags |= GPIO_V2_LINE_FLAG_EDGE_RISING;
    if (edges & EDGE_FALLING)
        req.config.flags |= GPIO_V2_LINE_FLAG_EDGE_FALLING;
    if (pull == PULL_UP)
        req.config.flags |= GPIO_V2_LINE_FLAG_BIAS_PULL_UP;
    else if (pull == PULL_DOWN)
        req.config.flags |= GPIO_V2_LINE_FLAG_BIAS_PULL_DOWN;
    else if (pull == PULL_OFF)
        req.config.flags |= GPIO_V2_LINE_FLAG_BIAS_DISABLED;
    if (debounce_us) {
        req.config.num_attrs = 1;
        req.config.attrs[0].mask = 1;
        req.config.attrs[0].attr.id = GPIO_V2_LINE_ATTR_ID_DEBOUNCE;
        req.config.attrs[0].attr.debounce_period_us = debounce_us;
    }
    chip = open(GPIO_CHIP, O_RDONLY | O_CLOEXEC);
    if (chip < 0)
        return -1;
    err = ioctl(chip, GPIO_V2_GET_LINE_IOCTL, &req);
    close(chip);
    return err < 0 ? -1 : req.fd;
}

int gpio_wait(int fd, int timeout_ms, uint64_t *time_ns)
{
    struct pollfd p;
    struct gpio_v2_line_event ev;
    int n;

    p.fd = fd;
    p.events = POLLIN;
    p.revents = 0;
    n = poll(&p, 1, timeout_ms);
    if (n <= 0)
        return n;
    if (read(fd, &ev, sizeof ev) != (ssize_t)sizeof ev)
        return -1;
    if (time_ns)
        *time_ns = ev.timestamp_ns;
    return ev.id == GPIO_V2_LINE_EVENT_RISING_EDGE ? EDGE_RISING : EDGE_FALLING;
}

static const signed char oraspi_header[BOARD_HEADER_PINS] = {
    PIN_3V3, PIN_5V,  GPIO_2,  PIN_5V,  GPIO_3,  PIN_GND, GPIO_4,  GPIO_14, PIN_GND, GPIO_15,
    GPIO_17, GPIO_18, GPIO_27, PIN_GND, GPIO_22, GPIO_23, PIN_3V3, GPIO_24, GPIO_10, PIN_GND,
    GPIO_9,  GPIO_25, GPIO_11, GPIO_8,  PIN_GND, GPIO_7,  GPIO_0,  GPIO_1,  GPIO_5,  PIN_GND,
    GPIO_6,  GPIO_12, GPIO_13, PIN_GND, GPIO_19, GPIO_16, GPIO_26, GPIO_20, PIN_GND, GPIO_21,
};

int pin_to_gpio(unsigned position)
{
    if (position < 1 || position > BOARD_HEADER_PINS) {
        errno = EINVAL;
        return -1;
    }
    return oraspi_header[position - 1];
}

int gpio_to_pin(unsigned pin)
{
    int i;

    for (i = 0; i < BOARD_HEADER_PINS; i++)
        if (oraspi_header[i] == (int)pin)
            return i + 1;
    return 0;
}

/* Table 6-31 of the datasheet: ALT0 to ALT5 of GPIO 0 to 27. */
static const char *const oraspi_alt[GPIO_HEADER_MAX + 1][6] = {
    { "SDA0", "SA5", NULL, NULL, NULL, NULL },
    { "SCL0", "SA4", NULL, NULL, NULL, NULL },
    { "SDA1", "SA3", NULL, NULL, NULL, NULL },
    { "SCL1", "SA2", NULL, NULL, NULL, NULL },
    { "GPCLK0", "SA1", NULL, NULL, NULL, "ARM_TDI" },
    { "GPCLK1", "SA0", NULL, NULL, NULL, "ARM_TDO" },
    { "GPCLK2", "SOE_N", NULL, NULL, NULL, "ARM_RTCK" },
    { "SPI0_CE1_N", "SWE_N", NULL, NULL, NULL, NULL },
    { "SPI0_CE0_N", "SD0", NULL, NULL, NULL, NULL },
    { "SPI0_MISO", "SD1", NULL, NULL, NULL, NULL },
    { "SPI0_MOSI", "SD2", NULL, NULL, NULL, NULL },
    { "SPI0_SCLK", "SD3", NULL, NULL, NULL, NULL },
    { "PWM0", "SD4", NULL, NULL, NULL, "ARM_TMS" },
    { "PWM1", "SD5", NULL, NULL, NULL, "ARM_TCK" },
    { "TXD0", "SD6", NULL, NULL, NULL, "TXD1" },
    { "RXD0", "SD7", NULL, NULL, NULL, "RXD1" },
    { NULL, "SD8", NULL, "CTS0", "SPI1_CE2_N", "CTS1" },
    { NULL, "SD9", NULL, "RTS0", "SPI1_CE1_N", "RTS1" },
    { "PCM_CLK", "SD10", NULL, "BSCSL_SDA", "SPI1_CE0_N", "PWM0" },
    { "PCM_FS", "SD11", NULL, "BSCSL_SCL", "SPI1_MISO", "PWM1" },
    { "PCM_DIN", "SD12", NULL, "BSCSL_MISO", "SPI1_MOSI", "GPCLK0" },
    { "PCM_DOUT", "SD13", NULL, "BSCSL_CE_N", "SPI1_SCLK", "GPCLK1" },
    { NULL, "SD14", NULL, "SD1_CLK", "ARM_TRST", NULL },
    { NULL, "SD15", NULL, "SD1_CMD", "ARM_RTCK", NULL },
    { NULL, "SD16", NULL, "SD1_DAT0", "ARM_TDO", NULL },
    { NULL, "SD17", NULL, "SD1_DAT1", "ARM_TCK", NULL },
    { NULL, NULL, NULL, "SD1_DAT2", "ARM_TDI", NULL },
    { NULL, NULL, NULL, "SD1_DAT3", "ARM_TMS", NULL },
};

const char *gpio_alt_name(unsigned pin, int mode)
{
    /* The place of each function select code in the table: -1 for in and out. */
    static const signed char column[8] = { -1, -1, 5, 4, 0, 1, 2, 3 };

    if (pin > GPIO_HEADER_MAX || mode < 0 || mode > 7 || column[mode] < 0)
        return NULL;
    return oraspi_alt[pin][column[mode]];
}

int gpio_reset_pull(unsigned pin)
{
    return pin <= 8 ? PULL_UP : PULL_DOWN;
}

int gpio_consumer(unsigned pin, char *name, size_t size)
{
    struct gpio_v2_line_info info;
    int chip, err;

    if (!size) {
        errno = EINVAL;
        return -1;
    }
    memset(&info, 0, sizeof info);
    info.offset = pin;
    chip = open(GPIO_CHIP, O_RDONLY | O_CLOEXEC);
    if (chip < 0)
        return -1;
    err = ioctl(chip, GPIO_V2_GET_LINEINFO_IOCTL, &info);
    close(chip);
    if (err < 0)
        return -1;
    info.consumer[sizeof info.consumer - 1] = 0;
    snprintf(name, size, "%s", (info.flags & GPIO_V2_LINE_FLAG_USED) ? info.consumer : "");
    return 0;
}

/* ---- PWM ---- */

/* The channel (0 or 1) and the pin function of a PWM pin. */
static int oraspi_pwm_channel(unsigned pin, int *alt)
{
    switch (pin) {
    case PWM_0_ALT:
        *alt = GPIO_ALT0;
        return 0;
    case PWM_1_ALT:
        *alt = GPIO_ALT0;
        return 1;
    case PWM_0:
        *alt = GPIO_ALT5;
        return 0;
    case PWM_1:
        *alt = GPIO_ALT5;
        return 1;
    }
    errno = EINVAL;
    return -1;
}

static void oraspi_cm_wait(uint32_t busy)
{
    uint32_t start = oraspi_now();

    while ((oraspi_clock[CM_PWMCTL / 4] & CM_CTL_BUSY) != busy && oraspi_now() - start < 1000)
        ;
}

/* Start the PWM clock, unless it runs as needed: both channels share it. */
static void oraspi_pwm_clock(void)
{
    const uint32_t div = 2u << CM_DIV_INT_SHIFT;
    uint32_t ctl;

    if ((oraspi_clock[CM_PWMCTL / 4] & (CM_CTL_BUSY | CM_CTL_ENAB | 0xfu)) ==
            (CM_CTL_BUSY | CM_CTL_ENAB | CM_SRC_PLLD) &&
        (oraspi_clock[CM_PWMDIV / 4] & 0xffffffu) == div)
        return;
    ctl = oraspi_pwm[PWM_CTL / 4];
    oraspi_pwm[PWM_CTL / 4] = 0;
    /* Stop the clock with its source as it is: the source may change only while it stands still. */
    oraspi_clock[CM_PWMCTL / 4] = CM_PASSWD | (oraspi_clock[CM_PWMCTL / 4] & 0x70fu);
    oraspi_cm_wait(0);
    if (oraspi_clock[CM_PWMCTL / 4] & CM_CTL_BUSY) {
        oraspi_clock[CM_PWMCTL / 4] = CM_PASSWD | CM_CTL_KILL;
        oraspi_cm_wait(0);
    }
    oraspi_clock[CM_PWMDIV / 4] = CM_PASSWD | div;
    oraspi_clock[CM_PWMCTL / 4] = CM_PASSWD | CM_SRC_PLLD;
    delay_us(10);
    oraspi_clock[CM_PWMCTL / 4] = CM_PASSWD | CM_CTL_ENAB | CM_SRC_PLLD;
    oraspi_cm_wait(CM_CTL_BUSY);
    oraspi_pwm[PWM_CTL / 4] = ctl;
}

static uint32_t oraspi_pwm_data(double duty, uint32_t range)
{
    /* Written so that "not a number" gives 0 too. */
    if (!(duty > 0))
        return 0;
    if (duty >= 1)
        return range;
    return (uint32_t)(duty * range + 0.5);
}

int pwm_start(unsigned pin, double hz, double duty)
{
    int alt, ch = oraspi_pwm_channel(pin, &alt);
    uint32_t range;

    if (ch < 0)
        return -1;
    if (!(hz >= PWM_MIN_HZ && hz <= PWM_MAX_HZ)) {
        errno = EINVAL;
        return -1;
    }
    oraspi_pwm_clock();
    range = (uint32_t)(PWM_CLOCK_HZ / hz + 0.5);
    oraspi_pwm[(ch ? PWM_RNG2 : PWM_RNG1) / 4] = range;
    oraspi_pwm[(ch ? PWM_DAT2 : PWM_DAT1) / 4] = oraspi_pwm_data(duty, range);
    gpio_mode(pin, alt);
    /* Mark-space mode and on, for this channel only. */
    oraspi_pwm[PWM_CTL / 4] = (oraspi_pwm[PWM_CTL / 4] & ~(0xffu << ch * 8)) |
                              (uint32_t)(PWM_CTL_MSEN | PWM_CTL_PWEN) << ch * 8;
    delay_us(10);
    return 0;
}

int pwm_duty(unsigned pin, double duty)
{
    int alt, ch = oraspi_pwm_channel(pin, &alt);

    if (ch < 0)
        return -1;
    oraspi_pwm[(ch ? PWM_DAT2 : PWM_DAT1) / 4] = oraspi_pwm_data(duty, oraspi_pwm[(ch ? PWM_RNG2 : PWM_RNG1) / 4]);
    return 0;
}

int pwm_stop(unsigned pin)
{
    int alt, ch = oraspi_pwm_channel(pin, &alt);

    if (ch < 0)
        return -1;
    oraspi_pwm[PWM_CTL / 4] &= ~(0xffu << ch * 8);
    delay_us(10);
    gpio_mode(pin, GPIO_IN);
    return 0;
}

int servo_write(unsigned pin, double degrees)
{
    int alt, ch = oraspi_pwm_channel(pin, &alt);
    double duty;

    if (ch < 0)
        return -1;
    if (degrees < 0)
        degrees = 0;
    if (degrees > 180)
        degrees = 180;
    duty = (SERVO_MIN_US + (SERVO_MAX_US - SERVO_MIN_US) * degrees / 180.0) * SERVO_HZ / 1e6;
    /* A servo that runs gets only the new pulse: its period is not cut short. */
    if ((oraspi_pwm[PWM_CTL / 4] >> ch * 8 & PWM_CTL_PWEN) &&
        oraspi_pwm[(ch ? PWM_RNG2 : PWM_RNG1) / 4] == PWM_CLOCK_HZ / SERVO_HZ && gpio_get_mode(pin) == alt)
        return pwm_duty(pin, duty);
    return pwm_start(pin, SERVO_HZ, duty);
}

/* ---- I2C ---- */

int i2c_open(const char *dev)
{
    return open(dev, O_RDWR | O_CLOEXEC);
}

int i2c_transfer(int fd, int addr, const void *tx, size_t ntx, void *rx, size_t nrx)
{
    struct i2c_msg msg[2];
    struct i2c_rdwr_ioctl_data data;

    if (ntx > 0xffff || nrx > 0xffff) {
        errno = EMSGSIZE;
        return -1;
    }
    data.msgs = msg;
    data.nmsgs = 0;
    if (ntx) {
        msg[data.nmsgs].addr = (uint16_t)addr;
        msg[data.nmsgs].flags = 0;
        msg[data.nmsgs].len = (uint16_t)ntx;
        msg[data.nmsgs++].buf = (uint8_t *)(uintptr_t)tx;
    }
    if (nrx) {
        msg[data.nmsgs].addr = (uint16_t)addr;
        msg[data.nmsgs].flags = I2C_M_RD;
        msg[data.nmsgs].len = (uint16_t)nrx;
        msg[data.nmsgs++].buf = (uint8_t *)rx;
    }
    if (!data.nmsgs) {
        errno = EINVAL;
        return -1;
    }
    return ioctl(fd, I2C_RDWR, &data) < 0 ? -1 : 0;
}

int i2c_write(int fd, int addr, const void *data, size_t n)
{
    return i2c_transfer(fd, addr, data, n, NULL, 0);
}

int i2c_read(int fd, int addr, void *data, size_t n)
{
    return i2c_transfer(fd, addr, NULL, 0, data, n);
}

int i2c_read_reg(int fd, int addr, uint8_t reg, void *data, size_t n)
{
    return i2c_transfer(fd, addr, &reg, 1, data, n);
}

int i2c_write_reg(int fd, int addr, uint8_t reg, const void *data, size_t n)
{
    uint8_t buf[256];

    if (n > sizeof buf - 1) {
        errno = EMSGSIZE;
        return -1;
    }
    buf[0] = reg;
    memcpy(buf + 1, data, n);
    return i2c_transfer(fd, addr, buf, n + 1, NULL, 0);
}

int i2c_probe(int fd, int addr)
{
    unsigned char byte;

    return i2c_transfer(fd, addr, NULL, 0, &byte, 1) == 0;
}

int i2c_scan(int fd, uint8_t *found)
{
    int addr, n = 0;

    for (addr = 0x08; addr < 0x78; addr++)
        if (i2c_probe(fd, addr))
            found[n++] = (uint8_t)addr;
    return n;
}

/* ---- SPI ---- */

int spi_open(const char *dev, unsigned hz, int mode)
{
    uint8_t m = (uint8_t)mode, bits = 8;
    uint32_t speed = hz;
    int fd = open(dev, O_RDWR | O_CLOEXEC);

    if (fd < 0)
        return -1;
    if (ioctl(fd, SPI_IOC_WR_MODE, &m) < 0 || ioctl(fd, SPI_IOC_WR_BITS_PER_WORD, &bits) < 0 ||
        ioctl(fd, SPI_IOC_WR_MAX_SPEED_HZ, &speed) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

int spi_transfer(int fd, const void *tx, void *rx, size_t n)
{
    struct spi_ioc_transfer t;

    if (n > SPI_MAX_TRANSFER) {
        errno = EMSGSIZE;
        return -1;
    }
    memset(&t, 0, sizeof t);
    t.tx_buf = (uintptr_t)tx;
    t.rx_buf = (uintptr_t)rx;
    t.len = (uint32_t)n;
    return ioctl(fd, SPI_IOC_MESSAGE(1), &t) < 0 ? -1 : 0;
}

/* ---- Serial port ---- */

/*
 * The kernel's termios2, which takes any speed. It is written out here
 * because its header does not go together with the one of the C library.
 */
struct oraspi_termios2 {
    unsigned c_iflag, c_oflag, c_cflag, c_lflag;
    unsigned char c_line, c_cc[19];
    unsigned c_ispeed, c_ospeed;
};
#define ORASPI_TCSETS2 _IOW('T', 0x2b, struct oraspi_termios2)
#define ORASPI_CS8 060
#define ORASPI_CREAD 0200
#define ORASPI_CLOCAL 04000
#define ORASPI_BOTHER 010000
#define ORASPI_VMIN 6

int uart_open(const char *dev, unsigned baud)
{
    struct oraspi_termios2 t;
    int fd = open(dev, O_RDWR | O_NOCTTY | O_CLOEXEC);

    if (fd < 0)
        return -1;
    memset(&t, 0, sizeof t);
    t.c_cflag = ORASPI_CS8 | ORASPI_CREAD | ORASPI_CLOCAL | ORASPI_BOTHER;
    t.c_cc[ORASPI_VMIN] = 1;
    t.c_ispeed = t.c_ospeed = baud;
    if (ioctl(fd, ORASPI_TCSETS2, &t) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

ssize_t uart_read(int fd, void *data, size_t n, int timeout_ms)
{
    struct pollfd p;
    int ready;

    if (timeout_ms >= 0) {
        p.fd = fd;
        p.events = POLLIN;
        p.revents = 0;
        ready = poll(&p, 1, timeout_ms);
        if (ready <= 0)
            return ready;
    }
    return read(fd, data, n);
}

/* ---- Files of the kernel ---- */

static ssize_t oraspi_read_text(const char *path, char *buf, size_t size)
{
    int fd;
    ssize_t n;

    if (!size) {
        errno = EINVAL;
        return -1;
    }
    fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    n = read(fd, buf, size - 1);
    close(fd);
    if (n < 0)
        return -1;
    buf[n] = 0;
    return n;
}

static int oraspi_write_text(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    ssize_t n;

    if (fd < 0)
        return -1;
    n = write(fd, text, strlen(text));
    close(fd);
    return n < 0 ? -1 : 0;
}

/* ---- 1-Wire ---- */

int w1_temperature(const char *id, double *celsius)
{
    char path[96], buf[32];
    glob_t g;
    ssize_t n;

    snprintf(path, sizeof path, W1_DEVICES "/%s/temperature", id ? id : "28-*");
    if (glob(path, 0, NULL, &g) != 0) {
        errno = ENODEV;
        return -1;
    }
    n = oraspi_read_text(g.gl_pathv[0], buf, sizeof buf);
    globfree(&g);
    if (n <= 0) {
        if (n == 0)
            errno = EIO;
        return -1;
    }
    *celsius = atof(buf) / 1000;
    return 0;
}

/* ---- Watchdog ---- */

static int oraspi_watchdog = -1;

/* With a file in the place of the chip this is a PC: its own watchdog must stay off. */
static int oraspi_no_watchdog(void)
{
    const char *file = getenv("ORASPI_MEM");

    return file && *file;
}

int watchdog_start(int seconds)
{
    int opened = 0, err;

    /* Checked first: the open below starts the watchdog. */
    if (seconds < 1 || seconds > WATCHDOG_MAX_S) {
        errno = EINVAL;
        return -1;
    }
    if (oraspi_no_watchdog())
        return seconds;
    if (oraspi_watchdog < 0) {
        oraspi_watchdog = open(WATCHDOG, O_WRONLY | O_CLOEXEC);
        opened = 1;
    }
    if (oraspi_watchdog < 0)
        return -1;
    if (ioctl(oraspi_watchdog, WDIOC_SETTIMEOUT, &seconds) < 0) {
        /* A watchdog that this call started must not stay on with a time nobody chose. */
        if (opened) {
            err = errno;
            watchdog_stop();
            errno = err;
        }
        return -1;
    }
    return seconds;
}

int watchdog_feed(void)
{
    if (oraspi_no_watchdog())
        return 0;
    return write(oraspi_watchdog, "\0", 1) == 1 ? 0 : -1;
}

int watchdog_stop(void)
{
    int fd = oraspi_watchdog;
    ssize_t n;

    if (oraspi_no_watchdog())
        return 0;
    /* The kernel stops the watchdog only when "V" comes before the close. */
    oraspi_watchdog = -1;
    n = write(fd, "V", 1);
    return close(fd) < 0 || n != 1 ? -1 : 0;
}

/* ---- Board ---- */

double board_temperature(void)
{
    char buf[32];

    if (oraspi_read_text(BOARD_TEMPERATURE, buf, sizeof buf) <= 0)
        return -1;
    return atof(buf) / 1000;
}

int board_throttled(void)
{
    /* Firmware property "get throttled": size, request, tag, value size, request, value, end. */
    uint32_t msg[7] = { sizeof msg, 0, 0x00030046, 4, 0, 0, 0 };
    int fd = open("/dev/vcio", O_RDONLY | O_CLOEXEC);
    int err;

    if (fd < 0)
        return -1;
    err = ioctl(fd, _IOWR(100, 0, char *), msg);
    close(fd);
    return err < 0 ? -1 : (int)(msg[5] & 0xf000fu);
}

int board_serial(char *serial, size_t size)
{
    return oraspi_read_text(BOARD_SERIAL, serial, size) <= 0 ? -1 : 0;
}

int led_set(int on)
{
    char triggers[1024];

    if (on < 0) {
        /* Back to the kernel: the trigger of the device tree, or SD card activity. */
        if (oraspi_read_text(LED_ACT "/trigger", triggers, sizeof triggers) < 0)
            return -1;
        return oraspi_write_text(LED_ACT "/trigger", strstr(triggers, "actpwr") ? "actpwr" : "mmc0");
    }
    if (oraspi_write_text(LED_ACT "/trigger", "none") < 0)
        return -1;
    return oraspi_write_text(LED_ACT "/brightness", on ? "1" : "0");
}

#ifdef __cplusplus
}
#endif

#endif /* ORASPI_IMPLEMENTATION */
