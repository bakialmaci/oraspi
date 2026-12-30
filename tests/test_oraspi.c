/*
 * Tests of oraspi.h on a PC. A file takes the place of the chip (ORASPI_MEM),
 * so every register that the library writes can be read back here.
 */
#define ORASPI_IMPLEMENTATION
#include "oraspi.h"

#include <sys/resource.h>
#include <sys/wait.h>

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

    /* A number that is no GPIO changes nothing, and reaches no memory but the registers. */
    errno = 0;
    gpio_mode(GPIO_MAX + 1, GPIO_OUT);
    CHECK(errno == EINVAL && gpio_get_mode(GPIO_MAX + 1) == -1 && gpio_get_mode(4000000000u) == -1);
    gpio_mode(4000000000u, GPIO_OUT);
    gpio_pull(4000000000u, PULL_UP);
    gpio_write(4000000000u, 1);
    gpio_toggle(4000000001u);
    CHECK(gpio_read(4000000000u) == 0);
    gpio_pulse(4000000000u, 10);
    CHECK(gpio_pulse_in(4000000000u, 1, 100) == -1);
    REG32(oraspi_gpio, GPSET1) = 0;
    REG32(oraspi_gpio, GPCLR1) = 0;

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

/* What a part of the test writes to stderr, as text. */
static char written[8192];
static FILE *written_file;
static int real_stderr;

static void stderr_to_file(void)
{
    written_file = tmpfile();
    real_stderr = dup(2);
    dup2(fileno(written_file), 2);
}

static void stderr_back(void)
{
    size_t n;

    dup2(real_stderr, 2);
    close(real_stderr);
    rewind(written_file);
    n = fread(written, 1, sizeof written - 1, written_file);
    written[n] = 0;
    fclose(written_file);
}

static int lines(const char *text)
{
    int n = 0;

    for (; *text; text++)
        n += *text == '\n';
    return n;
}

static void test_log(void)
{
    static char big[3000];

    stderr_to_file();
    log_debug("hidden");
    log_info("distance %.1f cm", 12.34);
    log_error("no sensor at 0x%02x", 0x76);
    log_level(LOG_LEVEL_DEBUG);
    log_debug("shown");
    log_level(LOG_LEVEL_ERROR);
    log_warn("hidden");
    log_level(LOG_LEVEL_OFF);
    log_error("hidden");
    log_level(LOG_LEVEL_INFO);
    stderr_back();
    /* "2027-01-31 12:00:00.250 INFO  test_oraspi: distance 12.3 cm" */
    CHECK(lines(written) == 3);
    CHECK(written[4] == '-' && written[10] == ' ' && written[13] == ':' && written[19] == '.' && written[23] == ' ');
    CHECK(strstr(written, " INFO  test_oraspi: distance 12.3 cm\n") == written + 23);
    CHECK(strstr(written, " ERROR test_oraspi: no sensor at 0x76\n") != NULL);
    CHECK(strstr(written, " DEBUG test_oraspi: shown\n") != NULL);
    CHECK(strstr(written, "hidden") == NULL);

    /* A line that is too long is cut, and still one line. */
    memset(big, 'x', sizeof big - 1);
    stderr_to_file();
    log_warn("%s", big);
    stderr_back();
    CHECK(lines(written) == 1 && strlen(written) < 1100);
    CHECK(strlen(written) > 900 && !strcmp(written + strlen(written) - 4, "...\n"));

    /* A log call keeps errno, so the error can still be returned after it. */
    stderr_to_file();
    errno = EBUSY;
    log_info("busy");
    CHECK(errno == EBUSY);
    stderr_back();
}

static int app_with_status(void)
{
    CHECK(app_running());
    gpio_mode(GPIO_17, GPIO_OUT);
    gpio_write(GPIO_17, 1);
    pwm_start(PWM_0, 1000, 0.5);
    return 7;
}

static int app_until_stopped(void)
{
    gpio_mode(GPIO_17, GPIO_OUT);
    /* A stop signal ends the wait at once. */
    while (app_running())
        delay_ms(60000);
    return 5;
}

