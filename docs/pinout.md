# The header of the Raspberry Pi Zero W

The 40 pin header, as the board is drawn in `./oraspi menu` and by `pins`:
pin 1 is the square one, next to the SD card. Odd positions are the row at
the inside of the board, even positions the row at its edge.

The tables below are made from the tables in
[oraspi.py](../layers/meta-oraspi/recipes-core/oraspi-sdk/files/oraspi.py). The
tests check that `oraspi.h`, `oraspi.py` and the settings menu hold the same
ones.

## Positions

"In this image" is the function with the default settings. `./oraspi menu`
changes it for each pin.

| In this image | Name in the library | GPIO | Pin | Pin | GPIO | Name in the library | In this image |
|---|---|---|---|---|---|---|---|
|  |  | 3.3 V | 1 | 2 | 5 V |  |  |
| I2C SDA | `GPIO_2`, `PIN_3` | GPIO2 | 3 | 4 | 5 V |  |  |
| I2C SCL | `GPIO_3`, `PIN_5` | GPIO3 | 5 | 6 | ground |  |  |
| free | `GPIO_4`, `PIN_7` | GPIO4 | 7 | 8 | GPIO14 | `GPIO_14`, `PIN_8` | console TX |
|  |  | ground | 9 | 10 | GPIO15 | `GPIO_15`, `PIN_10` | console RX |
| free | `GPIO_17`, `PIN_11` | GPIO17 | 11 | 12 | GPIO18 | `GPIO_18`, `PIN_12` | free |
| free | `GPIO_27`, `PIN_13` | GPIO27 | 13 | 14 | ground |  |  |
| free | `GPIO_22`, `PIN_15` | GPIO22 | 15 | 16 | GPIO23 | `GPIO_23`, `PIN_16` | free |
|  |  | 3.3 V | 17 | 18 | GPIO24 | `GPIO_24`, `PIN_18` | free |
| SPI MOSI | `GPIO_10`, `PIN_19` | GPIO10 | 19 | 20 | ground |  |  |
| SPI MISO | `GPIO_9`, `PIN_21` | GPIO9 | 21 | 22 | GPIO25 | `GPIO_25`, `PIN_22` | free |
| SPI SCLK | `GPIO_11`, `PIN_23` | GPIO11 | 23 | 24 | GPIO8 | `GPIO_8`, `PIN_24` | SPI CE0 |
|  |  | ground | 25 | 26 | GPIO7 | `GPIO_7`, `PIN_26` | SPI CE1 |
| free | `GPIO_0`, `PIN_27` | GPIO0 | 27 | 28 | GPIO1 | `GPIO_1`, `PIN_28` | free |
| free | `GPIO_5`, `PIN_29` | GPIO5 | 29 | 30 | ground |  |  |
| free | `GPIO_6`, `PIN_31` | GPIO6 | 31 | 32 | GPIO12 | `GPIO_12`, `PIN_32` | free |
| free | `GPIO_13`, `PIN_33` | GPIO13 | 33 | 34 | ground |  |  |
| free | `GPIO_19`, `PIN_35` | GPIO19 | 35 | 36 | GPIO16 | `GPIO_16`, `PIN_36` | free |
| free | `GPIO_26`, `PIN_37` | GPIO26 | 37 | 38 | GPIO20 | `GPIO_20`, `PIN_38` | free |
|  |  | ground | 39 | 40 | GPIO21 | `GPIO_21`, `PIN_40` | free |

## Things to know

- The pins work at 3.3 V. A GPIO pin does not survive 5 V.
- After a reset GPIO 0 to 8 have a pull-up and the others a pull-down, until
  a setting or a program changes it. `gpio_reset_pull()` gives this.
- GPIO 2 and 3 have a fixed 1.8 kOhm pull-up to 3.3 V on the board, for I2C.
- GPIO 0 and 1 are read by the firmware at power-on, to look for the EEPROM
  of a HAT.
- GPIO 14 and 15 are the serial console with the default settings.
- Hardware PWM has two channels. Channel 0 is on GPIO 18 (`PWM_0`) and
  GPIO 12 (`PWM_0_ALT`), channel 1 on GPIO 19 (`PWM_1`) and GPIO 13
  (`PWM_1_ALT`). The two pins of a channel carry the same signal.

## Alternate functions

