/*
 * Tests of the C examples on a PC: what they make of the bytes and the
 * pulses of their chips. Built once for each example, with its name as a
 * macro: -DMCP3008, -DDHT22 or -DTASKS.
 */
#define main example_main
#if defined(MCP3008)
#include "analog_mcp3008.c"
#elif defined(DHT22)
#include "humidity_dht22.c"
#elif defined(TASKS)
#include "realtime_tasks.c"
#endif
#undef main

#include <stdio.h>
#include <stdlib.h>

static int failed;

#define CHECK(what)                                                    \
    do {                                                               \
        if (!(what)) {                                                 \
            printf("%s:%d: not true: %s\n", __FILE__, __LINE__, #what); \
            failed++;                                                  \
        }                                                              \
    } while (0)

#if defined(MCP3008)
static void test(void)
{
    static const uint8_t full[3] = { 0xFF, 0x03, 0xFF }, half[3] = { 0x00, 0xFA, 0x00 }, none[3] = { 0, 0, 0 };
    static const uint8_t no_chip[3] = { 0xFF, 0xFF, 0xFF };
    uint8_t tx[3];

    /* Figure 6-1 of the datasheet: start, single ended, channel 5. */
    mcp3008_request(5, tx);
    CHECK(tx[0] == 0x01 && tx[1] == 0xD0 && tx[2] == 0x00);
    mcp3008_request(0, tx);
    CHECK(tx[1] == 0x80);
    /* Only the 10 bits count: what the line showed before them does not. */
    CHECK(mcp3008_value(full) == 1023 && mcp3008_value(half) == 512 && mcp3008_value(none) == 0);
    /* A line that is high all the time is not an answer. */
    CHECK(mcp3008_value(no_chip) == -1);
    CHECK(millivolts(0) == 0 && millivolts(512) == 1650 && millivolts(1023) == 3297);
    /* A channel that the chip does not have, and a file that is no SPI bus. */
    errno = 0;
    CHECK(mcp3008_read(-1, 8) == -1 && errno == EINVAL);
    CHECK(mcp3008_read_mean(-1, 0, 4) == -1);
}
#elif defined(DHT22)
static void test(void)
{
    /* The example of the datasheet: 65.2 % and 35.1 C. */
    static const uint8_t warm[5] = { 0x02, 0x8C, 0x01, 0x5F, 0xEE }, cold[5] = { 0x01, 0x90, 0x80, 0x65, 0x76 };
    static const uint8_t wrong_check[5] = { 0x02, 0x8C, 0x01, 0x5F, 0xEF };
    static const uint8_t too_humid[5] = { 0x03, 0xE9, 0x00, 0x00, 0xEC }, too_hot[5] = { 0x00, 0x00, 0x03, 0x21, 0x24 };
    long pulses[PULSES_MAX];
    uint8_t data[5];
    double humidity = 0, celsius = 0;
    int i, count = 0;

    CHECK(dht22_decode(warm, &humidity, &celsius) == 0 && humidity == 65.2 && celsius == 35.1);
    CHECK(dht22_decode(cold, &humidity, &celsius) == 0 && humidity == 40.0 && celsius == -10.1);
    CHECK(dht22_decode(wrong_check, &humidity, &celsius) == -1);
    CHECK(dht22_decode(too_humid, &humidity, &celsius) == -1);
    CHECK(dht22_decode(too_hot, &humidity, &celsius) == -1);
    /* A value that was refused changes nothing. */
    CHECK(humidity == 40.0 && celsius == -10.1);

    /* A frame as the sensor sends it: its answer of 80 us, then 26 us for a 0 and 70 us for a 1. */
    pulses[count++] = 80;
    for (i = 0; i < 40; i++)
        pulses[count++] = warm[i / 8] >> (7 - i % 8) & 1 ? 70 : 26;
    CHECK(dht22_bits(pulses, count, data) == 0 && !memcmp(data, warm, 5));
    /* The same when the high before the answer was timed too. */
    CHECK(dht22_bits(pulses + 1, count - 1, data) == 0 && !memcmp(data, warm, 5));
    /* A frame that broke off. */
    CHECK(dht22_bits(pulses, 39, data) == -1 && dht22_bits(pulses, 0, data) == -1);

    CHECK(dew_point(65.2, 35.1) > 27.4 && dew_point(65.2, 35.1) < 27.8);
    /* Air at 100 % makes drops at its own temperature. */
    CHECK(fabs(dew_point(100.0, 20.0) - 20.0) < 0.01);
    CHECK(dew_point(0.0, 20.0) < -40.0);
}
#elif defined(TASKS)
static void test(void)
{
    int i;

    /* The control step takes the value of the sensor step, and its filter goes to it. */
    filtered = 20.0;
    pthread_mutex_lock(&input.lock);
    input.celsius = 40.0;
    pthread_mutex_unlock(&input.lock);
    control(NULL);
    CHECK(filtered > 20.0 && filtered < 20.2);
    for (i = 0; i < 5000; i++)
        control(NULL);
    CHECK(filtered > 39.9 && filtered <= 40.0);
    /* It does not wait when the value is held: it goes on with the last one. */
    pthread_mutex_lock(&input.lock);
    input.celsius = 90.0;
    control(NULL);
    pthread_mutex_unlock(&input.lock);
    CHECK(filtered <= 40.0);
}
#endif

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
    test();
    if (failed)
        printf("%d checks failed\n", failed);
    return failed != 0;
}