static int app_that_does_not_look(void)
{
    gpio_mode(GPIO_17, GPIO_OUT);
    for (;;)
        pause();
    return 0;
}

static int app_with_a_bad_pointer(void)
{
    int *volatile nowhere = NULL;

    gpio_mode(GPIO_17, GPIO_OUT);
    pwm_start(PWM_1, 1000, 0.5);
    *nowhere = 1;
    return 0;
}

static void step_that_sets_the_pin(void *arg)
{
    (void)arg;
    gpio_mode(GPIO_17, GPIO_OUT);
}

static int app_with_a_task(void)
{
    if (task_start("setter", step_that_sets_the_pin, NULL, 500, 0) < 0)
        return 9;
    while (app_running())
        delay_ms(60000);
    return 5;
}

/* Run an app in a process of its own. Returns the status that wait gives. */
static int in_a_child(int (*app)(void), int stop_signals)
{
    struct rlimit no_core = { 0, 0 };
    int status = 0;
    pid_t child = fork();

    if (child == 0) {
        setrlimit(RLIMIT_CORE, &no_core);
        _exit(app_run(app));
    }
    while (stop_signals-- > 0) {
        /* Time for the app to take its pin, and for the signal before to be seen. */
        usleep(200000);
        kill(child, SIGTERM);
    }
    waitpid(child, &status, 0);
    return status;
}

static void test_app(void)
{
    int status;
    uint64_t start;

    /* A pin that the program did not make an output is not its own to give back. */
    REG32(oraspi_gpio, GPFSEL2) = (uint32_t)GPIO_OUT << 2 * 3;
    CHECK(app_run(app_with_status) == 7);
    CHECK(gpio_get_mode(GPIO_17) == GPIO_IN && gpio_get_mode(PWM_0) == GPIO_IN);
    CHECK(REG32(oraspi_pwm, PWM_CTL) == 0);
    CHECK(gpio_get_mode(GPIO_22) == GPIO_OUT);
    REG32(oraspi_gpio, GPFSEL2) = 0;

    start = micros();
    status = in_a_child(app_until_stopped, 1);
    CHECK(WIFEXITED(status) && WEXITSTATUS(status) == 5);
    CHECK(micros() - start < 5000000);
    CHECK(gpio_get_mode(GPIO_17) == GPIO_IN);

    /* Its tasks end with it. The stop signal goes to the main loop, not to a task. */
    start = micros();
    status = in_a_child(app_with_a_task, 1);
    CHECK(WIFEXITED(status) && WEXITSTATUS(status) == 5);
    CHECK(micros() - start < 5000000);
    CHECK(gpio_get_mode(GPIO_17) == GPIO_IN);

    /* The second stop signal ends a program that does not look at app_running. */
    status = in_a_child(app_that_does_not_look, 2);
    CHECK(WIFEXITED(status) && WEXITSTATUS(status) == 128 + SIGTERM);
    CHECK(gpio_get_mode(GPIO_17) == GPIO_IN);

    /* A crash: the pins are given back, one line says what happened, and the signal is kept. */
    stderr_to_file();
    status = in_a_child(app_with_a_bad_pointer, 0);
    stderr_back();
    CHECK(WIFSIGNALED(status) && WTERMSIG(status) == SIGSEGV);
    CHECK(gpio_get_mode(GPIO_17) == GPIO_IN && gpio_get_mode(PWM_1) == GPIO_IN);
    CHECK(REG32(oraspi_pwm, PWM_CTL) == 0);
    CHECK(strstr(written, "ERROR test_oraspi: stopped by SIGSEGV at address 0x0, code 0x") == written);
    CHECK(lines(written) == 1);
}

/* Several tasks count in one number. */
static void step_that_counts(void *arg)
{
    __atomic_add_fetch((int *)arg, 1, __ATOMIC_SEQ_CST);
}

