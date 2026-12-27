#!/bin/sh
# Update a running oraspi board over SSH.
#
#   scripts/ota.sh BOARD [FILE.ota]  install an update (default: the last
#                                    build, out/oraspi-raspberrypi0-wifi.ota)
#   scripts/ota.sh BOARD --status    show the system in each slot
#   scripts/ota.sh BOARD --rollback  go back to the system in the other slot
#
# BOARD is the board's address, for example 192.168.1.50. The script logs in
# as root with your SSH key, like "ssh root@BOARD". Extra ssh options can be
# set in ORASPI_SSH_OPTS, for example ORASPI_SSH_OPTS="-i $HOME/.ssh/oraspi".
#
# The update goes to the slot that is not running, and the board starts it
# once. It becomes the default only when this script can log in to the new
# system. Otherwise the board goes back to the previous system by itself.
set -eu

die() {
    echo "error: $*" >&2
    exit 1
}

usage() {
    echo "Usage: $0 BOARD [FILE.ota | --status | --rollback]" >&2
    exit 2
}

[ $# -ge 1 ] && [ $# -le 2 ] || usage
case "$1" in -* | '') usage ;; esac
board=root@$1
shift

# Run a command on the board. $1: seconds to wait for the connection.
run() {
    t=$1
    shift
    # shellcheck disable=SC2086 # ORASPI_SSH_OPTS holds several options
    ssh ${ORASPI_SSH_OPTS:-} -o BatchMode=yes -o ConnectTimeout="$t" \
        -o ServerAliveInterval=5 -o ServerAliveCountMax=3 "$board" "$@"
}

# Log in to the restarted board and keep the slot. "oraspi-ota commit" exits
# with 3 while the old system still runs, and with 4 if the slot did not start.
confirm() {
    slot=$1
    old_boot=$2
    echo "Waiting for the board to start slot $slot."
    end=$(($(date +%s) + 200))
    sleep 3
    while :; do
        rc=0
        out=$(run 3 oraspi-ota commit "$slot" "$old_boot" 2>&1) || rc=$?
        case $rc in
        0)
            echo "$out"
            return 0
            ;;
        3 | 255) ;;
        *)
            echo "$out" >&2
            return 1
            ;;
        esac
        if [ "$(date +%s)" -ge $end ]; then
            echo "No answer from the board." >&2
            return 1
        fi
        sleep 1
    done
}

update() {
    file=${1:-$(dirname "$0")/../out/oraspi-raspberrypi0-wifi.ota}
    [ -f "$file" ] || die "$file not found. Build it with: ./oraspi build"
    start=$(date +%s)
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    trap 'exit 1' HUP INT TERM
    if ! tar -xf "$file" -C "$tmp" 2> /dev/null ||
        [ "$(head -n 1 "$tmp/manifest" 2> /dev/null)" != "oraspi-ota 1" ]; then
        die "$file is not an oraspi update file."
    fi
    echo "Update: oraspi $(sed -n 's/^version //p' "$tmp/manifest")"

    # The board checks the update and names the boot files it already has.
    rc=0
    reply=$(run 10 oraspi-ota prepare < "$tmp/manifest") || rc=$?
    case $rc in
    0) ;;
    127) die "The board has no update support. Flash this image once: scripts/flash.sh" ;;
    *) die "The board did not accept the update." ;;
    esac
    if echo "$reply" | grep -qx running-same; then
        echo "The board already runs this build."
        return
    fi
    slot=$(echo "$reply" | sed -n 's/^target //p')
    old_boot=$(echo "$reply" | sed -n 's/^boot_id //p')

    send="manifest rootfs.ext4.gz config.txt.gz cmdline.txt.gz"
    kept=0
    for p in $(sed -n 's/^boot [^ ]* [^ ]* //p' "$tmp/manifest"); do
        if echo "$reply" | grep -qxF "have $p"; then
            kept=$((kept + 1))
        else
            send="$send boot/$p.gz"
        fi
    done
    # shellcheck disable=SC2086 # $send is a list of file names
    kib=$(cd "$tmp" && du -ck $send | tail -n 1 | cut -f1)
    echo "Sending $(((kib + 1023) / 1024)) MiB to slot $slot ($kept boot files are already on the board)."
    # shellcheck disable=SC2086
    (cd "$tmp" && COPYFILE_DISABLE=1 tar -cf - $send) | run 10 oraspi-ota install ||
        die "The update did not complete. The board keeps the previous system."

    confirm "$slot" "$old_boot" || die "The update was not kept. The board runs the previous system."
    echo "Done in $(($(date +%s) - start)) s."
}

case "${1:-}" in
--status)
    run 10 oraspi-ota status
    ;;
--rollback)
    start=$(date +%s)
    reply=$(run 10 oraspi-ota rollback) || die "The board did not start the rollback."
    echo "$reply" | grep -v -E '^(target|boot_id) '
    slot=$(echo "$reply" | sed -n 's/^target //p')
    confirm "$slot" "$(echo "$reply" | sed -n 's/^boot_id //p')" ||
        die "The rollback was not kept. The board runs the system it had before."
    echo "Done in $(($(date +%s) - start)) s."
    ;;
-*)
    usage
    ;;
*)
    update "${1:-}"
    ;;
esac
