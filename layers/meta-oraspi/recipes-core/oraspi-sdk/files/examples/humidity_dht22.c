/*
 * Humidity and temperature with a DHT22 (AM2302) sensor.
 *
 * The sensor has its own protocol on one wire: after a start pulse it sends
 * 40 bits, and the length of each high pulse says if the bit is 0 (26 us)
 * or 1 (70 us). That is 5 ms of exact timing. So the reading runs in a task
 * with a real-time priority, where no other program cuts into it, and the
 * slow work (the log) stays in the main loop. A frame is used only when its
 * check byte and its values are right.
 *
 * Wiring
 *     VCC  -> pin 1 (3.3 V)        GND -> pin 6
 *     DATA -> pin 15 (GPIO 22), and 10 kOhm between DATA and 3.3 V.
 *             A sensor on a small board has this resistor on it.
 *
 * Build:  make humidity_dht22
 * Run:    ./humidity_dht22
 */
#include <errno.h>
#include <math.h>
#include <pthread.h>
#include <string.h>

#include <oraspi.h>

#define SENSOR GPIO_22
/* The sensor measures once in two seconds. Asked more often, it repeats itself. */
#define PERIOD_US 2500000
#define PRIORITY 50
/* The start: the line low for 1 ms or more. */
#define START_US 1200
/* No level of a frame lasts longer than 80 us. */
#define TIMEOUT_US 200
/* A high pulse longer than this is a 1. */
#define ONE_US 50
/* The answer of the sensor, 40 bits, and room for one more. */
#define PULSES_MAX 43

/* Ask for a frame and time its high pulses. Returns how many came. */
static int dht22_pulses(unsigned pin, long pulses[PULSES_MAX])
{
    int count = 0;
    long us;

    gpio_write(pin, 0);
    gpio_mode(pin, GPIO_OUT);
    delay_us(START_US);
    /* The line is free: the resistor pulls it high, then the sensor answers. */
    gpio_mode(pin, GPIO_IN);
    while (count < PULSES_MAX && (us = gpio_pulse_in(pin, 1, TIMEOUT_US)) >= 0)
        pulses[count++] = us;
    return count;
}

/* The 5 bytes of a frame: its last 40 pulses are the bits. -1 when there are too few. */
static int dht22_bits(const long *pulses, int count, uint8_t data[5])
{
    int i;

    if (count < 40)
        return -1;
    pulses += count - 40;
    memset(data, 0, 5);
    for (i = 0; i < 40; i++)
        data[i / 8] = (uint8_t)(data[i / 8] << 1 | (pulses[i] > ONE_US));
    return 0;
}

/* Percent and degrees Celsius from the 5 bytes. -1 when the check byte is wrong, or a value that the sensor cannot give. */
static int dht22_decode(const uint8_t data[5], double *humidity, double *celsius)
{
    int tenths_h = data[0] << 8 | data[1];
    int tenths_c = (data[2] & 0x7F) << 8 | data[3];
    int below_zero = data[2] & 0x80;

    if (((data[0] + data[1] + data[2] + data[3]) & 0xFF) != data[4])
        return -1;
    if (tenths_h > 1000 || tenths_c > (below_zero ? 400 : 800))
        return -1;
    *humidity = tenths_h / 10.0;
    *celsius = (below_zero ? -tenths_c : tenths_c) / 10.0;
    return 0;
}

/* The temperature at which this air starts to make water drops (Magnus formula). */
static double dew_point(double humidity, double celsius)
{
    double g = log((humidity < 0.1 ? 0.1 : humidity) / 100.0) + 17.62 * celsius / (243.12 + celsius);

    return 243.12 * g / (17.62 - g);
}

/* What the task hands to the main loop. */
static struct {
    pthread_mutex_t lock;
    double humidity, celsius;
    unsigned good, bad;
} latest = { PTHREAD_MUTEX_INITIALIZER, 0, 0, 0, 0 };

/* The task: one reading. Nothing in it waits for a file or the log. */
static void sample(void *arg)
{
    long pulses[PULSES_MAX];
    uint8_t data[5];
    double humidity = 0, celsius = 0;
    int good;

    (void)arg;
    good = dht22_bits(pulses, dht22_pulses(SENSOR, pulses), data) == 0 &&
           dht22_decode(data, &humidity, &celsius) == 0;
    pthread_mutex_lock(&latest.lock);
    if (good) {
        latest.humidity = humidity;
        latest.celsius = celsius;
        latest.good++;
    } else {
        latest.bad++;
    }
    pthread_mutex_unlock(&latest.lock);
}

static int app(void)
{
    double humidity, celsius;
    unsigned good, bad, seen_good = 0, seen_bad = 0, misses = 0;
    int task;

    gpio_pull(SENSOR, PULL_UP);
    task = task_start("dht22", sample, NULL, PERIOD_US, PRIORITY);
    if (task < 0 && errno == EPERM) {
        log_warn("no real-time priority without root: more readings will fail");
        task = task_start("dht22", sample, NULL, PERIOD_US, 0);
    }
    if (task < 0) {
        log_error("the task did not start (%s)", strerror(errno));
        return 1;
    }
    while (app_running()) {
        delay_us(PERIOD_US);
        pthread_mutex_lock(&latest.lock);
        humidity = latest.humidity;
        celsius = latest.celsius;
        good = latest.good;
        bad = latest.bad;
        pthread_mutex_unlock(&latest.lock);
        if (good != seen_good) {
            log_info("%.1f %%  %.1f C  dew point %.1f C  (%u of %u readings good)", humidity, celsius,
                     dew_point(humidity, celsius), good, good + bad);
            misses = 0;
        } else if (bad != seen_bad && ++misses == 5) {
            /* One wrong frame now and then is normal. Five in a row is the wiring. */
            log_warn("no reading for %u tries. Check the wiring, and the 10 kOhm between DATA and 3.3 V.", misses);
        }
        seen_good = good;
        seen_bad = bad;
    }
    return 0;
}

int main(void)
{
    return app_run(app);
}
