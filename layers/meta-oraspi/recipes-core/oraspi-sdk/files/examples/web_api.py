#!/usr/bin/env python3
"""A web page and a JSON API for the board.

    http://pizero.local:8080/               a page with the state, and a switch for each output
    GET  /api/state                         the state as JSON
    POST /api/outputs/NAME  {"value": 1}    set an output. Needs the token.

Out of the box the one output is the green LED of the board, so there is
nothing to wire. Add your own pins in outputs().

Made to stay up on a network that it does not trust:

- Only what outputs() names can be set, and only with the token. Without a
  token the API is read-only.
- A request is 1 KiB at most, has 5 s from the first byte to the answer, and
  8 clients are served at once. A client that is slow, or sends too much,
  cannot use up the memory or the threads of the board.
- The page loads nothing from other servers and shows values as text only.
- The connection is not encrypted. On a network with strangers, put it
  behind a tunnel or a proxy with TLS.

Run:      WEB_API_TOKEN=choose-a-long-one python3 web_api.py
Service:  dev service add web "WEB_API_TOKEN=choose-a-long-one python3 examples/web_api.py"
"""
import hmac
import json
import os
import socket
import socketserver
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from oraspi import *

PORT = 8080
BODY_MAX = 1024
TIMEOUT_S = 5
CLIENTS = 8
# What is read and dropped of a body that is too long, so the client still gets its answer.
DRAIN_MAX = 65536


class BoardLed:
    """The green LED of the board as an output."""

    def __init__(self):
        self.value = 0

    def write(self, value):
        led_set(bool(value))
        self.value = 1 if value else 0

    def read(self):
        return self.value


def outputs():
    """What the API may set, by name. An output has write(value) and read(), as a Pin has."""
    return {
        "led": BoardLed(),
        # "relay": Pin(GPIO_17, GPIO_OUT, value=0),
    }


def or_none(read):
    try:
        return read()
    except (OSError, ValueError):
        return None


def state(outputs):
    with open("/proc/uptime") as f:
        uptime = float(f.read().split()[0])
    with open("/proc/meminfo") as f:
        memory = dict(line.split(":") for line in f)
    power = or_none(board_throttled)
    return {
        "board": BOARD_NAME,
        "temperature_c": or_none(board_temperature),
        "undervoltage": None if power is None else bool(power & BOARD_UNDERVOLTAGE),
        "throttled": None if power is None else bool(power & BOARD_THROTTLED),
        "load": round(os.getloadavg()[0], 2),
        "memory_free_mb": int(memory["MemAvailable"].split()[0]) // 1024,
        "uptime_s": int(uptime),
        "outputs": {name: output.read() for name, output in outputs.items()},
    }


PAGE = b"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>oraspi</title>
<style>
body { font: 16px system-ui, sans-serif; background: #10141a; color: #e6e9ee; max-width: 30em; margin: 2em auto;
       padding: 0 1em; }
h1 { font-size: 1.2em; font-weight: 600; }
dl { display: grid; grid-template-columns: 1fr auto; gap: .5em 1em; background: #1a2029; border-radius: .6em;
     padding: 1em; }
