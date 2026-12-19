#!/usr/bin/env python3
"""Chat with the assistant on a running oraspi board, or log in to it.

    ./oraspi ai [BOARD]      chat in the terminal
    ./oraspi ai lan on|off   open or close the chat page to the local network
    ./oraspi ai learn PATH   teach it a text file, or all text files of a folder
    ./oraspi ai docs         list the files it has learned
    ./oraspi ai unlearn NAME forget a file
    ./oraspi ssh [BOARD]     log in to the board as root
    ./oraspi key             show the public SSH key of this computer
    ./oraspi key add 'KEY'   let the computer with that key log in to the board
    ./oraspi key list        the keys that the board lets in
    ./oraspi key remove N    take key number N off the board
    ./oraspi key password    set the password with which a new computer adds itself

A computer that is new to the board needs nothing else: "./oraspi ssh" finds
the board, makes an SSH key when there is none, asks for the password of the
board and logs in.

BOARD is an address, for example 192.168.1.50. Without BOARD the script uses
ORASPI_BOARD, then the address that worked last time (kept in .oraspi-board),
then it looks for the board on the local network: first by its name
(oraspi.local, or NAME.local with ORASPI_NAME=NAME), then every address of
each network this computer is on. A host that answers on the SSH port like
the board does is the board when it serves the chat page or, asked with your
SSH key, says so.

The script logs in as root with your SSH key, opens a tunnel to the assistant
on the board and closes it at the end. Extra ssh options can be set in
ORASPI_SSH_OPTS. Only the Python standard library is used.
"""
from concurrent.futures import ThreadPoolExecutor
import getpass
import json
import hashlib
import hmac
import os
import re
import shlex
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    import readline  # noqa: F401  line editing and history, where available
except ImportError:
    pass

SAVED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".oraspi-board")
TEXT_FILES = (".md", ".markdown", ".txt", ".rst", ".org", ".csv", ".log")
MAX_FILE = 300000
MAX_PDF = 20000000

HELP = """  /new        start a new conversation
  /memory     show what the assistant knows about you
  /forget N   remove fact number N
  /docs       list the files it has learned (oraspi ai learn PATH)
  /status     show the model, the server and the CPU temperature
  /help       show this list
  /exit       leave (also Ctrl+D)
  Ctrl+C      stop the answer that is being written
  Write "remember that ..." to keep a note as you wrote it."""

# A board that is new to this computer is trusted the first time, without a
# question. A board whose key changed later is still refused.
TRUST = ["-o", "StrictHostKeyChecking=accept-new"]
PAIR_PORT = int(os.environ.get("ORASPI_PAIR_PORT", "8022"))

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
    return ["ssh", *opts, "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", *TRUST,
            "-o", "ServerAliveInterval=15", f"root@{board}"]


def ssh_banner(host):
    """The first line an SSH server sends, or "" when there is none."""
    try:
        with socket.create_connection((host, 22), timeout=0.5) as s:
            s.settimeout(1)
            return s.recv(64).decode("ascii", "replace")
    except OSError:
        return ""


def my_key():
    """The public SSH key of this computer, or "" when it has none."""
    for name in ("id_ed25519", "id_ecdsa", "id_rsa"):
        try:
            with open(os.path.join(os.path.expanduser("~"), ".ssh", name + ".pub")) as f:
                return " ".join(f.read().split())
        except OSError:
            pass
    return ""


def pair(board, key, word):
    """Hand this computer's public key to the board, with a proof that the
    owner knows the password of the board. The password itself is not sent.
    Returns "" when the board took the key, else what went wrong."""
    try:
        with socket.create_connection((board, PAIR_PORT), timeout=10) as s:
            lines = s.makefile("r")
            first = json.loads(lines.readline())
            if "error" in first:
                return first["error"]
            made = hashlib.pbkdf2_hmac("sha256", word.encode(), bytes.fromhex(first["salt"]), int(first["rounds"]))
            proof = hmac.new(made, (first["nonce"] + key).encode(), hashlib.sha256).hexdigest()
            s.sendall(json.dumps({"key": key, "proof": proof}).encode() + b"\n")
            return json.loads(lines.readline()).get("error", "")
    except (OSError, ValueError, KeyError, TypeError):
        return "the board does not answer on the pairing port"


