/*
 * Tests of oraspi.h on a PC. A file takes the place of the chip (ORASPI_MEM),
 * so every register that the library writes can be read back here.
 */
#define ORASPI_IMPLEMENTATION
#include "oraspi.h"

static int failed;

#define CHECK(what)                                                    \
    do {                                                               \
        if (!(what)) {                                                 \
            printf("%s:%d: not true: %s\n", __FILE__, __LINE__, #what); \
            failed++;                                                  \
        }                                                              \
    } while (0)

static void test_gpio(void)
{
    static const int modes[] = { GPIO_OUT, GPIO_ALT0, GPIO_ALT5, GPIO_ALT3, GPIO_IN };
    unsigned pin, i;

    for (pin = 0; pin <= GPIO_MAX; pin++) {
        for (i = 0; i < sizeof modes / sizeof modes[0]; i++) {
            gpio_mode(pin, modes[i]);
            CHECK(gpio_get_mode(pin) == modes[i]);
            CHECK(REG32(oraspi_gpio, GPFSEL0 + 4 * (pin / 10)) == (uint32_t)modes[i] << pin % 10 * 3);
        }
    }
    gpio_mode(GPIO_10, GPIO_ALT0);
    gpio_mode(GPIO_19, GPIO_OUT);
    gpio_mode(GPIO_11, GPIO_ALT0);
    CHECK(REG32(oraspi_gpio, GPFSEL1) == (4u | 4u << 3 | 1u << 27));
    gpio_mode(GPIO_10, GPIO_IN);
    gpio_mode(GPIO_19, GPIO_IN);
    gpio_mode(GPIO_11, GPIO_IN);

    gpio_write(GPIO_17, 1);
    CHECK(REG32(oraspi_gpio, GPSET0) == 1u << 17);
    gpio_write(GPIO_17, 0);
    CHECK(REG32(oraspi_gpio, GPCLR0) == 1u << 17);
    gpio_write(GPIO_LED_ACT, 1);
    CHECK(REG32(oraspi_gpio, GPSET1) == 1u << 15);
    gpio_set_mask(0x00C0);
    CHECK(REG32(oraspi_gpio, GPSET0) == 0x00C0);
    gpio_clear_mask(0x0300);
    CHECK(REG32(oraspi_gpio, GPCLR0) == 0x0300);

    REG32(oraspi_gpio, GPLEV0) = 1u << 27 | 1u << 4;
    REG32(oraspi_gpio, GPLEV1) = 1u << 15;
    CHECK(gpio_read(GPIO_4) == 1 && gpio_read(GPIO_5) == 0 && gpio_read(GPIO_27) == 1);
    CHECK(gpio_read(GPIO_LED_ACT) == 1);
    CHECK(gpio_read_all() == (1u << 27 | 1u << 4));
    /* The level is high, so toggle makes the pin low. */
    gpio_toggle(GPIO_27);
    CHECK(REG32(oraspi_gpio, GPCLR0) == 1u << 27);
    REG32(oraspi_gpio, GPLEV0) = 0;
    REG32(oraspi_gpio, GPLEV1) = 0;

    gpio_pull(GPIO_17, PULL_UP);
    CHECK(REG32(oraspi_gpio, GPPUD) == 0 && REG32(oraspi_gpio, GPPUDCLK0) == 0);
    CHECK(gpio_pulse_in(GPIO_26, 1, 20000) == -1);
}

static void test_pwm(void)
{
    CHECK(pwm_start(PWM_0, 1000, 0.25) == 0);
    CHECK(REG32(oraspi_clock, CM_PWMDIV) == (CM_PASSWD | 2u << CM_DIV_INT_SHIFT));
    CHECK(REG32(oraspi_clock, CM_PWMCTL) == (CM_PASSWD | CM_CTL_ENAB | CM_SRC_PLLD));
    CHECK(REG32(oraspi_pwm, PWM_RNG1) == PWM_CLOCK_HZ / 1000);
    CHECK(REG32(oraspi_pwm, PWM_DAT1) == PWM_CLOCK_HZ / 1000 / 4);
    CHECK(REG32(oraspi_pwm, PWM_CTL) == (PWM_CTL_MSEN | PWM_CTL_PWEN));
    CHECK(gpio_get_mode(PWM_0) == GPIO_ALT5);

    /* The two channels do not touch each other. */
    CHECK(pwm_start(PWM_1_ALT, 50, 1.0) == 0);
    CHECK(gpio_get_mode(PWM_1_ALT) == GPIO_ALT0);
    CHECK(REG32(oraspi_pwm, PWM_RNG2) == PWM_CLOCK_HZ / 50);
    CHECK(REG32(oraspi_pwm, PWM_DAT2) == PWM_CLOCK_HZ / 50);
    CHECK(REG32(oraspi_pwm, PWM_CTL) == (PWM_CTL_MSEN | PWM_CTL_PWEN) * 0x101u);
    CHECK(pwm_stop(PWM_1_ALT) == 0);
    CHECK(REG32(oraspi_pwm, PWM_CTL) == (PWM_CTL_MSEN | PWM_CTL_PWEN));
    CHECK(gpio_get_mode(PWM_1_ALT) == GPIO_IN);

    CHECK(pwm_duty(PWM_0, 7.0) == 0);
    CHECK(REG32(oraspi_pwm, PWM_DAT1) == REG32(oraspi_pwm, PWM_RNG1));
    CHECK(pwm_duty(PWM_0, -1.0) == 0);
    CHECK(REG32(oraspi_pwm, PWM_DAT1) == 0);

    /* 90 degrees: 1500 us of the 20000 us of a period. */
    CHECK(servo_write(PWM_0, 90) == 0);
    CHECK(REG32(oraspi_pwm, PWM_RNG1) == PWM_CLOCK_HZ / SERVO_HZ);
    CHECK(REG32(oraspi_pwm, PWM_DAT1) == PWM_CLOCK_HZ / SERVO_HZ / 20000 * 1500);
    CHECK(pwm_stop(PWM_0) == 0);

    errno = 0;
    CHECK(pwm_start(GPIO_17, 1000, 0.5) == -1 && errno == EINVAL);
    CHECK(pwm_start(PWM_0, 0, 0.5) == -1);
    CHECK(pwm_start(PWM_0, 2 * PWM_MAX_HZ, 0.5) == -1);
    CHECK(pwm_duty(GPIO_4, 0.5) == -1);
    CHECK(pwm_stop(GPIO_4) == -1);
}

static void test_board(void)
{
    int position, gpio, seen[GPIO_HEADER_MAX + 1] = { 0 }, ground = 0, v3 = 0, v5 = 0;
    uint64_t a, b;

    CHECK(pin_to_gpio(1) == PIN_3V3 && pin_to_gpio(2) == PIN_5V && pin_to_gpio(6) == PIN_GND);
    CHECK(pin_to_gpio(11) == GPIO_17 && PIN_11 == GPIO_17 && pin_to_gpio(40) == GPIO_21 && PIN_40 == GPIO_21);
    for (position = 1; position <= BOARD_HEADER_PINS; position++) {
        gpio = pin_to_gpio((unsigned)position);
        if (gpio >= 0) {
            CHECK(gpio <= GPIO_HEADER_MAX && !seen[gpio]++);
            CHECK(gpio_to_pin((unsigned)gpio) == position);
        } else {
            ground += gpio == PIN_GND;
            v3 += gpio == PIN_3V3;
            v5 += gpio == PIN_5V;
        }
    }
    CHECK(ground == 8 && v3 == 2 && v5 == 2);
    CHECK(gpio_to_pin(GPIO_LED_ACT) == 0);
    errno = 0;
    CHECK(pin_to_gpio(0) == -1 && errno == EINVAL);
    CHECK(pin_to_gpio(41) == -1);

    CHECK(!strcmp(gpio_alt_name(GPIO_2, GPIO_ALT0), "SDA1"));
    CHECK(!strcmp(gpio_alt_name(GPIO_14, GPIO_ALT5), "TXD1"));
    CHECK(!strcmp(gpio_alt_name(GPIO_18, GPIO_ALT5), "PWM0"));
    CHECK(gpio_alt_name(GPIO_2, GPIO_OUT) == NULL);
    CHECK(gpio_alt_name(GPIO_LED_ACT, GPIO_ALT0) == NULL);
    CHECK(gpio_reset_pull(0) == PULL_UP && gpio_reset_pull(8) == PULL_UP);
    CHECK(gpio_reset_pull(9) == PULL_DOWN && gpio_reset_pull(27) == PULL_DOWN);

    /* Refused before a device is opened: the open is what starts a watchdog. */
    errno = 0;
    CHECK(watchdog_start(0) == -1 && errno == EINVAL);
    CHECK(watchdog_start(WATCHDOG_MAX_S + 1) == -1);
    /* With a file in the place of the chip the watchdog of this computer stays off. */
    CHECK(watchdog_start(10) == 10 && watchdog_feed() == 0 && watchdog_stop() == 0);
    {
        char none[1];

        CHECK(board_serial(none, 0) == -1);
    }

    a = micros();
    delay_us(3000);
    b = micros();
    CHECK(b - a >= 3000 && b - a < 200000);
    CHECK(millis() >= a / 1000);
}

int main(void)
{
    if (!getenv("ORASPI_MEM")) {
        puts("Set ORASPI_MEM to a file: these tests must not run on the pins of a board.");
        return 2;
    }
    if (oraspi_init() < 0) {
        perror("oraspi_init");
        return 1;
    }
    test_gpio();
    test_pwm();
    test_board();
    if (failed)
        printf("%d checks failed\n", failed);
    else
        puts("ok");
    return failed != 0;
}
