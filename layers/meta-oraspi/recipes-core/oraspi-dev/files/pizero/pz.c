/* pz: the pizero library on the command line. "pz" alone shows the commands. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "pizero.h"

static const char usage[] =
    "pz pins                     the header: function and level of each pin\n"
    "pz get PIN                  print the level\n"
    "pz set PIN 0|1              make the pin an output with this level\n"
    "pz mode PIN in|out|alt0..5  set the function\n"
    "pz pull PIN up|down|off     set the pull resistor\n"
    "pz pwm PIN HZ PERCENT       hardware PWM on GPIO12, 13, 18 or 19\n"
    "pz pwm PIN off\n"
    "pz i2c [BUS]                the addresses that answer on an I2C bus\n"
    "pz info                     temperature and power state\n"
    "pz bench                    speed of the GPIO calls\n"
    "PIN is a GPIO number (BCM).\n";

/* GPIO number at each header position, -1 3.3 V, -2 5 V, -3 ground. */
static const int header[40] = {
    -1, -2, 2,  -2, 3,  -3, 4,  14, -3, 15, 17, 18, 27, -3, 22, 23, -1, 24, 10, -3,
    9,  25, 11, 8,  -3, 7,  0,  1,  5,  -3, 6,  12, 13, -3, 19, 16, 26, 20, -3, 21,
};

static const char *mode_name(int mode)
{
    static const char *const names[8] = { "in", "out", "alt5", "alt4", "alt0", "alt1", "alt2", "alt3" };

    return names[mode & 7];
}

/* What a pin does in a mode other than in and out. */
static const char *function(int pin, int mode)
{
    if (mode == PZ_ALT0) {
        switch (pin) {
        case 2: return "I2C SDA";
        case 3: return "I2C SCL";
        case 7: return "SPI CE1";
        case 8: return "SPI CE0";
        case 9: return "SPI MISO";
        case 10: return "SPI MOSI";
        case 11: return "SPI SCLK";
        case 12: case 13: return "PWM";
        case 14: return "UART TX";
        case 15: return "UART RX";
        }
    }
    if (mode == PZ_ALT5) {
        switch (pin) {
        case 14: return "UART TX";
        case 15: return "UART RX";
        case 18: case 19: return "PWM";
        }
    }
    return mode_name(mode);
}

static void cell(char *out, size_t size, int pin)
{
    int mode;

    if (pin < 0) {
        snprintf(out, size, "%s", pin == -1 ? "3.3 V" : pin == -2 ? "5 V" : "ground");
        return;
    }
    mode = pz_gpio_get_mode(pin);
    snprintf(out, size, "GPIO%-2d %-8s %d", pin, function(pin, mode), pz_gpio_read(pin));
}

static void pins(void)
{
    char left[32], right[32];
    int i;

    for (i = 0; i < 40; i += 2) {
        cell(left, sizeof left, header[i]);
        cell(right, sizeof right, header[i + 1]);
        printf("%-18s %2d | %-2d  %s\n", left, i + 1, i + 2, right);
    }
}

static int parse_mode(const char *s)
{
    static const struct { const char *name; int mode; } modes[] = {
        { "in", PZ_IN }, { "out", PZ_OUT }, { "alt0", PZ_ALT0 }, { "alt1", PZ_ALT1 },
        { "alt2", PZ_ALT2 }, { "alt3", PZ_ALT3 }, { "alt4", PZ_ALT4 }, { "alt5", PZ_ALT5 },
    };
    size_t i;

    for (i = 0; i < sizeof modes / sizeof modes[0]; i++)
        if (!strcmp(s, modes[i].name))
            return modes[i].mode;
    return -1;
}

static void bench(void)
{
    enum { N = 2000000 };
    uint64_t start;
    unsigned sum = 0;
    int i;

    puts("Uses GPIO26: it becomes an output and ends as an input.");
    pz_gpio_mode(26, PZ_OUT);
    start = pz_micros();
    for (i = 0; i < N; i++) {
        pz_gpio_write(26, 1);
        pz_gpio_write(26, 0);
    }
    printf("write: %.1f million a second\n", 2.0 * N / (pz_micros() - start));
    start = pz_micros();
    for (i = 0; i < N; i++)
        sum += pz_gpio_read(26);
    printf("read:  %.1f million a second\n", (double)N / (pz_micros() - start));
    pz_gpio_mode(26, PZ_IN);
    (void)sum;
}

int main(int argc, char **argv)
{
    const char *cmd = argc > 1 ? argv[1] : "";
    int pin = argc > 2 ? atoi(argv[2]) : -1;

    if (!strcmp(cmd, "") || !strcmp(cmd, "help") || !strcmp(cmd, "-h")) {
        fputs(usage, stdout);
        return 0;
    }
    if (pz_init() < 0) {
        perror("pz: /dev/mem");
        return 1;
    }
    if (!strcmp(cmd, "pins")) {
        pins();
    } else if (!strcmp(cmd, "info")) {
        int bits = pz_throttled();

        printf("Temperature: %.1f C\n", pz_temperature());
        printf("Power: %s%s\n", bits & 1 ? "under voltage now" : bits & 0x10000 ? "was under voltage" : "good",
               bits & 4 ? ", slowed down now" : "");
    } else if (!strcmp(cmd, "bench")) {
        bench();
    } else if (!strcmp(cmd, "i2c")) {
        int fd = pz_i2c_open(pin < 0 ? 1 : pin), addr, found = 0;

        if (fd < 0) {
            perror("pz: I2C bus (is the feature on?)");
            return 1;
        }
        for (addr = 0x08; addr < 0x78; addr++)
            if (pz_i2c_probe(fd, addr))
                printf("%s0x%02x", found++ ? " " : "", addr);
        puts(found ? "" : "No device answers.");
    } else if (pin < 0 || pin > 53) {
        fputs(usage, stderr);
        return 2;
    } else if (!strcmp(cmd, "get")) {
        printf("%d\n", pz_gpio_read(pin));
    } else if (!strcmp(cmd, "set") && argc == 4) {
        pz_gpio_write(pin, atoi(argv[3]));
        pz_gpio_mode(pin, PZ_OUT);
    } else if (!strcmp(cmd, "mode") && argc == 4 && parse_mode(argv[3]) >= 0) {
        pz_gpio_mode(pin, parse_mode(argv[3]));
    } else if (!strcmp(cmd, "pull") && argc == 4) {
        pz_gpio_pull(pin, !strcmp(argv[3], "up") ? PZ_PULL_UP : !strcmp(argv[3], "down") ? PZ_PULL_DOWN : PZ_PULL_OFF);
    } else if (!strcmp(cmd, "pwm") && argc == 4 && !strcmp(argv[3], "off")) {
        if (pz_pwm_stop(pin) < 0)
            goto pwm_pin;
    } else if (!strcmp(cmd, "pwm") && argc == 5) {
        if (pz_pwm_start(pin, atof(argv[3]), atof(argv[4]) / 100) < 0)
            goto pwm_pin;
    } else {
        fputs(usage, stderr);
        return 2;
    }
    return 0;
pwm_pin:
    fputs("pz: PWM is on GPIO12, 13, 18 and 19, from 0.1 Hz to 125 MHz\n", stderr);
    return 1;
}
