/*
 * pins: the pins of the board on the command line. "pins help" shows the
 * commands. It is made with oraspi.h alone: gcc -O2 pins.c -o pins
 */
#define ORASPI_IMPLEMENTATION
#include "oraspi.h"

#include <signal.h>
#include <termios.h>

static const char usage[] =
    "pins                       the board, with the function and the level of each pin\n"
    "pins watch                 the same, live, until a key is pressed\n"
    "pins list                  one line for each pin of the header\n"
    "pins get PIN               print the level\n"
    "pins set PIN 0|1           make the pin an output with this level\n"
    "pins mode PIN in|out|alt0..alt5\n"
    "pins pull PIN up|down|off\n"
    "pins pwm PIN HZ PERCENT    hardware PWM on GPIO 18, 12, 19 or 13\n"
    "pins pwm PIN off\n"
    "pins servo PIN DEGREES     turn a servo to 0 to 180 degrees\n"
    "pins i2c                   the addresses that answer on the I2C bus\n"
    "pins led on|off|auto       the green LED of the board\n"
    "pins info                  the board: serial number, temperature, power\n"
    "pins bench [PIN]           speed of the GPIO calls. Only with PIN a pin changes\n"
    "\n"
    "PIN is a GPIO number like 17, or a position of the header like p11.\n"
    "Options: --ascii (plain characters), --no-color.\n";

/* ---- The screen: a grid of characters, each with a colour ---- */

enum { COLS = 72, ROWS = 11 };

/* Characters above 127 are drawn as these, or as plain ones with --ascii. */
enum { G_H = 128, G_V, G_TL, G_TR, G_BL, G_BR, G_RTL, G_RTR, G_RBL, G_RBR, G_TEE, G_HIGH, G_LOW, G_PIN1, G_COUNT };
static const char *const glyph_utf8[G_COUNT - 128] = {
    "\u2500", "\u2502", "\u250c", "\u2510", "\u2514", "\u2518", "\u256d", "\u256e", "\u2570", "\u256f",
    "\u2534", "\u25cf", "\u25cb", "\u25a0",
};
static const char glyph_ascii[] = "-|+++++++++@o#";

/* Colours of the 256 colour table. They are readable on a dark and on a light screen. */
enum { C_NONE = 0, C_BOARD = 71, C_PART = 245, C_5V = 167, C_3V3 = 172, C_GND = 244, C_I2C = 68, C_SPI = 134,
       C_UART = 71, C_W1 = 37, C_PWM = 169, C_OUT = 178, C_ALT = 137, C_TITLE = 161 };

struct cell {
    unsigned char ch, color, bold;
};

static struct cell grid[ROWS][COLS];
static int ascii, color = 1;

static void put(int x, int y, int ch, int c)
{
    if (x >= 1 && x <= COLS && y >= 1 && y <= ROWS) {
        grid[y - 1][x - 1].ch = (unsigned char)ch;
        grid[y - 1][x - 1].color = (unsigned char)c;
        grid[y - 1][x - 1].bold = 0;
    }
}

static void text(int x, int y, const char *s, int c)
{
    for (; *s; s++)
        put(x++, y, *s, c);
}

static void box(int x0, int y0, int x1, int y1, int c, int round)
{
    int i;

    for (i = x0 + 1; i < x1; i++) {
        put(i, y0, G_H, c);
        put(i, y1, G_H, c);
    }
    for (i = y0 + 1; i < y1; i++) {
        put(x0, i, G_V, c);
        put(x1, i, G_V, c);
    }
    put(x0, y0, round ? G_RTL : G_TL, c);
    put(x1, y0, round ? G_RTR : G_TR, c);
    put(x0, y1, round ? G_RBL : G_BL, c);
    put(x1, y1, round ? G_RBR : G_BR, c);
}

/* A socket at the bottom edge of the board. */
static void socket_box(int x0, int x1, const char *label, int part, int board)
{
    int i;

    for (i = x0 + 1; i < x1; i++)
        put(i, ROWS - 1, G_H, part);
    put(x0, ROWS - 1, G_TL, part);
    put(x1, ROWS - 1, G_TR, part);
    put(x0, ROWS, G_TEE, board);
    put(x1, ROWS, G_TEE, board);
    text((x0 + x1 + 1 - (int)strlen(label)) / 2, ROWS - 1, label, part);
}

static void sgr(FILE *out, int c, int bold)
{
    if (!color)
        return;
    fputs("\033[0", out);
    if (bold)
        fputs(";1", out);
    if (c)
        fprintf(out, ";38;5;%d", c);
    fputc('m', out);
}

