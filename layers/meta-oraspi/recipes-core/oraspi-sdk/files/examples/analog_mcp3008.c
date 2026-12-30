/*
 * Eight analog inputs with an MCP3008 (a 10 bit ADC on SPI).
 *
 * The board has no analog input. This chip gives it eight: a potentiometer,
 * a light sensor, a battery voltage behind a divider. The program reads all
 * channels, takes the mean of several conversions to quiet the noise, and
 * refuses an answer that cannot come from the chip.
 *
 * Wiring (set pins 19, 21, 23 and 24 to SPI in "oraspi menu" first)
 *     VDD, VREF  -> pin 1 (3.3 V)          AGND, DGND -> pin 6
 *     CLK  -> pin 23 (SPI_0_SCLK)          DOUT -> pin 21 (SPI_0_MISO)
 *     DIN  -> pin 19 (SPI_0_MOSI)          CS   -> pin 24 (SPI_0_CE0)
 *     An input takes 0 to 3.3 V. More than that damages the chip.
 *
 * Build:  make analog_mcp3008
 * Run:    ./analog_mcp3008
 */
#include <errno.h>
#include <stdio.h>
#include <string.h>

#include <oraspi.h>

#define CHANNELS 8
#define VREF_MV 3300
/* Conversions for one value. The noise of the mean falls with the root of this number. */
#define SAMPLES 16
#define PERIOD_MS 1000
/* The chip takes 1.35 MHz at 2.7 V, and more at 3.3 V. */
#define SPI_HZ 1000000

/* The three bytes that ask for a conversion: a start bit, then "against ground" and the channel. */
static void mcp3008_request(unsigned channel, uint8_t tx[3])
{
    tx[0] = 0x01;
    tx[1] = (uint8_t)(0x80 | channel << 4);
    tx[2] = 0x00;
}

/* The value in an answer, 0 to 1023. -1 when the bit in front of it is not the 0 that the chip sends. */
static int mcp3008_value(const uint8_t rx[3])
{
    if (rx[1] & 0x04)
        return -1;
    return (rx[1] & 0x03) << 8 | rx[2];
}

static int mcp3008_read(int spi, unsigned channel)
{
    uint8_t tx[3], rx[3];
    int value;

    if (channel >= CHANNELS) {
        errno = EINVAL;
        return -1;
    }
    mcp3008_request(channel, tx);
    if (spi_transfer(spi, tx, rx, sizeof tx) < 0)
        return -1;
    value = mcp3008_value(rx);
    if (value < 0)
        errno = EIO;
    return value;
}

/* The mean of several conversions. */
static int mcp3008_read_mean(int spi, unsigned channel, int samples)
{
    long sum = 0;
    int i, value;

    for (i = 0; i < samples; i++) {
        value = mcp3008_read(spi, channel);
        if (value < 0)
            return -1;
        sum += value;
    }
    return (int)((sum + samples / 2) / samples);
}

/* A step of the chip is the reference voltage divided by 1024. */
static int millivolts(int value)
{
    return (value * VREF_MV + 512) / 1024;
}

static int app(void)
{
    char line[96];
    size_t used;
    unsigned channel;
    int spi, value = 0, zeros, lost = 0, told_zeros = 0;

    spi = spi_open(SPI_0_CS0, SPI_HZ, 0);
    if (spi < 0) {
        log_error("no SPI bus (%s). Set pins 19, 21, 23 and 24 to SPI in \"oraspi menu\".", strerror(errno));
        return 1;
    }
    while (app_running()) {
        used = 0;
        zeros = 0;
        for (channel = 0; channel < CHANNELS; channel++) {
            value = mcp3008_read_mean(spi, channel, SAMPLES);
            if (value < 0)
                break;
            zeros += value == 0;
            if (used < sizeof line)
                used += (size_t)snprintf(line + used, sizeof line - used, " %5d", millivolts(value));
        }
        if (value < 0) {
            /* One line when it starts, not one a second. */
            if (!lost)
                log_warn("no good answer from the chip (%s). Trying again every second.", strerror(errno));
            lost = 1;
        } else {
            if (lost)
                log_info("the chip answers again");
            lost = 0;
            log_info("mV:%s", line);
            /* A data line without a chip reads as 0 too. */
            if (zeros == CHANNELS && !told_zeros) {
                told_zeros = 1;
                log_warn("every channel reads 0. Is the chip wired, and does it have its supply?");
            }
        }
        delay_ms(PERIOD_MS);
    }
    spi_close(spi);
    return 0;
}

int main(void)
{
    return app_run(app);
}
