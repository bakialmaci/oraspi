#!/usr/bin/env python3
"""Air pressure, temperature and altitude with a BMP280 (I2C).

The chip gives raw numbers. Each chip has its own calibration in its memory,
and the sums of the datasheet turn the raw numbers into degrees and pascals
with it. This file does those sums, and gives the altitude that belongs to
the pressure. A BME280 works too: its pressure and temperature are the same.

Wiring (set pins 3 and 5 to I2C in "oraspi menu" first)
    VCC -> pin 1 (3.3 V)        GND -> pin 6
    SDA -> pin 3 (I2C_1_SDA)    SCL -> pin 5 (I2C_1_SCL)

Run:  python3 pressure_bmp280.py
"""
import struct

from oraspi import *

# The second address is for a sensor with its SDO pin high. The one that
# answers is used.
ADDRESSES = (0x76, 0x77)
# The pressure at sea level now, from a weather report: the altitude is as
# exact as this value is.
SEA_LEVEL_HPA = 1013.25
PERIOD_S = 2
RETRY_S = 5

CHIPS = {0x58: "BMP280", 0x60: "BME280"}

# Registers of the datasheet.
CALIBRATION = 0x88
CHIP_ID = 0xD0
RESET = 0xE0
STATUS = 0xF3
CTRL_MEAS = 0xF4
CONFIG = 0xF5
DATA = 0xF7

# The value of a data register before the first measurement.
NO_DATA = 0x80000


class BMP280:
    def __init__(self, bus, addr=ADDRESSES[0]):
        self.bus = bus
        self.addr = addr
        chip = bus.read_reg(addr, CHIP_ID)[0]
        if chip not in CHIPS:
            raise OSError("the chip at 0x%02x says it is 0x%02x: not a BMP280 or BME280" % (addr, chip))
        self.name = CHIPS[chip]
        bus.write_reg(addr, RESET, 0xB6)
        # After a reset the chip copies its calibration: bit 0 of the status is set until that is done.
        for _ in range(10):
            delay_ms(2)
            if not bus.read_reg(addr, STATUS)[0] & 1:
                break
        else:
            raise OSError("the %s does not come out of its reset" % self.name)
        self.calibration = struct.unpack("<HhhHhhhhhhhh", bus.read_reg(addr, CALIBRATION, 24))
        # The setting of the datasheet for the best resolution indoors:
        # filter 16, and no pause between two measurements.
        bus.write_reg(addr, CONFIG, 4 << 2)
        # Temperature x2, pressure x16, and the mode that measures all the time.
        bus.write_reg(addr, CTRL_MEAS, 2 << 5 | 5 << 2 | 3)

    def read(self):
        """(degrees Celsius, hPa), or None before the first measurement is done."""
        # One read for both: they are of the same measurement then.
        raw = self.bus.read_reg(self.addr, DATA, 6)
        adc_p = raw[0] << 12 | raw[1] << 4 | raw[2] >> 4
        adc_t = raw[3] << 12 | raw[4] << 4 | raw[5] >> 4
        if adc_t == NO_DATA or adc_p == NO_DATA:
            return None
        return self.compensate(adc_t, adc_p)

    def compensate(self, adc_t, adc_p):
        """The sums of the datasheet (chapter 8.1), with the calibration of this chip."""
        t1, t2, t3, p1, p2, p3, p4, p5, p6, p7, p8, p9 = self.calibration
        a = (adc_t / 16384.0 - t1 / 1024.0) * t2
        b = (adc_t / 131072.0 - t1 / 8192.0) ** 2 * t3
        t_fine = a + b
        a = t_fine / 2.0 - 64000.0
        b = a * a * p6 / 32768.0
        b = b + a * p5 * 2.0
        b = b / 4.0 + p4 * 65536.0
        a = (p3 * a * a / 524288.0 + p2 * a) / 524288.0
        a = (1.0 + a / 32768.0) * p1
        if a == 0:
            raise OSError("the calibration of the %s is empty" % self.name)
        p = 1048576.0 - adc_p
        p = (p - b / 4096.0) * 6250.0 / a
        a = p9 * p * p / 2147483648.0
        b = p * p8 / 32768.0
        p = p + (a + b + p7) / 16.0
        return t_fine / 5120.0, p / 100.0


def altitude(hpa, sea_level_hpa=SEA_LEVEL_HPA):
    """Metres over the sea for a pressure, by the international barometric formula."""
    return 44330.0 * (1.0 - (hpa / sea_level_hpa) ** (1 / 5.255))


def sea_level(hpa, altitude_m):
    """The pressure at sea level, for a sensor at a known altitude: the value of a weather report."""
    return hpa / (1.0 - altitude_m / 44330.0) ** 5.255


def find(bus):
    """The address of the sensor: the first one of ADDRESSES that answers."""
    for addr in ADDRESSES:
        if bus.probe(addr):
            return addr
    raise OSError("nothing answers at " + " or ".join("0x%02X" % addr for addr in ADDRESSES))


def main():
    try:
        bus = I2C(I2C_1)
    except OSError as e:
        log_error('no I2C bus (%s). Set pins 3 and 5 to I2C in "oraspi menu".', e)
        return 1
    sensor = None
    while True:
        try:
            if sensor is None:
                # Also after the sensor was unplugged: it comes back with its settings gone.
                sensor = BMP280(bus, find(bus))
                log_info("%s found at 0x%02X", sensor.name, sensor.addr)
            reading = sensor.read()
            if reading:
                celsius, hpa = reading
                log_info("%.2f C  %.2f hPa  %.1f m", celsius, hpa, altitude(hpa))
            delay_ms(PERIOD_S * 1000)
        except OSError as e:
            log_warn("no reading from the sensor (%s). Trying again in %d s.", e, RETRY_S)
            sensor = None
            delay_ms(RETRY_S * 1000)


if __name__ == "__main__":
    app_run(main)