/* Write the grid. eol comes before each line end: it clears the old line in "watch". */
static void flush_grid(FILE *out, const char *eol)
{
    int x, y, last, end, c, bold;

    for (y = 0; y < ROWS; y++) {
        last = -1;
        for (end = COLS; end > 0 && grid[y][end - 1].ch == ' '; end--)
            ;
        for (x = 0; x < end; x++) {
            c = grid[y][x].ch == ' ' ? 0 : grid[y][x].color;
            bold = grid[y][x].bold;
            if (c + 256 * bold != last) {
                sgr(out, c, bold);
                last = c + 256 * bold;
            }
            c = grid[y][x].ch;
            if (c < 128)
                fputc(c, out);
            else if (ascii)
                fputc(glyph_ascii[c - 128], out);
            else
                fputs(glyph_utf8[c - 128], out);
        }
        sgr(out, 0, 0);
        fprintf(out, "%s\n", eol);
    }
}

/* ---- What a pin does ---- */

static const char *mode_name(int mode)
{
    static const char *const names[8] = { "in", "out", "alt5", "alt4", "alt0", "alt1", "alt2", "alt3" };

    return names[mode & 7];
}

/* The colour of a GPIO: by its function, and by the driver that holds it. */
static int pin_color(int gpio, int mode)
{
    const char *alt = gpio_alt_name(gpio, mode);
    char user[32] = "";

    if (alt) {
        if (!strncmp(alt, "SDA", 3) || !strncmp(alt, "SCL", 3))
            return C_I2C;
        if (!strncmp(alt, "SPI", 3))
            return C_SPI;
        if (!strncmp(alt, "TXD", 3) || !strncmp(alt, "RXD", 3) || !strncmp(alt, "CTS", 3) || !strncmp(alt, "RTS", 3))
            return C_UART;
        if (!strncmp(alt, "PWM", 3))
            return C_PWM;
        return C_ALT;
    }
    if (mode != GPIO_IN && mode != GPIO_OUT)
        return C_ALT;
    gpio_consumer(gpio, user, sizeof user);
    if (!strncmp(user, "spi", 3))
        return C_SPI;
    if (strstr(user, "w1") || strstr(user, "onewire"))
        return C_W1;
    return mode == GPIO_OUT ? C_OUT : C_NONE;
}

/* ---- The board, seen from above: the header at the top, the SD card at the left ---- */

/* The column of a pin of the header: 20 in a row, 3 columns for each. */
#define PIN_X(i) (8 + 3 * (i))

static void draw_board(void)
{
    char label[8];
    int i, row, gpio, mode, c, glyph, y;

    memset(grid, 0, sizeof grid);
    for (y = 1; y <= ROWS; y++)
        for (i = 1; i <= COLS; i++)
            put(i, y, ' ', 0);
    box(1, 1, COLS, ROWS, C_BOARD, 1);

    /* The header. The top row has the even positions, and position 1 is at the bottom left. */
    for (i = 0; i < BOARD_HEADER_PINS / 2; i++) {
        for (row = 0; row < 2; row++) {
            gpio = pin_to_gpio(2 * i + 2 - row);
            glyph = G_HIGH;
            if (gpio == PIN_5V) {
                c = C_5V;
                strcpy(label, "5V");
            } else if (gpio == PIN_3V3) {
                c = C_3V3;
                strcpy(label, "3V");
            } else if (gpio == PIN_GND) {
                c = C_GND;
                strcpy(label, " G");
            } else {
                mode = gpio_get_mode(gpio);
                c = pin_color(gpio, mode);
                glyph = gpio_read(gpio) ? G_HIGH : G_LOW;
                snprintf(label, sizeof label, "%2d", gpio);
            }
            if (row == 1 && i == 0 && glyph == G_HIGH)
                glyph = G_PIN1;
            text(PIN_X(i) - 1, row ? 5 : 2, label, c);
            put(PIN_X(i), row ? 4 : 3, glyph, c);
            grid[row ? 3 : 2][PIN_X(i) - 1].bold = 1;
        }
    }

    /* Mounting holes. */
    put(3, 2, G_LOW, C_BOARD);
    put(COLS - 2, 2, G_LOW, C_BOARD);
    put(3, 10, G_LOW, C_BOARD);
    put(COLS - 2, 10, G_LOW, C_BOARD);

    /* The parts. */
    box(3, 6, 8, 9, C_PART, 0);
    text(4, 7, " SD ", C_PART);
    text(4, 8, "card", C_PART);
    box(15, 7, 26, 9, C_PART, 0);
    text(17, 8, BOARD_SOC, C_PART);
    box(31, 7, 40, 9, C_PART, 0);
    text(33, 8, "Wi-Fi", C_PART);
    box(64, 6, 69, 9, C_PART, 0);
    text(65, 7, "CSI ", C_PART);
    text(50, 9, "ACT", C_PART);
    /* The green LED is on when its pin is low. */
    put(54, 9, gpio_read(GPIO_LED_ACT) ? G_LOW : G_HIGH, gpio_read(GPIO_LED_ACT) ? C_PART : C_UART);

    socket_box(10, 22, " mini HDMI ", C_PART, C_BOARD);
    socket_box(40, 46, " USB ", C_PART, C_BOARD);
    socket_box(49, 55, " PWR ", C_PART, C_BOARD);
}

