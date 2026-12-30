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
pin = oraspi.Pin(oraspi.GPIO_26)
assert pin.pulse_in(1, 20000) is None
pin.pulse(100)
assert oraspi._lib, "liboraspi.so was not loaded"'
ORASPI_MEM="$tmp/mem" PYTHONPATH=$SDK python3 -B -m oraspi bench > /dev/null

echo "Examples"
python3 -B tests/test_examples.py
make -s -C "$tmp/sdk/examples" CFLAGS="-O2 $WARN -I$tmp/root/usr/include" LDFLAGS="-L$tmp/root/usr/lib"
for example in MCP3008 DHT22 TASKS; do
    gcc -std=c11 -O2 $WARN -D$example -I "$tmp/root/usr/include" -I $SDK/examples tests/test_examples.c \
        -o "$tmp/test_example" "$tmp/root/usr/lib/liboraspi.a" -lm
    ORASPI_MEM="$tmp/mem" "$tmp/test_example"
done
# A C example as a program: it runs without a sensor, and a stop signal ends it with status 0.
ORASPI_MEM="$tmp/mem" ORASPI_LOG=off LD_LIBRARY_PATH="$tmp/root/usr/lib" "$tmp/sdk/examples/humidity_dht22" &
example=$!
sleep 1
kill -TERM $example
wait $example

echo "dev"
# The part of dev that copies the examples to /work, with folders of the test.
sed -n '/^examples_sync() {$/,/^}$/p' layers/meta-oraspi/recipes-core/oraspi-dev/files/dev > "$tmp/sync.sh"
(
    # shellcheck source=/dev/null
    . "$tmp/sync.sh"
    is() {
        if [ "$1" != "$2" ]; then
            echo "examples_sync: $3: \"$1\", not \"$2\""
            exit 1
        fi
    }
    first=$tmp/first second=$tmp/second mine=$tmp/work/examples
    mkdir "$first" "$second"
    for name in same.py changed.py removed.py updated.py; do echo one > "$first/$name"; done
    examples_sync "$first" "$mine"
    is "$(ls "$mine" | tr '\n' ' ')" "changed.py removed.py same.py updated.py " "the first copy"
    echo mine > "$mine/changed.py"
    echo mine > "$mine/own.py"
    rm "$mine/removed.py"
    echo one > "$second/same.py"
    for name in changed.py removed.py updated.py new.py; do echo two > "$second/$name"; done
    # Twice: the second time must not undo the first.
    for again in 1 2; do
        examples_sync "$second" "$mine"
        is "$(cat "$mine/changed.py")" mine "a file that the user changed"
        is "$(cat "$mine/own.py")" mine "a file of the user"
        is "$(cat "$mine/updated.py")" two "a file that is as it came"
        is "$(cat "$mine/new.py")" two "a new file"
        is "$(cat "$mine/same.py")" one "a file that did not change"
        is "$(ls "$mine" | tr '\n' ' ')" "changed.py new.py own.py same.py updated.py " "a file that the user removed, try $again"
    done
)

echo "The oraspi command"
python3 -B tests/test_menu.py

echo "All tests passed."
