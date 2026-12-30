/*
 * Tasks with real-time priorities: a loop at 1 kHz next to slower work, and
 * numbers that tell how well the timing holds.
 *
 * A task with a real-time priority runs before every normal program of the
 * board. So a control loop keeps its rhythm while the board compiles, logs
 * or serves a web page. This program starts three levels:
 *
 *     control   1 kHz, priority 80    what must not be late. No file, no log.
 *     sensor    10 Hz, priority 40    reads the temperature, which is a file.
 *     main      normal                writes the log.
 *
 * Every 5 seconds it writes for each task: the steps, the periods that were
 * lost, the latest start of a step and the longest step. Give the board
 * work in another shell and watch the numbers:
 *
 *     dev sh -c 'while :; do :; done'
 *
 * Build:  make realtime_tasks
 * Run:    ./realtime_tasks
 */
#include <errno.h>
#include <pthread.h>
#include <string.h>

#include <oraspi.h>

#define CONTROL_US 1000
#define CONTROL_PRIORITY 80
#define SENSOR_US 100000
#define SENSOR_PRIORITY 40
#define REPORT_MS 5000
/* A GPIO number to see the rhythm on an oscilloscope: the pin changes with every step. -1: no pin. */
#define SCOPE_PIN (-1)

/* What the sensor task hands to the control loop. */
static struct {
    pthread_mutex_t lock;
    double celsius;
} input = { PTHREAD_MUTEX_INITIALIZER, 0 };

static double filtered;

/* The control loop. Put your own sums here: read an input, set an output. */
static void control(void *arg)
{
    static double celsius;

    (void)arg;
    /* It never waits for the slower task: when that one holds the value now, the last one is used. */
    if (pthread_mutex_trylock(&input.lock) == 0) {
        celsius = input.celsius;
        pthread_mutex_unlock(&input.lock);
    }
    /* A low pass filter, as a place holder for a controller. */
    filtered += (celsius - filtered) / 256;
    if (SCOPE_PIN >= 0)
        gpio_toggle((unsigned)SCOPE_PIN);
}

static void sensor(void *arg)
{
    double celsius = board_temperature();

    (void)arg;
    pthread_mutex_lock(&input.lock);
    input.celsius = celsius;
    pthread_mutex_unlock(&input.lock);
}

static void report(const char *name, int task)
{
    struct task_stats stats;

    if (task_stats(task, &stats) == 0)
        log_info("%-7s %7u steps, %u lost, latest start %u us, longest step %u us", name, (unsigned)stats.runs,
                 (unsigned)stats.missed, (unsigned)stats.late_us_max, (unsigned)stats.run_us_max);
}

static int app(void)
{
    int control_task, sensor_task;

    if (SCOPE_PIN >= 0)
        gpio_mode((unsigned)SCOPE_PIN, GPIO_OUT);
    filtered = board_temperature();
    sensor_task = task_start("sensor", sensor, NULL, SENSOR_US, SENSOR_PRIORITY);
    control_task = task_start("control", control, NULL, CONTROL_US, CONTROL_PRIORITY);
    if (sensor_task < 0 || control_task < 0) {
        log_error("a task did not start (%s). A real-time priority needs root.", strerror(errno));
        return 1;
    }
    log_info("control every %d us at priority %d, sensor every %d ms at priority %d", CONTROL_US, CONTROL_PRIORITY,
             SENSOR_US / 1000, SENSOR_PRIORITY);
    while (app_running()) {
        delay_ms(REPORT_MS);
        report("control", control_task);
        report("sensor", sensor_task);
        log_info("the chip is at %.1f C", filtered);
    }
    return 0;
}

int main(void)
{
    return app_run(app);
}
