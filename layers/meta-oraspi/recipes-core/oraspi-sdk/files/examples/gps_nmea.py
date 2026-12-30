#!/usr/bin/env python3
"""Position, speed and time from a GPS receiver (NMEA 0183 on the serial port).

A receiver sends lines of text like "$GPGGA,123519,4807.038,N,...*47". This
file puts the lines together from the bytes as they come, checks each one
(start, length, checksum, numbers), and keeps the last known state. A line
that is damaged changes nothing. Receivers for GPS, GLONASS, Galileo and
BeiDou work: the kind of the line counts, not the system.

Wiring (set pins 8 and 10 to UART in "oraspi menu" first)
    VCC -> pin 1 (3.3 V)             GND -> pin 6
    TX of the receiver -> pin 10 (UART_1_RX)
    RX of the receiver -> pin 8 (UART_1_TX), only needed to send it commands

Run:  python3 gps_nmea.py
"""
import datetime

from oraspi import *

PORT = UART_1
BAUD = 9600         # the speed of most receivers after power-on
REPORT_S = 5

# The longest line of the standard, with "$" and the line end.
LINE_MAX = 82
KNOT_KMH = 1.852


def fields_of(line):
    """The fields of a line like b"$GPGGA,...*47". ValueError when it is damaged."""
    if not line.startswith(b"$") or line[-3:-2] != b"*":
        raise ValueError("not a sentence")
    body = line[1:-3]
    checksum = 0
    for byte in body:
        checksum ^= byte
    if checksum != int(line[-2:], 16):
        raise ValueError("wrong checksum")
    fields = body.decode("ascii").split(",")
    # Two letters for the system and three for the kind.
    if len(fields[0]) != 5:
        raise ValueError("no kind")
    return fields


def degrees(value, hemisphere):
    """"4807.038", "N" is 48 degrees and 7.038 minutes north: 48.1173."""
    dot = value.find(".")
    if dot < 0:
        dot = len(value)
    whole, minutes = int(value[:dot - 2]), float(value[dot - 2:])
    limit = 90 if hemisphere in ("N", "S") else 180
    if hemisphere not in ("N", "S", "E", "W") or not 0 <= minutes < 60 or whole + minutes / 60 > limit:
        raise ValueError("not a position")
    result = whole + minutes / 60
    return -result if hemisphere in ("S", "W") else result


def utc(date, time):
    """"230394", "123519.00" is 23 March 1994, 12:35:19 UTC."""
    year = int(date[4:6])
    # The standard has two digits for the year. Receivers are not older than 1980.
    year += 1900 if year >= 80 else 2000
    seconds = float(time[4:])
    return datetime.datetime(year, int(date[2:4]), int(date[0:2]), int(time[0:2]), int(time[2:4]), int(seconds),
                             int(seconds % 1 * 1000000), tzinfo=datetime.timezone.utc)


class GPS:
    """The state of the receiver. Give it the bytes from the port with feed()."""

    def __init__(self):
        self._line = bytearray()
        self._skip = False
        self.fix = False
        self.latitude = self.longitude = self.altitude = None
        self.satellites = 0
        self.hdop = self.speed_kmh = self.course = self.time = None
        # How many good lines and how many damaged ones came.
        self.sentences = 0
        self.rejected = 0

    def feed(self, data):
        """Take bytes as they come from the receiver, in pieces of any size."""
        self._line += data
        while True:
            end = self._line.find(b"\n")
            if end < 0:
                break
            line = bytes(self._line[:end]).strip()
            del self._line[:end + 1]
            if self._skip:
                self._skip = False
            elif line:
                self._sentence(line)
        if len(self._line) > LINE_MAX:
            # No line is this long: noise, or the wrong speed. Wait for the next line end.
            del self._line[:]
            if not self._skip:
                self._skip = True
                self.rejected += 1

    def _sentence(self, line):
        try:
            fields = fields_of(line)
            kind = fields[0][2:]
            # All of a line is checked before any of it is taken.
            changes = self._gga(fields) if kind == "GGA" else self._rmc(fields) if kind == "RMC" else {}
        except (ValueError, IndexError):
            self.rejected += 1
            return
        self.sentences += 1
        for name, value in changes.items():
            setattr(self, name, value)

    @staticmethod
    def _gga(f):
        """Fix data: position, altitude, and how good the fix is."""
        quality = int(f[6] or 0)
        changes = {"fix": quality > 0, "satellites": int(f[7] or 0)}
        if quality > 0:
            changes.update(latitude=degrees(f[2], f[3]), longitude=degrees(f[4], f[5]),
                           hdop=float(f[8]) if f[8] else None, altitude=float(f[9]) if f[9] else None)
        return changes

    @staticmethod
    def _rmc(f):
        """The recommended minimum: position, speed, course, date and time."""
        changes = {"fix": f[2] == "A"}
        if f[9] and f[1]:
            changes["time"] = utc(f[9], f[1])
        if f[2] == "A":
            changes.update(latitude=degrees(f[3], f[4]), longitude=degrees(f[5], f[6]),
                           speed_kmh=float(f[7]) * KNOT_KMH if f[7] else None,
                           course=float(f[8]) if f[8] else None)
        return changes


def main():
    try:
        port = UART(PORT, BAUD)
    except OSError as e:
        log_error('no serial port %s (%s). Set pins 8 and 10 to UART in "oraspi menu".', PORT, e)
        return 1
    gps = GPS()
    had_fix = None
    quiet = 0
    told_speed = False
    reported = 0
    log_info("listening on %s at %d baud", PORT, BAUD)
    while True:
        data = port.read(256, timeout=1.0)
        if not data:
            quiet += 1
            if quiet == 5:
                log_warn("nothing from the receiver for 5 s. Its TX goes to pin 10.")
            continue
        quiet = 0
        gps.feed(data)
        if gps.rejected > 20 and not gps.sentences and not told_speed:
            told_speed = True
            log_warn("only damaged data so far. Does the receiver send at %d baud?", BAUD)
        if gps.fix != had_fix:
            had_fix = gps.fix
            if gps.fix:
                log_info("fix, with %d satellites", gps.satellites)
            else:
                log_info("no fix yet: the receiver needs a free view of the sky")
        now = millis()
        if gps.fix and now - reported >= REPORT_S * 1000:
            reported = now
            log_info("%.6f %.6f  %s m  %s km/h  %s", gps.latitude, gps.longitude,
                     "-" if gps.altitude is None else "%.1f" % gps.altitude,
                     "-" if gps.speed_kmh is None else "%.1f" % gps.speed_kmh,
                     gps.time.strftime("%Y-%m-%d %H:%M:%S UTC") if gps.time else "")


if __name__ == "__main__":
    app_run(main)
