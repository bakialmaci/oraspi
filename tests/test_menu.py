"""Tests of the "oraspi" command on a PC: the settings menu is driven through
a terminal of its own, with the keys a person would press. They run in a copy
of the script in a new folder, so the real .env is never read.

    python3 tests/test_menu.py
"""
import fcntl
import os
import pty
import re
import select
import shutil
import struct
import subprocess
import tempfile
import termios
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEATURES = "layers/meta-oraspi/recipes-connectivity/oraspi-config/files/oraspi-features.conf"

UP, DOWN, RIGHT, LEFT, ENTER, ESC = b"\x1b[A", b"\x1b[B", b"\x1b[C", b"\x1b[D", b"\r", b"\x1b"

ENV = """OTHER_LINE=keep
ORASPI_WIFI_SSID=TestNet
ORASPI_WIFI_PSK=not-a-real-one
ORASPI_WIFI_COUNTRY=NL
ORASPI_SSH_AUTHORIZED_KEY=ssh-ed25519 AAAAC3NzaC1lZDI1NTE5 tester@laptop
"""

SHELLS = [s for s in (("dash",), ("bash",), ("busybox", "ash")) if shutil.which(s[0])]


def sandbox(env_text=ENV):
    box = tempfile.mkdtemp(prefix="oraspi-test-")
    shutil.copy(os.path.join(ROOT, "oraspi"), box)
    os.makedirs(os.path.join(box, os.path.dirname(FEATURES)))
    shutil.copy(os.path.join(ROOT, FEATURES), os.path.join(box, FEATURES))
    with open(os.path.join(box, ".env"), "w") as f:
        f.write(env_text)
    return box