def let_in(board):
    """Make sure that the board lets this computer in. A computer that is
    new to the board is set up here, with questions: an SSH key is made when
    there is none, and the board takes it for the password of the board."""
    def try_login():
        return subprocess.run(ssh_base(board) + ["true"], stdin=subprocess.DEVNULL, capture_output=True, text=True)

    run = try_login()
    if run.returncode == 0:
        return
    if "Permission denied" not in run.stderr:
        die(run.stderr.strip() or f"cannot log in to {board}")
    if not sys.stdin.isatty():
        die(f"the board at {board} does not know this computer yet. Run once by hand: oraspi ssh")
    print(f"  The board at {board} is found. It does not know this computer yet.")
    key = my_key()
    if not key:
        if input("  This computer has no SSH key. Make one now? [Y/n] ").strip().lower() not in ("", "y", "yes"):
            die("no SSH key, no login")
        path = os.path.join(os.path.expanduser("~"), ".ssh", "id_ed25519")
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        made = subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "oraspi", "-f", path])
        key = my_key()
        if made.returncode != 0 or not key:
            die("the key could not be made. Try: ssh-keygen -t ed25519")
        print("  Made " + path)
    for _ in range(3):
        word = getpass.getpass("  Password of the board (not shown): ")
        if not word:
            break
        error = pair(board, key, word)
        if not error:
            if try_login().returncode == 0:
                print("  This computer can log in from now on.")
                return
            die("the board took the key, but the login still fails. Is ORASPI_SSH_OPTS set to another key?")
        print("  " + error[0].upper() + error[1:] + ".")
        if error != "wrong password":
            break
    die("this computer is not let in. On a computer that can log in, set the password with\n"
        "  ./oraspi key password\nor add this computer there with\n"
        f"  ./oraspi key add '{key}'")


def is_board(host):
    """Does this host say that it is an oraspi board? First its chat page,
    which needs no login, then a look over SSH with your key."""
    try:
        with urllib.request.urlopen(f"https://{host}/", timeout=2, context=ssl._create_unverified_context()) as r:
            if b"oraspi" in r.read(4000):
                return True
    except (urllib.error.URLError, OSError, ValueError):
        pass
    run = subprocess.run(ssh_base(host) + ["test -x /usr/sbin/oraspi-llm"],
                         stdin=subprocess.DEVNULL, capture_output=True)
    return run.returncode == 0


def by_name(name):
    """Ask the local network who has the name NAME.local (mDNS). Returns
    the address that answers, or "". The board answers when its chat page
    is open to the network."""
    asked = b"".join(bytes([len(part)]) + part.encode() for part in (name + ".local").split(".")) + b"\0"
    # One question for an A record, with the answer sent straight back.
    packet = struct.pack(">HHHHHH", 0, 0, 1, 0, 0, 0) + asked + struct.pack(">HH", 1, 0x8001)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(1.2)
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
            for _ in range(2):
                s.sendto(packet, ("224.0.0.251", 5353))
                try:
                    data, sender = s.recvfrom(1500)
                except socket.timeout:
                    continue
                if struct.unpack(">H", data[6:8])[0]:
                    return sender[0]
    except OSError:
        pass
    return ""


def my_networks():
    """The local networks of this computer as "A.B.C", the one of the
    default route first. A computer can have several: cable, Wi-Fi, VPN."""
    found = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            # Nothing is sent: this only asks which address would be used.
            s.connect(("192.0.2.1", 9))
            found.append(s.getsockname()[0])
        except OSError:
            pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    for command in (["ip", "-4", "-o", "addr"], ["ifconfig"], ["ipconfig"]):
        try:
            out = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        found += re.findall(r"(?<![\d.])(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?![\d.])", out)
    nets, mine = [], set()
    for address in found:
        a, b, c, d = (int(n) for n in address.split("."))
        private = a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)
        if private and d not in (0, 255) and max(a, b, c, d) <= 255:
            mine.add(address)
            net = f"{a}.{b}.{c}"
            if net not in nets:
                nets.append(net)
    return nets[:6], mine


