#!/usr/bin/env python3
"""The frame of a service that must not stop.

Three guards, each for another kind of failure:

- An error that nothing caught ends the program with a line in the log, and
  "dev service" starts it again 2 s later (app_run).
- A part that fails again and again is tried less and less often, so the log
  and the processor stay free for the parts that work (Backoff).
- A program that hangs is started again by nobody. For that the watchdog of
  the chip runs. It is fed only while every part of the program gives a
  sign of life in time (Health). When the feeding stops, the board restarts.

The work here is small: it watches the supply voltage and the temperature
of the board, and blinks the green LED. Put your own work in its place.

Install:  dev service add health python3 examples/service_watchdog.py
Watch:    dev service log health -f
"""
import time

from oraspi import *

# The board restarts after this time without a feed. WATCHDOG_MAX_S at most.
WATCHDOG_S = 10
HOT_CELSIUS = 75.0


class Every:
    """A task that is due every so many seconds, on a fixed grid: a late run does not move the next ones."""

    def __init__(self, seconds, now):
        self.seconds = seconds
        self.next = now

    def due(self, now):
        if now < self.next:
            return False
        while self.next <= now:
            self.next += self.seconds
        return True


class Backoff:
    """The wait before the next try: it doubles with every failure, up to a limit."""

    def __init__(self, first, most):
        self.first = first
        self.most = most
        self.wait = first

    def next(self):
        wait = self.wait
        self.wait = min(self.wait * 2, self.most)
        return wait

    def reset(self):
        self.wait = self.first


class Health:
    """Who gave a sign of life in time. parts: for each name, the longest time between two signs."""

    def __init__(self, parts, now):
        self.allowed = dict(parts)
        self.seen = {name: now for name in parts}

    def alive(self, name, now):
        self.seen[name]
        self.seen[name] = now

    def late(self, now):
        """The names of the parts that are late, in order."""
        return sorted(name for name, seen in self.seen.items() if now - seen > self.allowed[name])


def check_board(told):
    """Log a change of the power state or of the temperature. told: what was logged last."""
    power = board_throttled()
    celsius = board_temperature()
    now = (bool(power & BOARD_UNDERVOLTAGE), celsius >= HOT_CELSIUS)
    if now != told:
        if now[0]:
            log_warn("the supply voltage is too low: use a stronger supply or a shorter cable")
        if now[1]:
            log_warn("the chip is at %.1f C", celsius)
        if not any(now):
            log_info("power and temperature are good (%.1f C)", celsius)
    return now


def main():
    seconds = watchdog_start(WATCHDOG_S)
    log_info("started. The watchdog restarts the board after %d s without a sign of life.", seconds)
    now = time.monotonic()
    blink, board = Every(1, now), Every(10, now)
    # The board check may fail for a while (Backoff), but not for longer than two minutes.
    health = Health({"blink": 5, "board": 120}, now)
    retry = Backoff(10, 60)
    board_after = now
    told = None
    lit = False
    was_late = []
    try:
        while True:
            now = time.monotonic()
            if blink.due(now):
                lit = not lit
                led_set(lit)
                health.alive("blink", now)
            if board.due(now) and now >= board_after:
                try:
                    told = check_board(told)
                    health.alive("board", now)
                    retry.reset()
                except OSError as e:
                    wait = retry.next()
                    board_after = now + wait
                    log_warn("the board could not be asked (%s). Next try in %d s.", e, wait)
            late = health.late(now)
            if not late:
                watchdog_feed()
            elif late != was_late:
                log_error("no sign of life from: %s. The watchdog is not fed.", ", ".join(late))
            was_late = late
            delay_ms(200)
    finally:
        # The LED goes back to the kernel.
        led_set(None)


if __name__ == "__main__":
    app_run(main)