def menu(keys, env_text=ENV, shell=("sh",), size=(24, 80), before=None, **more):
    """Run the menu and press the keys. Returns what it wrote, the .env after it, its mode and its exit status.

    A key that is a pair of numbers is a new size of the window. before(box)
    runs before the menu starts. menu.files holds the names in the folder
    after the menu ended.
    """
    box = sandbox(env_text)
    if before:
        before(box)
    env = dict(os.environ, TERM="xterm-256color", LANG="C.UTF-8", HOME=box, **more)
    for name in ("NO_COLOR", "ORASPI_ASCII", "LC_ALL", "LC_CTYPE"):
        if name not in more:
            env.pop(name, None)
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(box)
        os.execvpe(shell[0], list(shell) + ["./oraspi", "menu"], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", size[0], size[1], 0, 0))
    out = b""

    def read(first=1.5, quiet=0.12):
        """Wait for the next screen: what comes until it stops. True when the program ended."""
        nonlocal out
        wait = first
        while select.select([fd], [], [], wait)[0]:
            try:
                data = os.read(fd, 65536)
            except OSError:
                return True
            if not data:
                return True
            out += data
            wait = quiet
        return False

    try:
        ended = read(5.0)
        for key in keys:
            if ended:
                break
            if isinstance(key, tuple):
                fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", key[0], key[1], 0, 0))
            else:
                os.write(fd, key)
            ended = read(0.6 if isinstance(key, tuple) else 1.5)
        if not ended:
            ended = read(quiet=3.0)
        if not ended:
            os.kill(pid, 9)
        status = os.waitpid(pid, 0)[1]
        with open(os.path.join(box, ".env")) as f:
            saved = f.read()
        mode = os.stat(os.path.join(box, ".env")).st_mode & 0o777
        menu.files = sorted(os.listdir(box))
    finally:
        os.close(fd)
        os.chmod(box, 0o700)
        shutil.rmtree(box)
    if not ended:
        raise AssertionError("the menu did not end. It wrote: %r" % out[-400:])
    return out.decode(), saved, mode, status


def text(out):
    """What was written, without the terminal codes."""
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", out).replace("\r", "")


def setting(saved, key):
    return re.search("^%s=(.*)$" % key, saved, re.M).group(1)


class Menu(unittest.TestCase):
    def test_a_feature_is_saved_and_the_rest_of_the_file_is_kept(self):
        out, saved, mode, _ = menu([DOWN] * 8 + [b" ", b"s"])
        self.assertEqual(setting(saved, "ORASPI_FEATURES"), "bluetooth")
        self.assertEqual(setting(saved, "ORASPI_WIFI_SSID"), "TestNet")
        self.assertIn("OTHER_LINE=keep\n", saved)
        self.assertEqual(mode, 0o600)
        self.assertIn("Saved the settings in .env.", text(out))

    def test_every_shell_gives_the_same_file(self):
        results = {" ".join(shell): menu([DOWN] * 8 + [b" ", DOWN, UP, b" ", b"s"], shell=shell)[1]
                   for shell in SHELLS}
        self.assertTrue(results)
        for name, saved in results.items():
            self.assertEqual(setting(saved, "ORASPI_FEATURES"), "", name)
        self.assertEqual(len(set(results.values())), 1)

    def test_the_pins_of_a_bus_change_together(self):
        # GPIO2 from I2C to free: GPIO3 follows.
        _, saved, _, _ = menu([DOWN] * 6 + [ENTER, b" ", b"b", b"s"])
        self.assertEqual(setting(saved, "ORASPI_PINS"), "7=spi 8=spi 9=spi 10=spi 11=spi 14=console 15=console")
        # And back: GPIO3 to I2C takes GPIO2 with it.
        _, saved, _, _ = menu([DOWN] * 6 + [ENTER, b" ", RIGHT] + [b" "] * 5 + [b"b", b"s"])
        self.assertTrue(setting(saved, "ORASPI_PINS").startswith("2=i2c 3=i2c 7=spi"))

    def test_p_opens_the_pins_from_any_row_and_s_saves_there(self):
        out, saved, _, _ = menu([DOWN, DOWN, b"p", b" ", b"s"])
        self.assertIn("Can be", text(out))
        self.assertEqual(setting(saved, "ORASPI_PINS"), "7=spi 8=spi 9=spi 10=spi 11=spi 14=console 15=console")
        self.assertIn("Saved the settings in .env.", text(out))

    def test_up_from_the_first_row_goes_to_the_board_and_down_comes_back(self):
        # Only when the board is on the screen with the settings.
        out, saved, _, _ = menu([UP, b" ", DOWN, DOWN, DOWN, DOWN, b" ", b"s"], size=(40, 100))
        self.assertIn("Can be", text(out))
        self.assertEqual(setting(saved, "ORASPI_PINS"), "7=spi 8=spi 9=spi 10=spi 11=spi 14=console 15=console")
        # The first down left the board. The others moved in the settings, to SSH: the space turned it off.
        self.assertEqual(setting(saved, "ORASPI_SSH"), "off")
        out, saved, _, _ = menu([UP, b"q"])
        self.assertNotIn("Can be", text(out))
        self.assertEqual(saved, ENV)

    def test_the_keys_are_on_the_screen(self):
        out, _, _, _ = menu([b"p", b"b", b"q"])
        self.assertIn("p pins", text(out))
        self.assertIn("space change", text(out))
        self.assertIn("b back", text(out))

    def test_there_is_one_1_wire_pin(self):
        # GPIO4, then GPIO17: five steps from free to 1-Wire.
        keys = [DOWN] * 6 + [ENTER, RIGHT, RIGHT] + [b" "] * 5 + [RIGHT, RIGHT] + [b" "] * 5 + [ESC, b"s"]
        _, saved, _, _ = menu(keys)
        pins = setting(saved, "ORASPI_PINS").split()
        self.assertIn("17=w1", pins)
        self.assertNotIn("4=w1", pins)

    def test_keys_that_come_together_all_count(self):
        _, saved, _, _ = menu([DOWN * 8 + b" s"])
        self.assertEqual(setting(saved, "ORASPI_FEATURES"), "bluetooth")

    def test_leaving_without_a_save_asks_once(self):
        out, saved, _, _ = menu([DOWN] * 8 + [b" ", b"q", b"q"])
        self.assertEqual(saved, ENV)
        self.assertIn("not saved", text(out))
        self.assertIn("q again leaves", text(out))
        self.assertIn("Nothing was saved.", text(out))

    def test_leaving_with_no_change_does_not_ask(self):
        out, saved, _, _ = menu([b"q"])
        self.assertEqual(saved, ENV)
        self.assertNotIn("q again leaves", text(out))

    def test_a_wrong_setting_is_not_saved(self):
        env = ENV.replace("not-a-real-one", "short")
        out, saved, _, _ = menu([b"s", b"q", b"q"], env_text=env)
        self.assertEqual(saved, env)
        self.assertIn("needs 8 to 63 characters", text(out))

    def test_typed_text(self):
        out, saved, _, _ = menu([ENTER, b"New Net 2\r", DOWN, DOWN, ENTER, b"de\r", b"s"])
        self.assertEqual(setting(saved, "ORASPI_WIFI_SSID"), "New Net 2")
        self.assertEqual(setting(saved, "ORASPI_WIFI_COUNTRY"), "DE")

    def test_a_secret_is_never_on_the_screen(self):
        out, saved, _, _ = menu([DOWN, ENTER, b"another-fake-1\r", DOWN * 4, ENTER, b"fake-root-pw\r", b"s"])
        self.assertEqual(setting(saved, "ORASPI_WIFI_PSK"), "another-fake-1")
        self.assertEqual(setting(saved, "ORASPI_ROOT_PASSWORD"), "fake-root-pw")
        for secret in ("not-a-real-one", "another-fake-1", "fake-root-pw", "AAAAC3NzaC1lZDI1NTE5"):
            self.assertNotIn(secret, out)

    def test_the_board_is_72_wide_with_plain_characters(self):
        out, _, _, _ = menu([DOWN] * 6 + [ENTER, b"b", b"q"], ORASPI_ASCII="1", NO_COLOR="1")
        self.assertNotIn("\x1b[38;5", out)
        lines = [line for line in text(out).split("\n") if line.startswith(("  |", "  +"))]
        self.assertGreaterEqual(len(lines), 11)
        for line in lines:
            self.assertEqual(len(line), 74, line)
        self.assertIn("BCM2835", text(out))
        self.assertIn("Pin 3   GPIO2   I2C SDA", text(out))

    def test_a_tall_window_shows_the_board_with_the_settings(self):
        out, _, _, _ = menu([b"q"], size=(40, 100))
        self.assertIn("BCM2835", text(out))
        out, _, _, _ = menu([b"q"], size=(24, 80))
        self.assertNotIn("BCM2835", text(out))

    def test_a_small_window_says_so(self):
        # Keys do nothing while no setting is on the screen.
        out, saved, _, _ = menu([ENTER, b"p", b"s", b"q"], size=(10, 40))
        self.assertIn("The window is too small.", text(out))
        self.assertNotIn("not found", text(out))
        self.assertEqual(saved, ENV)

    def test_a_window_without_a_size_is_taken_as_24_by_80(self):
        out, _, _, _ = menu([b"q"], size=(0, 0))
        self.assertIn("WI-FI", text(out))
        self.assertNotIn("The window is too small.", text(out))

    def test_a_new_window_size_does_not_end_the_typing(self):
        for shell in SHELLS:
            keys = [DOWN * 5, ENTER, b"fake-", (30, 100), b"root-pw\r", b"s"]
            out, saved, _, _ = menu(keys, shell=shell)
            self.assertEqual(setting(saved, "ORASPI_ROOT_PASSWORD"), "fake-root-pw", " ".join(shell))

    def test_a_pin_function_in_the_file_is_never_run(self):
        env = ENV + "ORASPI_PINS=2=i2c 5=$(touch${IFS}INJECTED) 6=`touch${IFS}INJECTED` 17=w1\n"
        out, saved, _, _ = menu([b"p"] + [RIGHT] * 14 + [b"b", b"s"], env_text=env)
        self.assertNotIn("INJECTED", menu.files)
        # What the menu does not know is a free pin, and the rest is kept.
        self.assertEqual(setting(saved, "ORASPI_PINS"), "2=i2c 17=w1")

    @unittest.skipIf(os.geteuid() == 0, "root can write everywhere")
    def test_a_save_that_fails_keeps_the_file(self):
        out, saved, _, _ = menu([DOWN] * 8 + [b" ", b"s", b"q", b"q"], before=lambda box: os.chmod(box, 0o500))
        self.assertEqual(saved, ENV)
        self.assertIn("could not be written", text(out))
        self.assertNotIn("Saved the settings", text(out))

    def test_the_terminal_is_given_back(self):
        out, _, _, _ = menu([b"q"])
        # The other screen and the hidden cursor are undone at the end.
        self.assertLess(out.rindex("\x1b[?1049h"), out.rindex("\x1b[?1049l"))
        self.assertLess(out.rindex("\x1b[?25l"), out.rindex("\x1b[?25h"))


class Commands(unittest.TestCase):
    def run_oraspi(self, *args):
        """Run a command with a "docker" in the way that only notes that it was called."""
        box = sandbox()
        try:
            with open(os.path.join(box, "docker"), "w") as f:
                f.write("#!/bin/sh\ntouch \"$(dirname \"$0\")/docker-was-called\"\nexit 1\n")
            os.chmod(os.path.join(box, "docker"), 0o755)
            env = dict(os.environ, PATH=box + ":" + os.environ["PATH"], HOME=box)
            done = subprocess.run(["sh", "./oraspi", *args], cwd=box, env=env, capture_output=True, text=True,
                                  stdin=subprocess.DEVNULL)
            return done, os.path.exists(os.path.join(box, "docker-was-called"))
        finally:
            shutil.rmtree(box)

    def test_help_lists_every_command_and_needs_no_docker(self):
        with open(os.path.join(ROOT, "oraspi")) as f:
            cases = re.findall(r"^(\w[\w| -]*)\)$", f.read().split('case "${1:-help}" in')[1], re.M)
        # "configure" is an old name of "menu".
        commands = [name for case in cases for name in case.split(" | ")
                    if name not in ("help", "-h", "--help", "configure")]
        self.assertGreater(len(commands), 10)
        for args in ((), ("help",), ("--help",)):
            done, docker = self.run_oraspi(*args)
            self.assertEqual(done.returncode, 0)
            self.assertFalse(docker)
            self.assertNotIn("\x1b", done.stdout)
            for command in commands:
                self.assertRegex(done.stdout, r"(?m)^  %s " % command)

    def test_the_command_runs_through_a_link_from_any_folder(self):
        box, other = sandbox(), tempfile.mkdtemp(prefix="oraspi-test-")
        try:
            # In the place of ssh: says in which folder the command ran it.
            with open(os.path.join(other, "ssh"), "w") as f:
                f.write("#!/bin/sh\npwd > \"$SEEN\"\n")
            os.chmod(os.path.join(other, "ssh"), 0o755)
            os.mkdir(os.path.join(other, "bin"))
            links = (os.path.join(other, "oraspi"), os.path.join(other, "bin", "oraspi"))
            os.symlink(os.path.join(box, "oraspi"), links[0])
            # A link to a link, with a path from its own folder.
            os.symlink("../oraspi", links[1])
            for link in links:
                seen = os.path.join(other, "seen")
                env = dict(os.environ, PATH=other + ":" + os.environ["PATH"], HOME=other, SEEN=seen,
                           ORASPI_BOARD="192.0.2.1")
                done = subprocess.run([link, "ssh", "true"], cwd="/", env=env, capture_output=True, text=True,
                                      stdin=subprocess.DEVNULL)
                self.assertEqual(done.returncode, 0, done.stderr)
                with open(seen) as f:
                    self.assertEqual(f.read().strip(), os.path.realpath(box), link)
                os.unlink(seen)
        finally:
            shutil.rmtree(box)
            shutil.rmtree(other)

    def test_an_unknown_command_is_an_error(self):
        done, docker = self.run_oraspi("nothing-like-this")
        self.assertNotEqual(done.returncode, 0)
        self.assertFalse(docker)
        self.assertIn("./oraspi help", done.stderr)

    def test_the_menu_needs_a_terminal(self):
        done, _ = self.run_oraspi("menu")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("needs a terminal", done.stderr)


if __name__ == "__main__":
    unittest.main()