static void legend(FILE *out, const char *eol)
{
    static const struct {
        const char *name;
        int c;
    } items[] = {
        { "I2C", C_I2C }, { "SPI", C_SPI }, { "UART", C_UART }, { "PWM", C_PWM }, { "1-Wire", C_W1 },
        { "out", C_OUT }, { "other", C_ALT }, { "5V", C_5V }, { "3V3", C_3V3 }, { "G ground", C_GND },
    };
    size_t i;

    fprintf(out, "  %s high  %s low  ", ascii ? "@" : glyph_utf8[G_HIGH - 128], ascii ? "o" : glyph_utf8[G_LOW - 128]);
    for (i = 0; i < sizeof items / sizeof items[0]; i++) {
        fputs("  ", out);
        sgr(out, items[i].c, 0);
        fputs(items[i].name, out);
        sgr(out, 0, 0);
    }
    fprintf(out, "%s\n", eol);
}

static const char *power_text(int bits)
{
    if (bits < 0)
        return "not known";
    if (bits & BOARD_UNDERVOLTAGE)
        return "under voltage now";
    if (bits & BOARD_WAS_UNDERVOLTAGE)
        return "was under voltage since the start";
    return "good";
}

static void status(FILE *out, const char *eol)
{
    int bits = board_throttled();

    fprintf(out, "  %s   %.1f C   power %s%s%s\n", BOARD_NAME, board_temperature(), power_text(bits),
            bits > 0 && (bits & BOARD_THROTTLED) ? ", slowed down now" : "", eol);
}

static void show_board(FILE *out, const char *eol)
{
    draw_board();
    flush_grid(out, eol);
    legend(out, eol);
    status(out, eol);
}

/* ---- pins watch ---- */

static volatile sig_atomic_t stop;

static void on_signal(int sig)
{
    (void)sig;
    stop = 1;
}

static int watch(void)
{
    struct termios old, raw;
    struct pollfd key = { STDIN_FILENO, POLLIN, 0 };
    int tty = tcgetattr(STDIN_FILENO, &old) == 0;

    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);
    signal(SIGHUP, on_signal);
    if (tty) {
        /* Ctrl-C, Ctrl-\ and Ctrl-Z are keys like the others here: any key ends. */
        raw = old;
        raw.c_lflag &= ~(tcflag_t)(ICANON | ECHO | ISIG);
        tcsetattr(STDIN_FILENO, TCSANOW, &raw);
    }
    /* The other screen of the terminal, with no cursor. */
    fputs("\033[?1049h\033[?25l", stdout);
    while (!stop) {
        fputs("\033[H", stdout);
        show_board(stdout, "\033[K");
        fputs("\033[K\n  Any key ends.\033[K\033[J", stdout);
        fflush(stdout);
        if (poll(&key, 1, 100) != 0)
            break;
    }
    fputs("\033[?25h\033[?1049l", stdout);
    fflush(stdout);
    /* With the key that ended it thrown away, so the shell does not get it. */
    if (tty)
        tcsetattr(STDIN_FILENO, TCSAFLUSH, &old);
    return 0;
}

/* ---- pins list ---- */

