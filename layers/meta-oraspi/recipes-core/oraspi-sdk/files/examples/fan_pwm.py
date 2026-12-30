#!/usr/bin/env python3
"""A fan that follows the temperature of the chip (hardware PWM at 25 kHz).

The speed is a curve, not a switch: off when cool, a lowest speed that the
fan can hold, then up to full speed. Three things make it work on a real
fan:

- It starts at full speed for a second: a fan at rest does not start at a
  low duty.
- It stops some degrees under the temperature where it starts, so it does
  not start and stop around one value.
- Without a temperature it runs at full speed. And when the program ends,
  the PWM pin is an input: a 4 wire fan then runs at full speed by itself.

Wiring (a 4 wire PC fan, with its own supply of 5 or 12 V)
    GND of the fan supply -> pin 6 (GND)
    PWM wire of the fan (blue) -> the collector of an NPN transistor, its
        emitter to GND, its base through 1 kOhm to pin 12 (PWM_0). The fan
        pulls its PWM wire up to 5 V, which a pin must not get. The
        transistor turns the signal over: INVERTED says so.

Run:      python3 fan_pwm.py
Service:  dev service add fan python3 examples/fan_pwm.py
"""
import time

from oraspi import *

FAN = PWM_0
# What 4 wire fans are made for: 25 kHz, above what a person hears.
FAN_HZ = 25000
INVERTED = True
PERIOD_S = 2


class FanCurve:
    """The duty (0.0 to 1.0) for a temperature."""

    def __init__(self, low=45.0, high=70.0, minimum=0.3, hysteresis=3.0, kick_s=1.0):
        self.low = low
        self.high = high
        self.minimum = minimum
        self.hysteresis = hysteresis
        self.kick_s = kick_s
        self._started = None    # when the fan was started. None: it is at rest.

    def duty(self, celsius, now):
        if celsius is None:
            # Not knowing is a case for full speed.
            if self._started is None:
                self._started = now
            return 1.0
        if self._started is None:
            if celsius < self.low:
                return 0.0
            self._started = now
        elif celsius < self.low - self.hysteresis:
            self._started = None
            return 0.0
        share = (celsius - self.low) / (self.high - self.low)
        if share >= 1 or now - self._started < self.kick_s:
            return 1.0
        return self.minimum + (1.0 - self.minimum) * max(share, 0.0)


def main():
    curve = FanCurve()
    fan = PWM(FAN, FAN_HZ, 1.0 if INVERTED else 0.0)
    told = None
    while True:
        try:
            celsius = board_temperature()
        except (OSError, ValueError):
            celsius = None
        duty = curve.duty(celsius, time.monotonic())
        fan.duty = 1.0 - duty if INVERTED else duty
        # A line for each step of 10 percent, not for each reading.
        step = round(duty * 10)
        if step != told:
            told = step
            log_info("fan at %d%%, chip at %s", round(duty * 100),
                     "an unknown temperature" if celsius is None else "%.1f C" % celsius)
        delay_ms(PERIOD_S * 1000)


if __name__ == "__main__":
    app_run(main)