static void step_that_counts_slowly(void *arg)
{
    step_that_counts(arg);
    usleep(3000);
}

static int counted(int *count)
{
    return __atomic_load_n(count, __ATOMIC_SEQ_CST);
}

static void step_that_takes_too_long(void *arg)
{
    (void)arg;
    usleep(12000);
}

static void step_that_answers(void *arg)
{
    *(int *)arg = 42;
}

static void test_tasks(void)
{
    struct task_stats stats;
    struct rlimit realtime;
    int count = 0, answer = 0, task, i, n, more[TASK_MAX];
    uint64_t start;

    /* Every period, on a fixed grid: 40 in 0.2 s. It would be 25 if each step waited a period after the one before. */
    task = task_start("counter", step_that_counts_slowly, &count, 5000, 0);
    CHECK(task >= 0);
    usleep(200000);
    CHECK(task_stats(task, &stats) == 0);
    CHECK(stats.runs >= 32 && stats.runs <= 42);
    CHECK(stats.run_us_max >= 3000 && stats.run_us_max < 100000 && stats.late_us_max < 100000);
    CHECK(task_stop(task) == 0);
    n = counted(&count);
    CHECK(n >= 32 && n <= 42);
    usleep(30000);
    CHECK(counted(&count) == n);
    /* The number of a stopped task is free. */
    CHECK(task_stats(task, &stats) == -1 && errno == EINVAL);
    CHECK(task_stop(task) == -1 && errno == EINVAL);

    /* A step of 12 ms loses the two periods that come while it runs. */
    task = task_start("slow", step_that_takes_too_long, NULL, 5000, 0);
    usleep(100000);
    CHECK(task_stats(task, &stats) == 0);
    CHECK(stats.runs > 3 && stats.missed >= stats.runs && stats.run_us_max >= 12000);
    CHECK(task_stop(task) == 0);

    /* Without a period the step runs once. */
    task = task_start("once", step_that_answers, &answer, 0, 0);
    CHECK(task >= 0 && task_stop(task) == 0 && answer == 42);

    /* A task with a long period stops at once. */
    task = task_start("slow", step_that_counts, &count, 60000000, 0);
    usleep(20000);
    start = micros();
    CHECK(task_stop(task) == 0);
    CHECK(micros() - start < 500000);

    CHECK(task_start("no step", NULL, NULL, 1000, 0) == -1 && errno == EINVAL);
    CHECK(task_start("low", step_that_counts, &count, 1000, -1) == -1 && errno == EINVAL);
    CHECK(task_start("high", step_that_counts, &count, 1000, TASK_PRIORITY_MAX + 1) == -1 && errno == EINVAL);
    CHECK(task_stats(-1, &stats) == -1 && errno == EINVAL);
    CHECK(task_stats(TASK_MAX, &stats) == -1 && errno == EINVAL);

    /* No more than TASK_MAX at once, and a stopped one makes room. */
    for (i = 0; i < TASK_MAX; i++)
        CHECK((more[i] = task_start(NULL, step_that_counts, &count, 100000, 0)) >= 0);
    CHECK(task_start("one too many", step_that_counts, &count, 100000, 0) == -1 && errno == EAGAIN);
    for (i = 0; i < TASK_MAX; i++)
        CHECK(task_stop(more[i]) == 0);
    task = task_start("room", step_that_answers, &answer, 0, 0);
    CHECK(task >= 0 && task_stop(task) == 0);

    /* A real-time priority that the system refuses is an error, and the step does not run. */
    getrlimit(RLIMIT_RTPRIO, &realtime);
    if (geteuid() != 0 && realtime.rlim_cur == 0) {
        n = counted(&count);
        CHECK(task_start("urgent", step_that_counts, &count, 1000, 50) == -1 && errno == EPERM);
        usleep(20000);
        CHECK(counted(&count) == n);
    }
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
    test_log();
    test_tasks();
    test_app();
    if (failed)
        printf("%d checks failed\n", failed);
    else
        puts("ok");
    return failed != 0;
}
