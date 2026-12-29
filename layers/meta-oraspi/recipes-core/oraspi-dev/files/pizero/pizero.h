/*
 * pizero: the peripherals of the Raspberry Pi Zero W, for C and C++.
 *
 * GPIO, PWM and the microsecond clock use the registers of the chip, so a
 * call is a few machine instructions. I2C, SPI, the serial port and edge
 * events use the Linux drivers. The program must run as root.
 *
 *     #include <pizero.h>
 *     int main(void) {
 *         if (pz_init() < 0) return 1;
 *         pz_gpio_mode(17, PZ_OUT);
 *         pz_gpio_write(17, 1);
 *     }
 *
 * Build: gcc -O2 app.c -lpizero
 *
 * Pin numbers are GPIO numbers (BCM), not positions on the header.
 * Functions return -1 on an error, with errno set.
 */
#ifndef PIZERO_H
#define PIZERO_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Map the registers. Call it once, before the GPIO, PWM and time functions. */
int pz_init(void);

/* ---- GPIO ---- */

enum { PZ_IN = 0, PZ_OUT = 1, PZ_ALT0 = 4, PZ_ALT1 = 5, PZ_ALT2 = 6, PZ_ALT3 = 7, PZ_ALT4 = 3, PZ_ALT5 = 2 };
enum { PZ_PULL_KEEP = -1, PZ_PULL_OFF = 0, PZ_PULL_DOWN = 1, PZ_PULL_UP = 2 };
enum { PZ_RISING = 1, PZ_FALLING = 2, PZ_BOTH = 3 };

/* The GPIO registers. Set by pz_init. */
extern volatile uint32_t *pz_gpio;

void pz_gpio_mode(unsigned pin, int mode);
int pz_gpio_get_mode(unsigned pin);
void pz_gpio_pull(unsigned pin, int pull);

static inline void pz_gpio_write(unsigned pin, int value)
{
    pz_gpio[(value ? 7 : 10) + (pin >> 5)] = 1u << (pin & 31);
}

static inline int pz_gpio_read(unsigned pin)
{
    return (pz_gpio[13 + (pin >> 5)] >> (pin & 31)) & 1;
}

/* GPIO 0 to 31 in one access: one bit for each pin. */
static inline void pz_gpio_set(uint32_t mask) { pz_gpio[7] = mask; }
static inline void pz_gpio_clear(uint32_t mask) { pz_gpio[10] = mask; }
static inline uint32_t pz_gpio_levels(void) { return pz_gpio[13]; }

/* High for a number of microseconds, then low. Does not sleep. */
void pz_gpio_pulse(unsigned pin, unsigned us);
/* The length in microseconds of the next pulse at a level. -1 on a timeout. */
long pz_gpio_pulse_in(unsigned pin, int level, unsigned timeout_us);

/*
 * Edge events from the kernel: the program sleeps until the pin changes.
 * pz_gpio_watch makes the pin an input and returns a file descriptor (close
 * it to stop). pz_gpio_event waits and returns PZ_RISING or PZ_FALLING, or 0
 * on a timeout. timeout_ms -1 waits without end. time_ns may be NULL.
 */
int pz_gpio_watch(unsigned pin, int edges, int pull, unsigned debounce_us);
int pz_gpio_event(int fd, int timeout_ms, uint64_t *time_ns);

/* ---- Time ---- */

/* Microseconds since the board started, from the timer of the chip. */
uint64_t pz_micros(void);
/* Exact wait. It sleeps for most of a long wait and spins for the end. */
void pz_delay_us(unsigned us);

/* ---- PWM: hardware PWM on GPIO12, 13, 18 or 19 ---- */

/*
 * duty is 0.0 to 1.0. GPIO12 and 18 are one channel, GPIO13 and 19 the
 * other. The frequency has steps of 250 MHz / hz, so 1 kHz has 250000 steps.
 */
int pz_pwm_start(unsigned pin, double hz, double duty);
int pz_pwm_duty(unsigned pin, double duty);
int pz_pwm_stop(unsigned pin);

/* ---- I2C (feature i2c): /dev/i2c-BUS ---- */

int pz_i2c_open(int bus);
/* Write ntx bytes, then read nrx bytes, with no stop in between. Either may be 0. */
int pz_i2c_transfer(int fd, int addr, const void *tx, size_t ntx, void *rx, size_t nrx);
/* 1 when a device answers at the address. */
int pz_i2c_probe(int fd, int addr);

/* ---- SPI (feature spi): /dev/spidevBUS.CS ---- */

int pz_spi_open(int bus, int cs, unsigned hz, int mode);
/* Send and receive n bytes at once. tx or rx may be NULL. At most 65536 bytes. */
int pz_spi_transfer(int fd, const void *tx, void *rx, size_t n);

/* ---- Serial port ---- */

/* Open a port raw, 8N1, at any speed. Use read() and write() on the result. */
int pz_uart_open(const char *dev, unsigned baud);

/* ---- Board ---- */

/* Temperature of the chip in degrees Celsius. */
double pz_temperature(void);
/* The green LED: 1 on, 0 off, -1 back to SD card activity. */
int pz_led(int on);
/* Power state bits: 1 under voltage now, 4 slowed down now, 0x10000 and 0x40000 the same since the start. */
int pz_throttled(void);
/* A DS18B20 sensor (feature w1). id is like "28-0123456789ab", or NULL for the first one. */
int pz_w1_temperature(const char *id, double *celsius);

#ifdef __cplusplus
}
#endif

#endif