def find_board():
    """The saved address if it still answers, else a search of the local
    network: by the name of the board, then every address of each network
    this computer is on."""
    try:
        saved = open(SAVED).read().strip()
    except OSError:
        saved = ""
    if saved and ssh_banner(saved):
        return saved

    name = os.environ.get("ORASPI_NAME", "oraspi")
    named = by_name(name)
    if named and "dropbear" in ssh_banner(named):
        return named

    nets, mine = my_networks()
    if not nets:
        die("no local network found. Give the address: oraspi ai BOARD")
    print(dim("  Looking for the board on " + ", ".join(n + ".0/24" for n in nets) + " ..."), file=sys.stderr)
    hosts = [f"{net}.{i}" for net in nets for i in range(1, 255) if f"{net}.{i}" not in mine]
    with ThreadPoolExecutor(128) as pool:
        banners = list(pool.map(ssh_banner, hosts))
    # The board runs the dropbear SSH server.
    like = [h for h, b in zip(hosts, banners) if "dropbear" in b]
    for host in like:
        if is_board(host):
            return host
    if len(like) == 1:
        # It did not let this computer in, but nothing else looks like it.
        print(dim(f"  {like[0]} looks like the board, but it did not accept your SSH key."), file=sys.stderr)
        return like[0]
    if like:
        die("several devices look like the board: " + ", ".join(like) + ". Give the address: oraspi ai BOARD")
    die("no board found on " + ", ".join(n + ".0/24" for n in nets) + ". Is it switched on, and on the same "
        "network as this computer (not a guest Wi-Fi)? Or give the address: oraspi ai BOARD")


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