static void list(void)
{
    char function[32], user[32];
    const char *alt;
    int pos, gpio, mode;

    puts(" pin  GPIO    function            level  held by");
    for (pos = 1; pos <= BOARD_HEADER_PINS; pos++) {
        gpio = pin_to_gpio(pos);
        if (gpio < 0) {
            printf(" %3d          %s\n", pos, gpio == PIN_5V ? "5 V" : gpio == PIN_3V3 ? "3.3 V" : "ground");
            continue;
        }
        mode = gpio_get_mode(gpio);
        alt = gpio_alt_name(gpio, mode);
        if (alt)
            snprintf(function, sizeof function, "%s (%s)", alt, mode_name(mode));
        else
            snprintf(function, sizeof function, "%s", mode_name(mode));
        user[0] = 0;
        gpio_consumer(gpio, user, sizeof user);
        printf(" %3d  GPIO%-2d  %-18s  %d      %s\n", pos, gpio, function, gpio_read(gpio), user);
    }
}

/* ---- The other commands ---- */

/* A GPIO number from "17", "gpio17" or "p11" (a position of the header). -1 when it is not one. */
static int parse_pin(const char *s, int max)
{
    char *end;
    long n;
    int position = 0;

    if ((s[0] == 'p' || s[0] == 'P') && s[1] >= '0' && s[1] <= '9') {
        position = 1;
        s++;
    } else if (!strncmp(s, "gpio", 4) || !strncmp(s, "GPIO", 4)) {
        s += 4;
    }
    n = strtol(s, &end, 10);
    if (end == s || *end)
        return -1;
    if (position) {
        if (n < 1 || n > BOARD_HEADER_PINS || pin_to_gpio((unsigned)n) < 0) {
            fprintf(stderr, "pins: position %ld of the header is not a GPIO\n", n);
            exit(2);
        }
        return pin_to_gpio((unsigned)n);
    }
    if (n < 0 || n > max) {
        fprintf(stderr, "pins: GPIO %ld is not on the header (0 to %d)\n", n, max);
        exit(2);
    }
    return (int)n;
}

static int parse_mode(const char *s)
{
    static const struct {
        const char *name;
        int mode;
    } modes[] = {
        { "in", GPIO_IN },     { "out", GPIO_OUT },   { "alt0", GPIO_ALT0 }, { "alt1", GPIO_ALT1 },
        { "alt2", GPIO_ALT2 }, { "alt3", GPIO_ALT3 }, { "alt4", GPIO_ALT4 }, { "alt5", GPIO_ALT5 },
    };
    size_t i;

    for (i = 0; i < sizeof modes / sizeof modes[0]; i++)
        if (!strcmp(s, modes[i].name))
            return modes[i].mode;
    return -1;
}

static void bench(int pin)
{
    enum { N = 2000000 };
    uint64_t start;
    unsigned sum = 0;
    int i;

    if (pin >= 0) {
        printf("GPIO%d becomes an output and ends as an input.\n", pin);
        gpio_mode(pin, GPIO_OUT);
        start = micros();
        for (i = 0; i < N; i++) {
            gpio_write(pin, 1);
            gpio_write(pin, 0);
        }
        printf("write: %.1f million a second\n", 2.0 * N / (double)(micros() - start));
        gpio_mode(pin, GPIO_IN);
    } else {
        /* The same register writes with no bit set: no pin changes. */
        start = micros();
        for (i = 0; i < N; i++) {
            gpio_set_mask(0);
            gpio_clear_mask(0);
        }
        printf("write: %.1f million a second\n", 2.0 * N / (double)(micros() - start));
    }
    start = micros();
    for (i = 0; i < N; i++)
        sum += (unsigned)gpio_read(pin < 0 ? GPIO_26 : (unsigned)pin);
    printf("read:  %.1f million a second\n", (double)N / (double)(micros() - start));
    (void)sum;
}

static void info(void)
{
    char buf[64];
    FILE *f = fopen("/proc/device-tree/model", "r");

    buf[0] = 0;
    if (f) {
        if (!fgets(buf, sizeof buf, f))
            buf[0] = 0;
        fclose(f);
    }
    printf("Board        %s\n", buf[0] ? buf : BOARD_NAME);
    if (board_serial(buf, sizeof buf) == 0)
        printf("Serial       %s\n", buf);
    printf("Temperature  %.1f C\n", board_temperature());
    printf("Power        %s\n", power_text(board_throttled()));
    printf("Library      oraspi %s\n", ORASPI_VERSION);
}

/* A number of low to high from an argument. 0 when the text is not such a number. */
static int parse_number(const char *text, double low, double high, double *value)
{
    char *end;

    *value = strtod(text, &end);
    return end != text && !*end && *value >= low && *value <= high;
}

static int fail(const char *what)
{
    fprintf(stderr, "pins: %s: %s\n", what, strerror(errno));
    return 1;
}

