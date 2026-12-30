#!/usr/bin/env python3
"""Click, double click and long press from one button.

The kernel watches the pin and removes the bounce of the contact. The
program sleeps until an edge comes or until the next event is due, so it
uses no processor time while nothing happens. A small state machine turns
the edges and the time into events.

Wiring
    One side of the button -> pin 13 (GPIO 27)
    The other side         -> pin 14 (GND)
    The pull-up of the chip holds the pin high while the button is open.

Run:  python3 button_events.py
      A click switches the green LED of the board. A double click logs the
      temperature. A long press gives the LED back to the kernel.
"""
import time

from oraspi import *

BUTTON = GPIO_27
DEBOUNCE_S = 0.005
LONG_S = 0.8
DOUBLE_S = 0.3


class Button:
    """Events from the edges of a button. Times are in seconds, from one clock."""

    def __init__(self, long_s=LONG_S, double_s=DOUBLE_S):
        self.long_s = long_s
        self.double_s = double_s
        self._down = None       # when it was pressed, while it is held
        self._long = False      # the long press of this hold was reported
        self._clicks = 0        # clicks that wait for a second one
        self._until = None      # when a single click is reported, if no second one comes

    def edge(self, pressed, at):
        """The button went down or up. Returns the events that this makes."""
        if pressed:
            if self._down is None:
                self._down = at
                self._long = False
            return []
        if self._down is None:
            return []
        self._down = None
        if self._long:
            return []
        self._clicks += 1
        if self._clicks == 2:
            self._clicks = 0
            self._until = None
            return ["double"]
        self._until = at + self.double_s
        return []

    def tick(self, now):
        """The events that time alone makes: call it after edge(), and when timeout() is over."""
        events = []
        if self._down is not None and not self._long and now - self._down >= self.long_s:
            self._long = True
            # A click before this hold stays a click.
            if self._clicks:
                events.append("click")
            self._clicks = 0
            self._until = None
            events.append("long")
        if self._down is None and self._until is not None and now >= self._until:
            self._clicks = 0
            self._until = None
            events.append("click")
        return events

    def timeout(self, now):
        """Seconds until tick() has something to say. None: nothing before the next edge."""
        if self._down is not None:
            if self._long:
                return None
            return max(0.0, self._down + self.long_s - now)
        if self._until is None:
            return None
        return max(0.0, self._until - now)


def main():
    pin = Pin(BUTTON, GPIO_IN, pull=PULL_UP)
    button = Button()
    lit = False
    log_info("waiting for the button on GPIO %d", BUTTON)
    try:
        while True:
            # Sleeps in the kernel until an edge comes, or the next event is due.
            edge = pin.wait(EDGE_BOTH, timeout=button.timeout(time.monotonic()), debounce=DEBOUNCE_S)
            events = []
            if edge:
                # The button pulls the pin to ground: pressed is the falling edge.
                # The time is that of the kernel, taken when the edge came.
                events += button.edge(edge[0] == EDGE_FALLING, edge[1] / 1e9)
            events += button.tick(time.monotonic())
            for event in events:
                log_info(event)
                if event == "click":
                    lit = not lit
                    led_set(lit)
                elif event == "double":
                    log_info("the chip is at %.1f C", board_temperature())
                elif event == "long":
                    led_set(None)
    finally:
        led_set(None)


if __name__ == "__main__":
    app_run(main)
