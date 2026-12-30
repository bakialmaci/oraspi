#!/usr/bin/env python3
"""Write the device settings from the project .env file.

Usage: oraspi-config.py <env-file> <destination-root> <root-home> <features-file>

Keys read from the env file (KEY=value, one per line, no quotes):
  ORASPI_WIFI_SSID            network name
  ORASPI_WIFI_PSK             passphrase, 8 to 63 characters
  ORASPI_WIFI_COUNTRY         optional, two letters, default NL
  ORASPI_SSH_AUTHORIZED_KEY   one public key line for root
  ORASPI_ROOT_PASSWORD        optional, password of root for SSH and the console
  ORASPI_SSH                  optional, "off" for an image without SSH
  ORASPI_PINS                 optional, functions of header pins, like "2=i2c 17=high"
  ORASPI_FEATURES             optional, the features that are on, like "bluetooth usb"

The pin functions and the features are listed in oraspi-features.conf.

The passphrase and the password are never printed. Only their hashes go into
the image.
"""
import hashlib
import os
import sys


def fail(msg):
    sys.stderr.write("oraspi-config: " + msg + "\n")
    sys.exit(1)


def load_env(path):
    values = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if not line or line.lstrip().startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value
    return values


def ssid_field(ssid):
    if all(32 <= ord(c) < 127 for c in ssid) and '"' not in ssid and "\\" not in ssid:
        return '"%s"' % ssid
    return ssid.encode("utf-8").hex()


def write(path, text, mode):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, mode)


# What the firmware does with a pin at power-on (config.txt, "gpio=").
PIN_STATES = {"up": "ip,pu", "down": "ip,pd", "low": "op,dl", "high": "op,dh"}
PIN_FUNCTIONS = ("i2c", "spi", "console", "uart", "w1", "gpio") + tuple(PIN_STATES)


def load_features(path):
    table = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            name, kind, text, cost, config, modules, packages = line.rstrip("\n").split("|")
            table[name] = {"kind": kind, "text": text, "config": [c for c in config.split(";") if c],
                           "modules": modules.split(), "packages": packages.split()}
    return table


def group(pins, numbers, function):
    """True when all the pins have the function, False when none has it."""
    have = [pins.get(n) == function for n in numbers]
    if any(have) and not all(have):
        fail("ORASPI_PINS: GPIO %s must all be %s, or none of them" % (", ".join(map(str, numbers)), function))
    return have[0]


def settings(env, table):
    """The names that are on and the lines they add to config.txt."""
    pins = {}
    for item in env.get("ORASPI_PINS", table["pins"]["text"]).split():
        pin, _, function = item.partition("=")
        if not pin.isdigit() or int(pin) > 27 or function not in PIN_FUNCTIONS:
            fail("ORASPI_PINS: \"%s\" is not a pin function. Run: oraspi menu" % item)
        pins[int(pin)] = function
    selectable = [n for n in table if table[n]["kind"] in ("on", "off")]
    if "ORASPI_FEATURES" in env:
        on = env["ORASPI_FEATURES"].split()
        for name in on:
            if name not in selectable:
                fail("ORASPI_FEATURES: \"%s\" is not a feature. Run: oraspi menu" % name)
    else:
        on = [n for n in selectable if table[n]["kind"] == "on"]
    if env.get("ORASPI_SSH", "on") not in ("on", "off"):
        fail("ORASPI_SSH must be on or off")
    if env.get("ORASPI_SSH", "on") == "on":
        on.append("ssh")

    config = []
    if group(pins, (2, 3), "i2c"):
        on.append("i2c")
    if group(pins, (9, 10, 11), "spi"):
        on.append("spi")
    cs0, cs1 = pins.get(8) == "spi", pins.get(7) == "spi"
    if (cs0 or cs1) and "spi" not in on:
        fail("ORASPI_PINS: GPIO 7 and 8 can be spi only with GPIO 9, 10 and 11")
    for name in ("console", "uart"):
        if group(pins, (14, 15), name):
            on.append(name)
    w1 = [pin for pin, function in pins.items() if function == "w1"]
    if len(w1) > 1:
        fail("ORASPI_PINS: only one pin can be w1")

    for name in on:
        if name in table:
            config += table[name]["config"]
    if "spi" in on and not (cs0 and cs1):
        # Chip select pins that are not used stay free.
        config.append("dtoverlay=spi0-1cs" + ("" if cs0 else ",cs0_pin=7") if cs0 or cs1 else "dtoverlay=spi0-0cs")
    if w1:
        on.append("w1")
        config.append("dtoverlay=w1-gpio,gpiopin=%d" % w1[0])
    for pin in sorted(pins):
        if pins[pin] in PIN_STATES:
            config.append("gpio=%d=%s" % (pin, PIN_STATES[pins[pin]]))
    return on, config