int main(int argc, char **argv)
{
    const char *cmd, *env = getenv("ORASPI_ASCII");
    double hz, value;
    int i, n = 1, pin;

    ascii = env && *env;
    color = isatty(STDOUT_FILENO) && !getenv("NO_COLOR");
    /* Take the options out of the arguments. */
    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--ascii"))
            ascii = 1;
        else if (!strcmp(argv[i], "--no-color"))
            color = 0;
        else if (!strcmp(argv[i], "--color"))
            color = 1;
        else
            argv[n++] = argv[i];
    }
    argc = n;
    cmd = argc > 1 ? argv[1] : "board";

    if (!strcmp(cmd, "help") || !strcmp(cmd, "-h") || !strcmp(cmd, "--help")) {
        fputs(usage, stdout);
        return 0;
    }
    if (oraspi_init() < 0)
        return fail("no way to the registers of the chip");

    if (!strcmp(cmd, "board") && argc <= 2) {
        show_board(stdout, "");
    } else if (!strcmp(cmd, "watch") && argc == 2) {
        return watch();
    } else if (!strcmp(cmd, "list") && argc == 2) {
        list();
    } else if (!strcmp(cmd, "info") && argc == 2) {
        info();
    } else if (!strcmp(cmd, "bench") && argc <= 3) {
        pin = argc == 3 ? parse_pin(argv[2], GPIO_HEADER_MAX) : -1;
        if (argc == 3 && pin < 0)
            goto bad;
        bench(pin);
    } else if (!strcmp(cmd, "i2c") && argc == 2) {
        uint8_t found[112];
        int fd = i2c_open(I2C_1);

        if (fd < 0)
            return fail(I2C_1 " (set the pins to I2C in \"oraspi menu\")");
        n = i2c_scan(fd, found);
        for (i = 0; i < n; i++)
            printf("%s0x%02x", i ? " " : "", found[i]);
        puts(n ? "" : "No device answers.");
        i2c_close(fd);
    } else if (!strcmp(cmd, "led") && argc == 3 &&
               (!strcmp(argv[2], "on") || !strcmp(argv[2], "off") || !strcmp(argv[2], "auto"))) {
        if (led_set(argv[2][1] == 'n' ? 1 : argv[2][1] == 'f' ? 0 : -1) < 0)
            return fail(LED_ACT);
    } else if (!strcmp(cmd, "get") && argc == 3) {
        pin = parse_pin(argv[2], GPIO_MAX);
        if (pin < 0)
            goto bad;
        printf("%d\n", gpio_read(pin));
    } else if (argc >= 4 && (pin = parse_pin(argv[2], GPIO_HEADER_MAX)) >= 0) {
        if (!strcmp(cmd, "set") && argc == 4 && (!strcmp(argv[3], "0") || !strcmp(argv[3], "1"))) {
            /* The level first, so the output does not start with the wrong one. */
            gpio_write(pin, argv[3][0] == '1');
            gpio_mode(pin, GPIO_OUT);
        } else if (!strcmp(cmd, "mode") && argc == 4 && parse_mode(argv[3]) >= 0) {
            gpio_mode(pin, parse_mode(argv[3]));
        } else if (!strcmp(cmd, "pull") && argc == 4 &&
                   (!strcmp(argv[3], "up") || !strcmp(argv[3], "down") || !strcmp(argv[3], "off"))) {
            gpio_pull(pin, argv[3][0] == 'u' ? PULL_UP : argv[3][0] == 'd' ? PULL_DOWN : PULL_OFF);
        } else if (!strcmp(cmd, "pwm") && argc == 4 && !strcmp(argv[3], "off")) {
            if (pwm_stop(pin) < 0)
                goto pwm_pin;
        } else if (!strcmp(cmd, "pwm") && argc == 5 && parse_number(argv[3], PWM_MIN_HZ, PWM_MAX_HZ, &hz) &&
                   parse_number(argv[4], 0, 100, &value)) {
            if (pwm_start(pin, hz, value / 100) < 0)
                goto pwm_pin;
        } else if (!strcmp(cmd, "servo") && argc == 4 && parse_number(argv[3], 0, 180, &value)) {
            if (servo_write(pin, value) < 0)
                goto pwm_pin;
        } else {
            goto bad;
        }
    } else {
        goto bad;
    }
    return 0;
bad:
    fputs(usage, stderr);
    return 2;
pwm_pin:
    fputs("pins: PWM is on GPIO 18, 12, 19 and 13\n", stderr);
    return 1;
}