dt { color: #9aa4b2; }
dd { margin: 0; font-variant-numeric: tabular-nums; }
button { font: inherit; color: inherit; background: #263040; border: 0; border-radius: .4em; padding: .3em 1em; }
button.on { background: #2f9e5b; }
input { font: inherit; color: inherit; background: #1a2029; border: 1px solid #333d4d; border-radius: .4em;
        padding: .4em; width: 100%; box-sizing: border-box; }
#note { color: #e0a040; min-height: 1.5em; }
</style>
<h1 id="board">oraspi</h1>
<dl id="state"></dl>
<dl id="outputs"></dl>
<input id="token" type="password" placeholder="Token, to set an output" autocomplete="off">
<p id="note"></p>
<script>
const $ = id => document.getElementById(id);
const rows = [["temperature_c", "Temperature", v => v.toFixed(1) + " C"], ["load", "Load", v => v.toFixed(2)],
    ["memory_free_mb", "Free memory", v => v + " MB"], ["uptime_s", "Up for", v => Math.floor(v / 60) + " min"],
    ["undervoltage", "Supply", v => v ? "too low" : "good"]];
function row(list, name, value) {
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = name;
    dd.append(value);
    list.append(dt, dd);
}
async function set(name, value) {
    const answer = await fetch("/api/outputs/" + encodeURIComponent(name), {method: "POST",
        headers: {"Authorization": "Bearer " + $("token").value}, body: JSON.stringify({value})});
    $("note").textContent = answer.ok ? "" : (await answer.json()).error;
    refresh();
}
async function refresh() {
    try {
        const state = await (await fetch("/api/state")).json();
        $("board").textContent = state.board;
        $("state").replaceChildren();
        for (const [key, name, text] of rows)
            if (state[key] !== null) row($("state"), name, text(state[key]));
        $("outputs").replaceChildren();
        for (const [name, value] of Object.entries(state.outputs)) {
            const button = document.createElement("button");
            button.textContent = value ? "on" : "off";
            button.className = value ? "on" : "";
            button.onclick = () => set(name, value ? 0 : 1);
            row($("outputs"), name, button);
        }
    } catch (e) {
        $("note").textContent = "No answer from the board.";
    }
}
refresh();
setInterval(refresh, 2000);
</script>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "oraspi"
    sys_version = ""

    def setup(self):
        # No single read waits longer than this, and the timer bounds the whole request:
        # a client that sends a byte now and then does not hold its place.
        self.timeout = self.server.timeout_s
        super().setup()
        self.deadline = threading.Timer(self.server.timeout_s, self.drop)
        self.deadline.daemon = True
        self.deadline.start()

    def drop(self):
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self):
        self.deadline.cancel()
        super().finish()

    def log_message(self, format, *args):
        log_debug("%s " + format, self.client_address[0], *args)

    def answer(self, status, body, kind="application/json"):
        if kind == "application/json":
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # The page may run its own script and ask this server, and nothing else.
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, text):
        self.answer(status, {"error": text})

    def do_GET(self):
        if self.path == "/":
            self.answer(200, PAGE, "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self.answer(200, state(self.server.outputs))
        elif self.path.startswith("/api/outputs/"):
            self.error(405, "an output is set with POST")
        else:
            self.error(404, "not found")

    def body(self):
        """The body of the request. None, with the answer sent, when it has no length or is too long."""
        self.close_connection = True
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = -1
        if length < 0:
            self.error(411, "the request needs a Content-Length")
            return None
        if length > BODY_MAX:
            # Read and dropped in pieces: a client gets no answer while it still sends.
            left = min(length, DRAIN_MAX)
            while left > 0:
                piece = self.rfile.read(min(left, 4096))
                if not piece:
                    break
                left -= len(piece)
            self.error(413, "a request is %d bytes at most" % BODY_MAX)
            return None
        return self.rfile.read(length)

    def do_POST(self):
        body = self.body()
        if body is None:
            return
        if self.path in ("/", "/api/state"):
            return self.error(405, "this is read with GET")
        prefix = "/api/outputs/"
        output = self.server.outputs.get(self.path[len(prefix):]) if self.path.startswith(prefix) else None
        if output is None:
            return self.error(404, "not found")
        token = self.server.token
        if not token:
            return self.error(403, "read-only: the server was started without a token")
        given = self.headers.get("Authorization", "")
        # Compared in a time that does not tell how much of the token was right.
        if not hmac.compare_digest(given.encode("utf-8", "replace"), ("Bearer " + token).encode()):
            return self.error(401, "wrong or missing token")
        try:
            value = json.loads(body)["value"]
        except (ValueError, TypeError, KeyError):
            return self.error(400, 'the body is JSON like {"value": 1}')
        if value not in (0, 1):
            return self.error(400, "the value is 0 or 1")
        name = self.path[len(prefix):]
        # One at a time: an output is not written by two requests at once.
        with self.server.lock:
            output.write(value)
        log_info("%s set %s to %d", self.client_address[0], name, value)
        self.answer(200, {name: int(value)})


class Server(ThreadingHTTPServer):
    """The server, with what a request may reach: the outputs by name, and the token that sets them."""

    daemon_threads = True
    request_queue_size = CLIENTS

    def __init__(self, address, outputs, token=None, timeout=TIMEOUT_S, clients=CLIENTS):
        self.outputs = outputs
        self.token = token or None
        self.timeout_s = timeout
        self.lock = threading.Lock()
        self._places = threading.BoundedSemaphore(clients)
        super().__init__(address, Handler)

    def server_bind(self):
        # Not that of HTTPServer: it asks the name service for the name of this
        # machine, and that can take long on a network without one.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def process_request(self, request, client_address):
        # Each client has a thread. Over the limit a client is closed at once.
        if not self._places.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._places.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._places.release()

    def handle_error(self, request, client_address):
        # A client that went away in the middle is no news.
        error = sys.exc_info()[1]
        if not isinstance(error, OSError):
            log_error("the request of %s failed: %s: %s", client_address[0], type(error).__name__, error)


def main():
    token = os.environ.get("WEB_API_TOKEN")
    if token and len(token) < 16:
        log_warn("the token is short: one of 16 signs or more is hard to guess")
    server = Server(("", PORT), outputs(), token)
    log_info("listening on port %d%s", PORT, "" if token else ", read-only: no WEB_API_TOKEN in the environment")
    try:
        server.serve_forever()
    finally:
        server.server_close()
        # The LED goes back to the kernel.
        or_none(lambda: led_set(None))


if __name__ == "__main__":
    app_run(main)