def open_tunnel(board):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    tunnel = subprocess.Popen(
        ssh_base(board) + ["-N", "-o", "ExitOnForwardFailure=yes",
                           "-L", f"127.0.0.1:{port}:127.0.0.1:8081"],
        stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    url = f"http://127.0.0.1:{port}"
    end = time.time() + 20
    while time.time() < end:
        if tunnel.poll() is not None:
            die(tunnel.stderr.read().strip() or "the SSH tunnel closed")
        try:
            with urllib.request.urlopen(url + "/health", timeout=2):
                return tunnel, url
        except (urllib.error.URLError, OSError):
            time.sleep(0.3)
    tunnel.terminate()
    die("the model server does not answer. Check with: scripts/model.sh BOARD --status")


def context_size(url):
    try:
        with urllib.request.urlopen(url + "/props", timeout=5) as r:
            return json.load(r)["default_generation_settings"]["n_ctx"]
    except (urllib.error.URLError, OSError, KeyError, ValueError):
        return 4096


def call(url, path, body=None):
    """One small request to the assistant. Returns the decoded answer."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url + path, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def show_memory(url):
    got = call(url, "/memory")
    if not got["facts"]:
        print(dim("  Nothing yet. Tell me about yourself."))
    for group in got["groups"]:
        mine = [f for f in got["facts"] if f["group"] == group]
        if mine:
            print(dim("  " + group))
        for fact in mine:
            print(f"    {fact['id']}. {fact['text']}")


def show_docs(url):
    listing = call(url, "/docs")["docs"]
    if not listing:
        print(dim("  No files yet. Teach one with: oraspi ai learn PATH"))
    for doc in listing:
        print(f"  {doc['name']}  ({doc['pieces']} pieces)")


def learn(url, paths):
    """Send text files and PDFs to the board. A folder is kept in step:
    changed files are sent again, and files that are gone from it are
    forgotten."""
    known = {d["name"]: d["sha"] for d in call(url, "/docs")["docs"]}
    sent = same = skipped = 0
    for path in paths:
        path = os.path.abspath(path)
        if not os.path.exists(path):
            die(f"{path} does not exist")
        base = os.path.dirname(path)
        files = [path]
        if os.path.isdir(path):
            files = sorted(os.path.join(d, f) for d, dirs, names in os.walk(path) for f in names
                           if not f.startswith(".") and "/." not in d[len(base):])
        names = []
        for file in files:
            name = os.path.relpath(file, base).replace(os.sep, "/")
            pdf = file.lower().endswith(".pdf")
            try:
                if not file.lower().endswith(TEXT_FILES + (".pdf",)) \
                        or os.path.getsize(file) > (MAX_PDF if pdf else MAX_FILE):
                    raise ValueError
                with open(file, "rb") as f:
                    data = f.read()
                text = "" if pdf else data.decode("utf-8")
            except (OSError, ValueError):
                skipped += 1
                print(dim(f"  skipped {name} (not a text file or a PDF, or too big)"))
                continue
            names.append(name)
            if known.get(name) == hashlib.sha256(data).hexdigest():
                same += 1
                continue
            if pdf:
                # The board reads the PDF and keeps its text.
                req = urllib.request.Request(url + "/upload", data, {"X-Name": urllib.parse.quote(name)})
                try:
                    with urllib.request.urlopen(req, timeout=600) as r:
                        got = json.load(r)["pieces"]
                except urllib.error.HTTPError as e:
                    print(dim(f"  skipped {name} ({json.load(e).get('error', e.code)})"))
                    continue
            else:
                got = call(url, "/docs", {"name": name, "text": text})["pieces"]
            if got:
                sent += 1
                print(f"  learned {name} ({got} pieces)")
            else:
                print(dim(f"  skipped {name} (empty, or the index is full)"))
        if os.path.isdir(path):
            under = os.path.basename(path) + "/"
            for name in call(url, "/docs", {"keep": names, "under": under})["forgotten"]:
                print(f"  forgot {name} (no longer in the folder)")
    print(dim(f"  {sent} learned, {same} unchanged, {skipped} skipped."))


def ask(url, messages):
    """Print the answer while it is written. Returns (text, timings)."""
    req = urllib.request.Request(url + "/chat", json.dumps({"messages": messages}).encode(),
                                 {"Content-Type": "application/json"})
    text = ""
    timings = {}
    sources = []
    memorized = []
    # Until the first words come: a mark that turns.
    done = threading.Event()

    def turn():
        n = 0
        while not done.wait(0.12):
            sys.stdout.write("|/-\\"[n % 4] + "\b")
            sys.stdout.flush()
            n += 1
        sys.stdout.write(" \b")
        sys.stdout.flush()

    mark = threading.Thread(target=turn, daemon=True)
    if COLOR:
        mark.start()

    def waited():
        if mark.is_alive():
            done.set()
            mark.join()

    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                chunk = json.loads(line[6:])
                timings = chunk.get("timings") or timings
                sources = chunk.get("sources") or sources
                memorized += chunk.get("memorized") or []
                for choice in chunk.get("choices", []):
                    piece = choice.get("delta", {}).get("content") or ""
                    if piece:
                        waited()
                        text += piece
                        sys.stdout.write(piece)
                        sys.stdout.flush()
    except KeyboardInterrupt:
        # Closing the connection stops the server's work on this answer.
        waited()
        print(dim(" [stopped]"), end="")
    finally:
        waited()
    print()
    for fact in memorized:
        print(dim("  memorized: " + fact))
    if sources:
        print(dim("  from: " + ", ".join(sources)))
    return text, timings


def remember(board):
    try:
        with open(SAVED, "w") as f:
            f.write(board + "\n")
    except OSError:
        pass


def main():
    usage = ("usage: oraspi ai [BOARD] | oraspi ai learn PATH... | oraspi ai docs | oraspi ai unlearn NAME\n"
             "       oraspi ai lan on|off | oraspi ssh [BOARD] | oraspi find\n"
             "       oraspi key | oraspi key add 'PUBLIC KEY' | oraspi key list | oraspi key remove N\n"
             "       oraspi key password")
    mode, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    lan = files = None
    if mode == "ai" and args[:1] == ["lan"]:
        if args[1:] not in (["on"], ["off"]):
            die(usage)
        lan, args = "lan " + args[1], []
    elif mode == "ai" and args[:1] in (["learn"], ["unlearn"], ["docs"]):
        if (args[0] == "docs") != (len(args) == 1) or (args[0] == "unlearn" and len(args) != 2):
            die(usage)
        files, args = args, []
    if mode == "key":
        # Let one more computer log in, or show the key of this one.
        if not args:
            key = my_key()
            if not key:
                die("this computer has no SSH key. Make one with: ssh-keygen -t ed25519")
            print("This computer's public key. On a computer that can log in to the board, run:\n")
            print(f"  ./oraspi key add '{key}'")
            return
        if args[0] not in ("add", "list", "remove", "password") or \
                (args[0] in ("add", "remove")) != (len(args) == 2) or (args[0] == "remove" and not args[1].isdigit()):
            die(usage)
        board = os.environ.get("ORASPI_BOARD") or find_board()
        let_in(board)
        sent = ""
        if args[0] == "add":
            sent = args[1] + "\n"
        elif args[0] == "password":
            # Asked for here, so it is in no command line and no history.
            sent = getpass.getpass("  New password of the board, 8 characters or more (not shown): ")
            if sent != getpass.getpass("  Once more: "):
                die("the two are not the same")
            sent += "\n"
        run = subprocess.run(ssh_base(board) + ["oraspi-llm key " + " ".join(args[:1] + args[1:] * (args[0] == "remove"))],
                             input=sent, text=True)
        sys.exit(run.returncode)
    if mode not in ("ai", "ssh", "find") or len(args) > 1 or (args and args[0].startswith("-")):
        die(usage)
    board = (args[0] if args else os.environ.get("ORASPI_BOARD")) or find_board()

    if mode == "find":
        # For other scripts: the address alone, on standard output.
        remember(board)
        print(board)
        return

    if mode == "ssh":
        if not ssh_banner(board):
            die(f"{board} does not answer on the SSH port")
        remember(board)
        let_in(board)
        opts = shlex.split(os.environ.get("ORASPI_SSH_OPTS", ""))
        os.execvp("ssh", ["ssh", *opts, *TRUST, f"root@{board}"])
    let_in(board)
    if lan:
        run = subprocess.run(ssh_base(board) + [f"oraspi-llm {lan}"], stdin=subprocess.DEVNULL)
        sys.exit(run.returncode)

    if files:
        tunnel, url = open_tunnel(board)
        try:
            if files[0] == "learn":
                learn(url, files[1:])
            elif files[0] == "docs":
                show_docs(url)
            elif call(url, "/docs", {"forget": files[1]})["forgotten"]:
                print(f"  forgot {files[1]}")
            else:
                die(f"no file with the name {files[1]}. See: oraspi ai docs")
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            die(f"the assistant did not answer: {e}")
        finally:
            tunnel.terminate()
        remember(board)
        return

    print(paint("1", "oraspi ai") + dim("  personal assistant on the board"))
    lines = show_status(board)
    remember(board)
    if not any(line.startswith("Server: ready") for line in lines):
        die("the model server is not ready. Send a model with scripts/model.sh, or wait for it to load.")
    tunnel, url = open_tunnel(board)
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
            if text == "/docs":
                try:
                    show_docs(url)
                except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
                    print(f"error: {e}", file=sys.stderr)
                continue
            if text == "/memory" or text.startswith("/forget"):
                number = text[7:].strip()
                try:
                    if text == "/memory":
                        show_memory(url)
                    elif not number.isdigit():
                        print(dim("  Give the number of the fact: /forget 3"))
                    elif call(url, "/memory", {"forget": int(number)})["forgotten"]:
                        print(dim("  Forgotten."))
                    else:
                        print(dim("  There is no fact with that number."))
                except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
                    print(f"error: {e}", file=sys.stderr)
                continue
            if text.startswith("/"):
                print(dim("  Unknown command. /help lists the commands."))
                continue

            history.append({"role": "user", "content": text,
                            "time": time.strftime("%a %d %b %Y, %H:%M")})
            sys.stdout.write(paint("1;32", "ai> "))
            sys.stdout.flush()
            start = time.time()
            try:
                answer, t = ask(url, history)
            except (urllib.error.URLError, OSError) as e:
                history.pop()
                print(f"error: {e}", file=sys.stderr)
                if tunnel.poll() is not None:
                    die("the connection to the board closed")
                continue
            history.append({"role": "assistant", "content": answer})
            if not t:
                print(dim(f"  {time.time() - start:.1f} s"))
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
