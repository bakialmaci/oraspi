#!/usr/bin/env python3
"""Write the device Wi-Fi and SSH files from the project .env file.

Usage: oraspi-config.py <env-file> <destination-root> <root-home>

Keys read from the env file (KEY=value, one per line, no quotes):
  ORASPI_WIFI_SSID            network name
  ORASPI_WIFI_PSK             passphrase, 8 to 63 characters
  ORASPI_WIFI_COUNTRY         optional, two letters, default NL
  ORASPI_SSH_AUTHORIZED_KEY   one public key line for root
  ORASPI_ROOT_PASSWORD        optional, password of root for SSH and the console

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


def main():
    if len(sys.argv) != 4:
        fail("usage: oraspi-config.py <env-file> <destination-root> <root-home>")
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
    if len(country) != 2 or not country.isalpha():
        fail("ORASPI_WIFI_COUNTRY must be two letters")
    if not pubkey.startswith(("ssh-ed25519 ", "ssh-rsa ", "ecdsa-sha2-")):
        fail("ORASPI_SSH_AUTHORIZED_KEY is missing or not a public key line")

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