Each pin can be an input, an output, or one of six alternate functions.
These are the names of table 6-31 in the BCM2835 datasheet, and what
`gpio_alt_name()` returns. `gpio_mode(GPIO_18, GPIO_ALT5)` selects one.

| GPIO | Pin | Pull at reset | ALT0 | ALT1 | ALT2 | ALT3 | ALT4 | ALT5 |
|---|---|---|---|---|---|---|---|---|
| 0 | 27 | up | SDA0 | SA5 |  |  |  |  |
| 1 | 28 | up | SCL0 | SA4 |  |  |  |  |
| 2 | 3 | up | SDA1 | SA3 |  |  |  |  |
| 3 | 5 | up | SCL1 | SA2 |  |  |  |  |
| 4 | 7 | up | GPCLK0 | SA1 |  |  |  | ARM_TDI |
| 5 | 29 | up | GPCLK1 | SA0 |  |  |  | ARM_TDO |
| 6 | 31 | up | GPCLK2 | SOE_N |  |  |  | ARM_RTCK |
| 7 | 26 | up | SPI0_CE1_N | SWE_N |  |  |  |  |
| 8 | 24 | up | SPI0_CE0_N | SD0 |  |  |  |  |
| 9 | 21 | down | SPI0_MISO | SD1 |  |  |  |  |
| 10 | 19 | down | SPI0_MOSI | SD2 |  |  |  |  |
| 11 | 23 | down | SPI0_SCLK | SD3 |  |  |  |  |
| 12 | 32 | down | PWM0 | SD4 |  |  |  | ARM_TMS |
| 13 | 33 | down | PWM1 | SD5 |  |  |  | ARM_TCK |
| 14 | 8 | down | TXD0 | SD6 |  |  |  | TXD1 |
| 15 | 10 | down | RXD0 | SD7 |  |  |  | RXD1 |
| 16 | 36 | down |  | SD8 |  | CTS0 | SPI1_CE2_N | CTS1 |
| 17 | 11 | down |  | SD9 |  | RTS0 | SPI1_CE1_N | RTS1 |
| 18 | 12 | down | PCM_CLK | SD10 |  | BSCSL_SDA | SPI1_CE0_N | PWM0 |
| 19 | 35 | down | PCM_FS | SD11 |  | BSCSL_SCL | SPI1_MISO | PWM1 |
| 20 | 38 | down | PCM_DIN | SD12 |  | BSCSL_MISO | SPI1_MOSI | GPCLK0 |
| 21 | 40 | down | PCM_DOUT | SD13 |  | BSCSL_CE_N | SPI1_SCLK | GPCLK1 |
| 22 | 15 | down |  | SD14 |  | SD1_CLK | ARM_TRST |  |
| 23 | 16 | down |  | SD15 |  | SD1_CMD | ARM_RTCK |  |
| 24 | 18 | down |  | SD16 |  | SD1_DAT0 | ARM_TDO |  |
| 25 | 22 | down |  | SD17 |  | SD1_DAT1 | ARM_TCK |  |
| 26 | 37 | down |  |  |  | SD1_DAT2 | ARM_TDI |  |
| 27 | 13 | down |  |  |  | SD1_DAT3 | ARM_TMS |  |

The groups in the names: `SDA`/`SCL` are I2C, `SPI0` and `SPI1` are SPI,
`TXD`/`RXD`/`CTS`/`RTS` are the serial ports (0 is the PL011 UART, 1 the mini
UART), `PWM` is hardware PWM, `GPCLK` is a clock output, `PCM` is digital
audio (I2S), `SA`/`SD`/`SOE_N`/`SWE_N` are the secondary memory bus, `BSCSL`
is the I2C and SPI slave, `SD1` is the second SD card interface, and `ARM_`
is JTAG.

## Pins that are not on the header

| Name | GPIO | What it is |
|---|---|---|
| `GPIO_WL_ON` | 41 | Power of the Wi-Fi chip |
| `GPIO_WIFI_CLK` | 43 | 32 kHz clock of the Wi-Fi chip |
| `GPIO_BT_ON` | 45 | Power of the Bluetooth chip |
| `GPIO_HDMI_HPD` | 46 | HDMI cable detect, low when a cable is in |
| `GPIO_LED_ACT` | 47 | The green LED, on when the pin is low. `led_set()` is the easy way. |
