#!/usr/bin/env python3
"""Chat with the language model on a running oraspi board, or log in to it.

    ./oraspi ai [BOARD]      chat in the terminal
    ./oraspi ai lan on|off   open or close the chat page to the local network
    ./oraspi ssh [BOARD]     log in to the board as root

BOARD is an address, for example 192.168.1.50. Without BOARD the script uses ORASPI_BOARD, then the address that worked last
time (kept in .oraspi-board), then it looks for the board on the local
network: hosts that answer on the SSH port like the board does are asked,
with your SSH key, whether they are an oraspi board.

The script logs in as root with your SSH key, opens a tunnel to the model
server on the board and closes it at the end. Extra ssh options can be set in
ORASPI_SSH_OPTS. Only the Python standard library is used.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import shlex
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request

try:
    import readline  # noqa: F401  line editing and history, where available
except ImportError:
    pass

SAVED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".oraspi-board")
SYSTEM = "You are a helpful assistant running on a small computer. Answer briefly."
MAX_TOKENS = 512
HELP = """  /new      start a new conversation
  /status   show the model, the server and the CPU temperature
  /help     show this list
  /exit     leave (also Ctrl+D)
  Ctrl+C    stop the answer that is being written"""

COLOR = sys.stdout.isatty() and os.environ.get("TERM", "dumb") != "dumb"


def paint(code, text):
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def dim(text):
    return paint("2", text)


def die(text):
    print(f"error: {text}", file=sys.stderr)
    sys.exit(1)


def ssh_base(board):
    opts = shlex.split(os.environ.get("ORASPI_SSH_OPTS", ""))
    return ["ssh", *opts, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
            "-o", "ServerAliveInterval=15", f"root@{board}"]


def ssh_banner(host):
    """The first line an SSH server sends, or "" when there is none."""
    try:
        with socket.create_connection((host, 22), timeout=0.5) as s:
            s.settimeout(1)
            return s.recv(64).decode("ascii", "replace")
    except OSError:
        return ""


def is_board(host):
    run = subprocess.run(ssh_base(host) + ["test -x /usr/sbin/oraspi-llm"],
                         stdin=subprocess.DEVNULL, capture_output=True)
    return run.returncode == 0


def find_board():
    """The saved address if it still answers, else a search of the local network."""
    try:
        saved = open(SAVED).read().strip()
    except OSError:
        saved = ""
    if saved and ssh_banner(saved):
        return saved

    # The address of this computer on its default route. Nothing is sent.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            me = s.getsockname()[0]
        except OSError:
            die("no network. Give the address: oraspi ai BOARD")
    net = me.rsplit(".", 1)[0]
    print(dim(f"  Looking for the board on {net}.0/24 ..."))
    hosts = [f"{net}.{i}" for i in range(1, 255) if f"{net}.{i}" != me]
    with ThreadPoolExecutor(64) as pool:
        banners = list(pool.map(ssh_banner, hosts))
    # The board runs the dropbear SSH server.
    for host in (h for h, b in zip(hosts, banners) if "dropbear" in b):
        if is_board(host):
            return host
    die("no board found on the local network. Give the address: oraspi ai BOARD")


# The board's certificate is its own and names HOSTNAME.local, not the tunnel's
# 127.0.0.1. The SSH tunnel already proves which board answers.
TLS = ssl.create_default_context()
TLS.check_hostname = False
TLS.verify_mode = ssl.CERT_NONE


def urlopen(req, timeout):
    return urllib.request.urlopen(req, timeout=timeout, context=TLS)


def board_status(board):
    """The lines of "oraspi-llm status" and the CPU temperature."""
    run = subprocess.run(
        ssh_base(board) + ["oraspi-llm status; cat /sys/class/thermal/thermal_zone0/temp"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if run.returncode != 0:
        die(run.stderr.strip() or f"cannot run oraspi-llm on {board}")
    *lines, temp = run.stdout.strip().splitlines()
    return lines, int(temp) // 1000


def show_status(board):
    lines, temp = board_status(board)
    print(f"  Board: {board}, CPU {temp} C")
    for line in lines:
        print(f"  {line}")
    return lines


def open_tunnel(board, https):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    remote = 443 if https else 8080
    tunnel = subprocess.Popen(
        ssh_base(board) + ["-N", "-o", "ExitOnForwardFailure=yes",
                           "-L", f"127.0.0.1:{port}:127.0.0.1:{remote}"],
        stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    url = f"{'https' if https else 'http'}://127.0.0.1:{port}"
    end = time.time() + 20
    while time.time() < end:
        if tunnel.poll() is not None:
            die(tunnel.stderr.read().strip() or "the SSH tunnel closed")
        try:
            with urlopen(url + "/health", 2):
                return tunnel, url
        except (urllib.error.URLError, OSError):
            time.sleep(0.3)
    tunnel.terminate()
    die("the model server does not answer. Check with: scripts/model.sh BOARD --status")


def context_size(url):
    try:
        with urlopen(url + "/props", 5) as r:
            return json.load(r)["default_generation_settings"]["n_ctx"]
    except (urllib.error.URLError, OSError, KeyError, ValueError):
        return 4096


def ask(url, messages):
    """Print the answer while it is written. Returns (text, timings)."""
    body = {"messages": messages, "stream": True, "max_tokens": MAX_TOKENS}
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    text = ""
    timings = {}
    try:
        with urlopen(req, 600) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                chunk = json.loads(line[6:])
                timings = chunk.get("timings") or timings
                for choice in chunk.get("choices", []):
                    piece = choice.get("delta", {}).get("content") or ""
                    if piece:
                        text += piece
                        sys.stdout.write(piece)
                        sys.stdout.flush()
    except KeyboardInterrupt:
        # Closing the connection stops the server's work on this answer.
        print(dim(" [stopped]"), end="")
    print()
    return text, timings


def remember(board):
    try:
        with open(SAVED, "w") as f:
            f.write(board + "\n")
    except OSError:
        pass


def main():
    usage = "usage: oraspi ai [BOARD] | oraspi ai lan on|off | oraspi ssh [BOARD]"
    mode, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    lan = None
    if mode == "ai" and args[:1] == ["lan"]:
        if args[1:] not in (["on"], ["off"]):
            die(usage)
        lan, args = args[1], []
    if mode not in ("ai", "ssh") or len(args) > 1 or (args and args[0].startswith("-")):
        die(usage)
    board = (args[0] if args else os.environ.get("ORASPI_BOARD")) or find_board()

    if mode == "ssh":
        if not ssh_banner(board):
            die(f"{board} does not answer on the SSH port")
        remember(board)
        opts = shlex.split(os.environ.get("ORASPI_SSH_OPTS", ""))
        os.execvp("ssh", ["ssh", *opts, f"root@{board}"])
    if lan:
        run = subprocess.run(ssh_base(board) + [f"oraspi-llm lan {lan}"], stdin=subprocess.DEVNULL)
        sys.exit(run.returncode)

    print(paint("1", "oraspi ai") + dim("  local language model on the board"))
    lines = show_status(board)
    remember(board)
    if not any(line.startswith("Server: ready") for line in lines):
        die("the model server is not ready. Send a model with scripts/model.sh, or wait for it to load.")
    tunnel, url = open_tunnel(board, any("https://" in line for line in lines))
    limit = context_size(url) * 2 // 3
    print(dim("  /help lists the commands. The first answer takes a few seconds longer."))

    history = []
    try:
        while True:
            try:
                text = input(paint("1;36", "\nyou> ")).strip()
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                continue
            if not text:
                continue
            if text in ("/exit", "/quit"):
                break
            if text == "/help":
                print(HELP)
                continue
            if text == "/new":
                history = []
                print(dim("  New conversation."))
                continue
            if text == "/status":
                show_status(board)
                continue
            if text.startswith("/"):
                print(dim("  Unknown command. /help lists the commands."))
                continue

            history.append({"role": "user", "content": text})
            sys.stdout.write(paint("1;32", "ai> "))
            sys.stdout.flush()
            start = time.time()
            try:
                answer, t = ask(url, [{"role": "system", "content": SYSTEM}] + history)
            except (urllib.error.URLError, OSError) as e:
                history.pop()
                print(f"error: {e}", file=sys.stderr)
                if tunnel.poll() is not None:
                    die("the connection to the board closed")
                continue
            history.append({"role": "assistant", "content": answer})
            if t:
                print(dim(f"  {t.get('predicted_n', 0)} tokens, "
                          f"{t.get('predicted_per_second', 0):.1f} tokens/s, "
                          f"{time.time() - start:.1f} s"))
            # Keep the conversation inside the model's context: drop the oldest turns.
            used = t.get("prompt_n", 0) + t.get("cache_n", 0) + t.get("predicted_n", 0)
            if used > limit and len(history) > 2:
                history = history[len(history) // 2 // 2 * 2:]
                print(dim("  The conversation got long: the oldest turns were dropped."))
    finally:
        tunnel.terminate()


if __name__ == "__main__":
    main()
