#!/bin/sh
# Every test of the project. They run on a PC: no board and no Docker.
#
#   tests/run.sh
#
# The library is tested on a file in the place of the chip (ORASPI_MEM), and
# the settings menu in a copy of the project with a .env of its own.
# shellcheck disable=SC2086 # WARN holds several options
set -eu
cd "$(dirname "$0")/.."

SDK=layers/meta-oraspi/recipes-core/oraspi-sdk/files
WARN="-Wall -Wextra -Wpedantic -Wshadow -Werror"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

echo "Shell scripts"
# The scripts of the board run in the ash of busybox.
for f in oraspi tests/run.sh $(grep -rl '^#!/bin/sh' layers/meta-oraspi); do
    sh -n "$f"
    if command -v busybox > /dev/null; then busybox ash -n "$f"; fi
done
bash -n docker/entrypoint.sh
if command -v shellcheck > /dev/null; then shellcheck -S warning oraspi tests/run.sh; fi

echo "oraspi.h"
for std in c99 c11 gnu17; do
    gcc -std=$std -O2 $WARN -x c -DORASPI_IMPLEMENTATION -c $SDK/oraspi.h -o "$tmp/oraspi.o"
done
if command -v g++ > /dev/null; then
    g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -x c++ -DORASPI_IMPLEMENTATION -c $SDK/oraspi.h -o "$tmp/oraspi.o"
fi
# For the processor of the board, when this computer has the compiler.
if command -v arm-linux-gnueabihf-gcc > /dev/null; then
    arm-linux-gnueabihf-gcc -march=armv6kz -mfpu=vfp -mfloat-abi=hard -marm -O2 $WARN -c $SDK/pins.c -o "$tmp/pins.o"
fi
gcc -std=c11 -O2 $WARN -I $SDK tests/test_oraspi.c -o "$tmp/test_oraspi"
ORASPI_MEM="$tmp/mem" "$tmp/test_oraspi"

echo "pins"
# Built in a copy, so nothing is left in the layer when a step fails.
cp -R $SDK "$tmp/sdk"
make -s -C "$tmp/sdk" CFLAGS="-O2 $WARN" DESTDIR="$tmp/root" install
pins="$tmp/root/usr/bin/pins"
ORASPI_MEM="$tmp/mem" "$pins" --ascii > "$tmp/out"
grep -q 'BCM2835' "$tmp/out"
ORASPI_MEM="$tmp/mem" "$pins" list > "$tmp/out"
grep -q '^  11  GPIO17' "$tmp/out"
# A number that is not one must not move a servo: the tool answers with its help, status 2.
for bad in "servo 18 abc" "servo 18 9O" "pwm 18 1000 250" "pwm 18 nan 50" "led offf" "set 54 1"; do
    rc=0
    ORASPI_MEM="$tmp/mem" "$pins" $bad > /dev/null 2>&1 || rc=$?
    if [ $rc -ne 2 ]; then
        echo "pins $bad: status $rc, not 2"
        exit 1
    fi
done

echo "oraspi.py"
python3 -B tests/test_oraspi.py
# With liboraspi.so: the pulse functions go through C.
ORASPI_MEM="$tmp/mem" LD_LIBRARY_PATH="$tmp/root/usr/lib" PYTHONPATH=$SDK python3 -B -c '
import oraspi
assert oraspi.gpio_pulse_in(oraspi.GPIO_26, 1, 20000) is None
oraspi.gpio_pulse(oraspi.GPIO_26, 100)
assert oraspi._lib, "liboraspi.so was not loaded"'
ORASPI_MEM="$tmp/mem" PYTHONPATH=$SDK python3 -B -m oraspi bench > /dev/null

echo "The oraspi command"
python3 -B tests/test_menu.py

echo "All tests passed."
