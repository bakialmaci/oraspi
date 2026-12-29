"""List the I2C devices on GPIO2 (SDA) and GPIO3 (SCL). Needs the i2c pins in the menu."""
import pizero as pz

with pz.I2C() as i2c:
    print([hex(addr) for addr in i2c.scan()])
