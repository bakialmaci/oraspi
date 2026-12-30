#!/usr/bin/env python3
"""Roll and pitch from an MPU6050 motion sensor (I2C).

The accelerometer knows where down is, but shakes with every move. The
gyroscope is smooth, but its angle drifts away with time. A complementary
filter takes the fast changes from the gyroscope and the slow truth from
the accelerometer. The loop runs at a fixed rate and counts the steps that
came late, so the numbers tell how well the timing holds.

Wiring (set pins 3 and 5 to I2C in "oraspi menu" first)
    VCC -> pin 1 (3.3 V)        GND -> pin 6
    SDA -> pin 3 (I2C_1_SDA)    SCL -> pin 5 (I2C_1_SCL)

Run:  python3 motion_mpu6050.py
      Keep the sensor still for the first second: the rest value of the
      gyroscope is measured then.
"""
import math
import struct

from oraspi import *

# The second address is for a sensor with its AD0 pin high. The one that
# answers is used.
ADDRESSES = (0x68, 0x69)
RATE_HZ = 100

CHIPS = {0x68: "MPU6050", 0x70: "MPU6500", 0x71: "MPU9250", 0x73: "MPU9255"}

# Registers of the datasheet.
SMPLRT_DIV = 0x19
CONFIG = 0x1A
GYRO_CONFIG = 0x1B
ACCEL_CONFIG = 0x1C
ACCEL_XOUT_H = 0x3B
PWR_MGMT_1 = 0x6B
WHO_AM_I = 0x75

# Steps of the raw values at the ranges that are set below.
STEPS_G = 16384.0       # for 1 g, at +-2 g
STEPS_DPS = 131.0       # for 1 degree a second, at +-250 degrees a second


class MPU6050:
    def __init__(self, bus, addr=ADDRESSES[0]):
        self.bus = bus
        self.addr = addr
        chip = bus.read_reg(addr, WHO_AM_I)[0]
        if chip not in CHIPS:
            raise OSError("the chip at 0x%02x says it is 0x%02x: not an MPU6050" % (addr, chip))
        self.name = CHIPS[chip]
        self.bias = (0.0, 0.0, 0.0)
        # Wake up, with the clock of the gyroscope: steadier than the one inside.
        bus.write_reg(addr, PWR_MGMT_1, 0x01)
        # Low pass filter at 44 Hz, and 1 kHz / (1 + 9) = 100 measurements a second.
        bus.write_reg(addr, CONFIG, 0x03)
        bus.write_reg(addr, SMPLRT_DIV, 9)
        bus.write_reg(addr, GYRO_CONFIG, 0x00)
        bus.write_reg(addr, ACCEL_CONFIG, 0x00)

    def read(self):
        """(ax, ay, az) in g and (gx, gy, gz) in degrees a second, as one tuple of six."""
        # One read for all: the values are of the same moment then.
        ax, ay, az, _, gx, gy, gz = struct.unpack(">7h", self.bus.read_reg(self.addr, ACCEL_XOUT_H, 14))
        bx, by, bz = self.bias
        return (ax / STEPS_G, ay / STEPS_G, az / STEPS_G,
                gx / STEPS_DPS - bx, gy / STEPS_DPS - by, gz / STEPS_DPS - bz)

    def calibrate(self, samples=100, gap_ms=10):
        """Measure what the gyroscope shows at rest, and take that off from now on. Keep the sensor still."""
        self.bias = (0.0, 0.0, 0.0)
        sums = [0.0, 0.0, 0.0]
        for _ in range(samples):
            reading = self.read()
            for i in range(3):
                sums[i] += reading[3 + i]
            delay_ms(gap_ms)
        self.bias = tuple(s / samples for s in sums)


class Attitude:
    """Roll and pitch in degrees, from both sensors.

    alpha is how much of a step comes from the gyroscope: nearer to 1 is
    smoother, and slower to correct a drift.
    """

    def __init__(self, alpha=0.98):
        self.alpha = alpha
        self.roll = self.pitch = None

    def update(self, ax, ay, az, gx, gy, dt):
        roll = math.degrees(math.atan2(ay, az))
        pitch = math.degrees(math.atan2(-ax, math.sqrt(ay * ay + az * az)))
        if self.roll is None:
            # The start is where gravity says: no slow run-in from zero.
            self.roll, self.pitch = roll, pitch
            return self.roll, self.pitch
        alpha = self.alpha
        # While the sensor is moved hard, the accelerometer does not show down.
        if not 0.85 < math.sqrt(ax * ax + ay * ay + az * az) < 1.15:
            alpha = 1.0
        self.roll = alpha * (self.roll + gx * dt) + (1.0 - alpha) * roll
        self.pitch = alpha * (self.pitch + gy * dt) + (1.0 - alpha) * pitch
        return self.roll, self.pitch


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
    try:
        imu = MPU6050(bus, find(bus))
    except OSError as e:
        log_error("no sensor (%s). Check the four wires, then: pins i2c", e)
        return 1
    log_info("%s found at 0x%02X. Keep it still: measuring the rest value of the gyroscope.", imu.name, imu.addr)
    imu.calibrate()
    attitude = Attitude()
    period_us = 1000000 // RATE_HZ
    due = last = micros()
    steps = late = 0
    while True:
        now = micros()
        ax, ay, az, gx, gy, _ = imu.read()
        roll, pitch = attitude.update(ax, ay, az, gx, gy, (now - last) / 1e6)
        last = now
        steps += 1
        if steps % (RATE_HZ // 2) == 0:
            log_info("roll %6.1f  pitch %6.1f  (%d of %d steps late)", roll, pitch, late, steps)
        # The next step is due on a fixed grid: the time that a step takes does not add up.
        due += period_us
        wait = due - micros()
        if wait > 0:
            delay_us(wait)
        else:
            late += 1
            due = micros()


if __name__ == "__main__":
    app_run(main)
