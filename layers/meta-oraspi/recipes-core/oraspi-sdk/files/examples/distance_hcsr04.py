#!/usr/bin/env python3
"""Distance with an HC-SR04 ultrasonic sensor.

The sensor sends a burst of sound when its trigger pin gets a pulse of 10 us.
Then it holds its echo pin high for as long as the sound was on its way. The
time is measured to a microsecond (Pin.pulse_in), the speed of sound is
taken for the temperature of the air, and the median of several readings
drops the wrong ones.

Wiring
    VCC  -> pin 2 (5 V)         GND -> pin 6
    TRIG -> pin 16 (GPIO 23)
    ECHO -> pin 18 (GPIO 24), through a divider. The sensor gives 5 V and a
            pin of the board takes 3.3 V at most: 1 kOhm from ECHO to the
            pin, and 2 kOhm from the pin to GND.

Run:  python3 distance_hcsr04.py
"""
from oraspi import *

TRIGGER = GPIO_23
ECHO = GPIO_24
AIR_CELSIUS = 20.0

# From the datasheet of the sensor.
TRIGGER_US = 10
RANGE_CM = (2.0, 400.0)
# The way to 4 m and back takes 23 ms. With nothing in range the echo pin
# stays high for 38 ms.
ECHO_TIMEOUT_US = 30000
# The time for the sound of one reading to die away before the next one.
GAP_MS = 60


def speed_of_sound(celsius):
    """Metres a second, in dry air."""
    return 331.3 + 0.606 * celsius


def distance_cm(echo_us, celsius=AIR_CELSIUS):
    """Half the way of the sound: it goes to the object and back."""
    return echo_us * speed_of_sound(celsius) / 20000.0


class HCSR04:
    """The sensor on two pins: trigger is an output, echo an input."""

    def __init__(self, trigger, echo, celsius=AIR_CELSIUS, gap_ms=GAP_MS):
        self.trigger = trigger
        self.echo = echo
        self.celsius = celsius
        self.gap_ms = gap_ms

    def read(self):
        """One reading in cm. None: no echo, or a distance that the sensor cannot measure."""
        self.trigger.pulse(TRIGGER_US)
        echo_us = self.echo.pulse_in(1, ECHO_TIMEOUT_US)
        if echo_us is None:
            return None
        cm = distance_cm(echo_us, self.celsius)
        return cm if RANGE_CM[0] <= cm <= RANGE_CM[1] else None

    def read_median(self, n=5):
        """The median of n readings. None when no more than half of them were good."""
        good = []
        for i in range(n):
            if i:
                delay_ms(self.gap_ms)
            cm = self.read()
            if cm is not None:
                good.append(cm)
        if len(good) * 2 <= n:
            return None
        good.sort()
        return good[len(good) // 2]


def main():
    sensor = HCSR04(Pin(TRIGGER, GPIO_OUT, value=0), Pin(ECHO, GPIO_IN))
    # The first call loads the exact timer (see Pin.pulse_in): its result is not used.
    sensor.read()
    delay_ms(GAP_MS)
    missed = 0
    while True:
        cm = sensor.read_median()
        if cm is None:
            missed += 1
            if missed == 5:
                log_warn("no echo for %d readings: nothing in range, or the wiring is wrong", missed)
        else:
            if missed >= 5:
                log_info("the echo is back")
            missed = 0
            log_info("%.1f cm", cm)
        delay_ms(500)


if __name__ == "__main__":
    app_run(main)
