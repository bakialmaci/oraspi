#!/usr/bin/env python3
"""Readings of the board to an MQTT broker, over a network that comes and goes.

A small MQTT 3.1.1 client in this one file, with no package to install. It
does what a sensor in the field needs:

- A reading is sent at QoS 1: the broker confirms each one, and a reading
  that is not confirmed is sent again.
- Without a connection the readings wait in memory, up to a limit. Then the
  oldest ones go first. The program never grows.
- The connection is tried again with a wait that doubles, up to a minute.
- The broker tells the others when the board is gone ("last will"): the
  topic .../status holds "online" or "offline".

Topics:  oraspi/NAME/state   {"temperature_c": 41.2, "load": 0.05, ...}
         oraspi/NAME/status  online | offline

Settings come from the environment, so no password is in a file:
    MQTT_HOST       the broker, like 192.168.1.10. Needed.
    MQTT_PORT       1883, or 8883 with MQTT_TLS=1
    MQTT_TLS        1 for an encrypted connection (the certificate is checked)
    MQTT_USERNAME, MQTT_PASSWORD

Run:      MQTT_HOST=192.168.1.10 python3 telemetry_mqtt.py
Watch:    mosquitto_sub -h 192.168.1.10 -t 'oraspi/#' -v
Service:  dev service add telemetry "MQTT_HOST=192.168.1.10 python3 examples/telemetry_mqtt.py"
"""
import collections
import json
import os
import socket
import struct
import time

from oraspi import *

PERIOD_S = 10
KEEPALIVE_S = 60
# Readings that wait while there is no connection: 100 are a quarter of an hour.
QUEUE_MAX = 100
RETRY_MAX_S = 60

CONNECT, CONNACK, PUBLISH, PUBACK, PINGREQ, PINGRESP, DISCONNECT = 0x10, 0x20, 0x30, 0x40, 0xC0, 0xD0, 0xE0
REFUSED = {1: "it does not speak this version", 2: "it does not take this client name", 3: "it is not ready",
           4: "wrong user name or password", 5: "this client is not allowed"}


def encode_length(n):
    """The length of a packet, 7 bits in a byte, as the standard says."""
    if not 0 <= n <= 268435455:
        raise ValueError("a packet is 268435455 bytes at most")
    out = bytearray()
    while True:
        byte, n = n & 127, n >> 7
        out.append(byte | 128 if n else byte)
        if not n:
            return bytes(out)


def field(value):
    """A text or bytes value with its length in front."""
    if isinstance(value, str):
        value = value.encode()
    if len(value) > 65535:
        raise ValueError("a field is 65535 bytes at most")
    return struct.pack(">H", len(value)) + value


def packet(kind, body=b""):
    return bytes([kind]) + encode_length(len(body)) + body


def packet_connect(client_id, keepalive=KEEPALIVE_S, username=None, password=None, will=None):
    """will: (topic, message). The broker keeps it and sends it when the client goes without a goodbye."""
    flags = 0x02                    # a clean session: the broker keeps nothing from the last one
    payload = field(client_id)
    if will:
        flags |= 0x04 | 0x08 | 0x20   # a will, at QoS 1, kept for those who subscribe later
        payload += field(will[0]) + field(will[1])
    if username is not None:
        flags |= 0x80
        payload += field(username)
        if password is not None:
            flags |= 0x40
            payload += field(password)
    return packet(CONNECT, field("MQTT") + bytes([4, flags]) + struct.pack(">H", keepalive) + payload)


def packet_publish(topic, payload, qos=0, packet_id=0, retain=False):
    if not topic or any(sign in topic for sign in "#+\0"):
        raise ValueError("not a topic to publish to: %r" % topic)
    if isinstance(payload, str):
        payload = payload.encode()
    body = field(topic) + (struct.pack(">H", packet_id) if qos else b"") + payload
    return packet(PUBLISH | qos << 1 | bool(retain), body)


