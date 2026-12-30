#!/usr/bin/env python3
"""A thermostat: a DS18B20 temperature sensor switches a relay.

What makes it more than "on under 21 degrees":

- Hysteresis: on under the low edge of a band and off over the high edge,
  so the relay does not chatter around one value.
- Shortest on and off times, to protect a compressor or a pump.
- A reading that cannot be true is not used.
- Without a good reading for some time the output goes off. And when the
  program ends, for any reason, the relay pin is an input again.

Wiring (set pin 7 to 1-Wire in "oraspi menu" first)
    Sensor: VCC -> pin 1 (3.3 V), GND -> pin 6, DATA -> pin 7 (GPIO 4),
            and 4.7 kOhm between DATA and 3.3 V.
    Relay:  the input of the relay module -> pin 11 (GPIO 17). The module
            has its own transistor: a pin gives 16 mA at most, not enough
            for a coil.

Run:      python3 thermostat_ds18b20.py
Service:  dev service add thermostat python3 examples/thermostat_ds18b20.py
"""
import time

from oraspi import *

RELAY = GPIO_17
# The level that switches the relay on. 0 for a module that switches on low.
RELAY_ON = 1
SETPOINT = 21.0
HYSTERESIS = 0.5
MIN_ON_S = 60
MIN_OFF_S = 60
PERIOD_S = 5


def valid(celsius):
    """False for what the sensor cannot have measured.

    That is no reading, a value out of its range, and 85.0: the sensor holds
    that value after power-on, before its first measurement.
    """
    return celsius is not None and -55.0 <= celsius <= 125.0 and celsius != 85.0


class Thermostat:
    """The state of the output for a setpoint. heating=False cools: on when it is too warm."""

    def __init__(self, setpoint, hysteresis=HYSTERESIS, min_on=MIN_ON_S, min_off=MIN_OFF_S, heating=True,
                 misses=3):
        self.setpoint = setpoint
        self.hysteresis = hysteresis
        self.min_on = min_on
        self.min_off = min_off
        self.heating = heating
        self.misses = misses
        self.on = False
        self._since = None      # when the output was switched last
        self._missed = 0

    def update(self, celsius, now):
        """Take a reading (None: no good one) and return the state for the output."""
        if celsius is None:
            self._missed += 1
            # Safety first: the shortest on time does not hold the output on.
            if self._missed >= self.misses and self.on:
                self.on = False
                self._since = now
            return self.on
        self._missed = 0
        cold = celsius < self.setpoint - self.hysteresis
        warm = celsius > self.setpoint + self.hysteresis
        if self.heating:
            want = True if cold else False if warm else self.on
        else:
            want = True if warm else False if cold else self.on
        if want != self.on:
            held = self.min_on if self.on else self.min_off
            if self._since is None or now - self._since >= held:
                self.on = want
                self._since = now
        return self.on


def read_sensor():
    """Degrees Celsius, or None."""
    try:
        celsius = w1_temperature()
    except (OSError, ValueError):
        return None
    return celsius if valid(celsius) else None


def main():
    relay = Pin(RELAY, GPIO_OUT, value=not RELAY_ON)
    control = Thermostat(SETPOINT)
    on = False
    missing = False
    log_info("setpoint %.1f C, band %.1f C", SETPOINT, 2 * HYSTERESIS)
    while True:
        # A measurement of the sensor takes 0.75 s.
        celsius = read_sensor()
        if (celsius is None) != missing:
            missing = celsius is None
            if missing:
                log_warn('no reading from the sensor. Is pin 7 set to 1-Wire in "oraspi menu"?')
            else:
                log_info("the sensor is back")
        want = control.update(celsius, time.monotonic())
        if want != on:
            on = want
            relay.write(RELAY_ON if on else not RELAY_ON)
            log_info("relay %s%s", "on" if on else "off", "" if celsius is None else " at %.2f C" % celsius)
        delay_ms(PERIOD_S * 1000)


if __name__ == "__main__":
    app_run(main)