def write_settings(root, env, table):
    on, config = settings(env, table)
    modules = [m for name in on if name in table for m in table[name]["modules"]]
    packages = [p for name in on if name in table for p in table[name]["packages"]]
    write(os.path.join(root, "etc/oraspi-features.conf"),
          'FEATURES="%s"\nMODULES="%s"\nAPK_FEATURES="%s"\n' % (" ".join(on), " ".join(modules), " ".join(packages)),
          0o644)
    # The image recipe adds these lines to config.txt.
    write(os.path.join(root, "usr/share/oraspi/config.txt"), "".join(line + "\n" for line in config), 0o644)
    # The device manager loads no driver by itself: oraspi-dev loads the
    # modules of the features that are on, after SSH is up.
    every = sorted({m for name in table for m in table[name]["modules"]})
    write(os.path.join(root, "etc/modprobe.d/oraspi-features.conf"),
          "".join("blacklist %s\n" % m.replace("-", "_") for m in every) +
          "# One SPI transfer may be this long (the default is 4096 bytes).\noptions spidev bufsiz=65536\n", 0o644)


def main():
    if len(sys.argv) != 5:
        fail("usage: oraspi-config.py <env-file> <destination-root> <root-home> <features-file>")
    env_file, root, root_home = sys.argv[1], sys.argv[2], sys.argv[3]
    if not os.path.isfile(env_file):
        fail("env file not found: " + env_file)

    env = load_env(env_file)
    ssid = env.get("ORASPI_WIFI_SSID", "")
    psk = env.get("ORASPI_WIFI_PSK", "")
    country = env.get("ORASPI_WIFI_COUNTRY", "NL").upper()
    pubkey = env.get("ORASPI_SSH_AUTHORIZED_KEY", "").strip()
    password = env.get("ORASPI_ROOT_PASSWORD", "")

    if not 1 <= len(ssid.encode("utf-8")) <= 32:
        fail("ORASPI_WIFI_SSID is missing or longer than 32 bytes")
    if not 8 <= len(psk) <= 63:
        fail("ORASPI_WIFI_PSK is missing or not 8 to 63 characters")
    if len(country) != 2 or not (country.isascii() and country.isalpha()):
        fail("ORASPI_WIFI_COUNTRY must be two letters")
    if not pubkey.startswith(("ssh-ed25519 ", "ssh-rsa ", "ecdsa-sha2-")):
        fail("ORASPI_SSH_AUTHORIZED_KEY is missing or not a public key line")

    write_settings(root, env, load_features(sys.argv[4]))

    psk_hash = hashlib.pbkdf2_hmac(
        "sha1", psk.encode("utf-8"), ssid.encode("utf-8"), 4096, 32).hex()

    wpa = (
        "ctrl_interface=/var/run/wpa_supplicant\n"
        "update_config=0\n"
        "country=%s\n"
        "\n"
        "network={\n"
        "    ssid=%s\n"
        "    psk=%s\n"
        "    key_mgmt=WPA-PSK\n"
        "}\n" % (country, ssid_field(ssid), psk_hash)
    )
    write(os.path.join(root, "etc/wpa_supplicant/wpa_supplicant-wlan0.conf"), wpa, 0o600)

    home = os.path.join(root, root_home.lstrip("/"))
    ssh_dir = os.path.join(home, ".ssh")
    write(os.path.join(ssh_dir, "authorized_keys"), pubkey + "\n", 0o600)
    os.chmod(ssh_dir, 0o700)
    os.chmod(home, 0o700)

    # The image recipe moves the hash into /etc/passwd (oraspi_root_password).
    if password:
        if ":" in password or len(password) < 8:
            fail("ORASPI_ROOT_PASSWORD must be 8 characters or more, without ':'")
        import crypt
        pw_hash = crypt.crypt(password, crypt.mksalt(crypt.METHOD_SHA512))
        write(os.path.join(root, "etc/oraspi-root.hash"), pw_hash + "\n", 0o600)


if __name__ == "__main__":
    main()