class MQTT:
    """A client that publishes. Every failure is an OSError, and the connection is closed after one."""

    def __init__(self, host, port, client_id, keepalive=KEEPALIVE_S, timeout=10, username=None, password=None,
                 will=None, tls=False):
        self.address = (host, port)
        self.timeout = timeout
        self.tls = tls
        self.keepalive = keepalive
        self._hello = packet_connect(client_id, keepalive, username, password, will)
        self._sock = None
        self._id = 0
        self._sent = 0.0

    @property
    def connected(self):
        return self._sock is not None

    def idle(self):
        """Seconds since the last packet was sent. The broker drops a client that is silent for 1.5 keepalives."""
        return time.monotonic() - self._sent

    def connect(self):
        self.close()
        sock = socket.create_connection(self.address, self.timeout)
        try:
            if self.tls:
                import ssl      # only loaded when it is used: it takes a while on this board
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.address[0])
            # A reading is small and must not wait for more data to fill a packet.
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self._sock = sock
            self._send(self._hello)
            answer = self._expect(CONNACK)
            if len(answer) != 2 or answer[1]:
                code = answer[1] if len(answer) == 2 else -1
                raise ConnectionRefusedError("the broker refuses: " + REFUSED.get(code, "code %d" % code))
        except BaseException:
            self.close()
            raise

    def publish(self, topic, payload, qos=0, retain=False):
        """qos 0: sent once. qos 1: this call returns when the broker has confirmed it."""
        if qos not in (0, 1):
            raise ValueError("qos is 0 or 1")
        if qos:
            self._id = self._id % 65535 + 1
        message = packet_publish(topic, payload, qos, self._id, retain)
        self._do(self._publish, message, qos)

    def _publish(self, message, qos):
        self._send(message)
        if qos and self._expect(PUBACK) != struct.pack(">H", self._id):
            raise ConnectionError("the broker confirmed another message")

    def ping(self):
        """Ask the broker for a sign of life. It also keeps the connection open."""
        self._do(lambda: (self._send(packet(PINGREQ)), self._expect(PINGRESP)))

    def disconnect(self):
        """Say goodbye: the broker does not send the will then."""
        try:
            if self._sock:
                self._send(packet(DISCONNECT))
        finally:
            self.close()

    def close(self):
        sock, self._sock = self._sock, None
        if sock:
            try:
                sock.close()
            except OSError:
                pass

    def _do(self, action, *args):
        if not self._sock:
            raise ConnectionError("not connected")
        try:
            return action(*args)
        except BaseException:
            # What was sent and what was not is unknown now: start again with a new connection.
            self.close()
            raise

    def _send(self, data):
        self._sock.sendall(data)
        self._sent = time.monotonic()

    def _read(self, n):
        data = bytearray()
        while len(data) < n:
            piece = self._sock.recv(n - len(data))
            if not piece:
                raise ConnectionError("the broker closed the connection")
            data += piece
        return bytes(data)

    def _expect(self, kind):
        """The body of the next packet, which must be of this kind."""
        got = self._read(1)[0]
        length = shift = 0
        while True:
            byte = self._read(1)[0]
            length |= (byte & 127) << shift
            shift += 7
            if not byte & 128:
                break
            if shift > 21:
                raise ConnectionError("the broker sent a packet without an end")
        # A client that only publishes gets small packets only.
        if got & 0xF0 != kind or length > 16:
            raise ConnectionError("the broker sent a packet of kind 0x%02x, not 0x%02x" % (got, kind))
        return self._read(length)


def reading():
    with open("/proc/uptime") as f:
        uptime = float(f.read().split()[0])
    with open("/proc/meminfo") as f:
        memory = dict(line.split(":") for line in f)
    return {
        "temperature_c": round(board_temperature(), 1),
        "load": round(os.getloadavg()[0], 2),
        "memory_free_mb": int(memory["MemAvailable"].split()[0]) // 1024,
        "uptime_s": int(uptime),
    }


def main():
    host = os.environ.get("MQTT_HOST")
    if not host:
        log_error("no broker. Start with its address: MQTT_HOST=192.168.1.10 python3 telemetry_mqtt.py")
        return 1
    tls = os.environ.get("MQTT_TLS", "0") == "1"
    port = int(os.environ.get("MQTT_PORT", 8883 if tls else 1883))
    username = os.environ.get("MQTT_USERNAME")
    if os.environ.get("MQTT_PASSWORD") and not tls:
        log_warn("the password goes over the network as plain text. MQTT_TLS=1 encrypts the connection.")
    name = os.uname().nodename
    state, status = "oraspi/%s/state" % name, "oraspi/%s/status" % name
    client = MQTT(host, port, name, KEEPALIVE_S, username=username, password=os.environ.get("MQTT_PASSWORD"),
                  will=(status, b"offline"), tls=tls)
    waiting = collections.deque()
    dropped = 0
    wait = 1
    now = time.monotonic()
    read_at = try_at = now
    try:
        while True:
            now = time.monotonic()
            if now >= read_at:
                read_at += PERIOD_S
                if len(waiting) == QUEUE_MAX:
                    waiting.popleft()
                    dropped += 1
                try:
                    waiting.append(json.dumps(reading()))
                except (OSError, ValueError) as e:
                    log_warn("no reading (%s)", e)
            if not client.connected and now >= try_at:
                try:
                    client.connect()
                    client.publish(status, b"online", qos=1, retain=True)
                    log_info("connected to %s:%d as %s", host, port, name)
                    wait = 1
                except OSError as e:
                    log_warn("no connection to the broker (%s). Next try in %d s.", e, wait)
                    try_at = now + wait
                    wait = min(wait * 2, RETRY_MAX_S)
            if client.connected:
                try:
                    while waiting:
                        # Taken out of the queue only when the broker has it.
                        client.publish(state, waiting[0], qos=1)
                        waiting.popleft()
                    if dropped:
                        log_warn("%d readings were dropped while there was no connection", dropped)
                        dropped = 0
                    if client.idle() > KEEPALIVE_S / 2:
                        client.ping()
                except OSError as e:
                    log_warn("the connection to the broker is lost (%s). %d readings wait.", e, len(waiting))
                    try_at = now + wait
            delay_ms(500)
    finally:
        # A goodbye when the program is stopped. After a crash the broker sends the will.
        try:
            if client.connected:
                client.publish(status, b"offline", qos=1, retain=True)
                client.disconnect()
        except OSError:
            pass


if __name__ == "__main__":
    app_run(main)
