# Examples

One file for each sensor or job. Each file is a whole program: the driver of
the chip, the checks, the log and a clean end. Copy one, keep what you need.

Type `dev` on the board and you are in `/work`. The examples are in
`/work/examples`. A file that you change or remove here stays as you left it,
also after an update of the board.

```sh
dev
python3 examples/display_ssd1306.py     # Ctrl-C stops it
```

## The list

| File | Hardware | Bus | What it shows |
|---|---|---|---|
| `display_ssd1306.py` | OLED display 128x64 | I2C | A status screen. Only the parts of the picture that changed are sent. |
| `display_lcd1602.py` | Character LCD 16x2 or 20x4 with a PCF8574 backpack | I2C | The start of the datasheet, signs of your own, and only the signs that changed are sent. |
| `pressure_bmp280.py` | BMP280 or BME280 | I2C | The sums of the datasheet with the calibration of the chip, and the altitude. |
| `motion_mpu6050.py` | MPU6050 accelerometer and gyroscope | I2C | Roll and pitch with a complementary filter, in a loop at a fixed rate. |
| `gps_nmea.py` | GPS receiver (NEO-6M and the like) | UART | Position, speed and time. A damaged line changes nothing. |
| `distance_hcsr04.py` | HC-SR04 ultrasonic sensor | 2 pins | Pulses timed to a microsecond, and the median of several readings. |
| `thermostat_ds18b20.py` | DS18B20 and a relay | 1-Wire, 1 pin | Hysteresis, shortest on and off times, and a safe state without a reading. |
| `fan_pwm.py` | 4 wire fan | PWM | A fan curve at 25 kHz with a start kick. |
| `button_events.py` | A button | 1 pin | Click, double click and long press, with no processor time while nothing happens. |
| `humidity_dht22.c` | DHT22 (AM2302) | 1 pin | A protocol with exact timing, read in a real-time task. |
| `analog_mcp3008.c` | MCP3008 analog inputs | SPI | Eight channels in millivolts, the mean of several conversions. |
| `realtime_tasks.c` | none | none | A 1 kHz loop next to slower work, with numbers for the timing. |
| `web_api.py` | none (the green LED) | network | A web page and a JSON API that stay up on a network they do not trust. |
| `telemetry_mqtt.py` | none | network | Readings to an MQTT broker over a network that comes and goes. |
| `service_watchdog.py` | none (the green LED) | none | The frame of a service that must not stop: watchdog, backoff, signs of life. |

The wiring is at the top of each file. I2C, SPI, the serial port and 1-Wire
are functions of header pins: set them in `./oraspi menu` on the PC, then
send the build with `./oraspi ota`. `pins` on the board shows what each pin
does now, and `pins i2c` lists the chips that answer on the I2C bus. A chip
that can have one of two I2C addresses is found by the example at the one it
has.

## Run

```sh
python3 examples/pressure_bmp280.py
ORASPI_LOG=debug python3 examples/web_api.py     # more lines in the log
```

The C examples are built with the library in a moment:

```sh
cd examples
make realtime_tasks
./realtime_tasks
```

## As a service

A service starts at every boot and is started again when it ends:

```sh
dev service add display python3 examples/display_ssd1306.py
dev service log display -f
dev service remove display
```

## What every example does

- It runs in `app_run`. When it ends, by Ctrl-C, a stop signal or an error,
  the pins that it made outputs are inputs again, its PWM is off and its
  watchdog is stopped.
- It writes a log with the time and a level. A problem is logged once when it
  starts and once when it is over, not every second.
- A sensor that is unplugged does not end it: it tries again, and says so.
- What comes from outside is checked before it is used: a check byte, a
  range, a length.

## On a PC

The parts that do not need the chip are tested on a PC, with the values of
the datasheets (`tests/test_examples.py` and `tests/test_examples.c` in the
project). With `ORASPI_MEM=FILE` a file takes the place of the registers, so
an example can also be started there.
