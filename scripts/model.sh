#!/bin/sh
# Send a language model to a running oraspi board over SSH.
#
#   scripts/model.sh BOARD FILE.gguf   install the model and restart the server
#   scripts/model.sh BOARD --status    show the model and the server
#
# BOARD is the board's address, for example 192.168.1.50. The script logs in
# as root with your SSH key, like ota.sh. Extra ssh options can be set in
# ORASPI_SSH_OPTS, for example ORASPI_SSH_OPTS="-i $HOME/.ssh/oraspi".
#
# The first model makes the /data partition on the free space of the card.
# The model stays there through updates and rollbacks.
set -eu

die() {
    echo "error: $*" >&2
    exit 1
}

usage() {
    echo "Usage: $0 BOARD FILE.gguf | --status" >&2
    exit 2
}

[ $# -eq 2 ] || usage
case "$1" in -* | '') usage ;; esac
board=root@$1

run() {
    # shellcheck disable=SC2086 # ORASPI_SSH_OPTS holds several options
    ssh ${ORASPI_SSH_OPTS:-} -o BatchMode=yes -o ConnectTimeout=10 \
        -o ServerAliveInterval=5 -o ServerAliveCountMax=3 "$board" "$@"
}

if [ "$2" = --status ]; then
    run oraspi-llm status
    exit
fi

file=$2
[ -f "$file" ] || die "$file not found"
[ "$(head -c 4 "$file")" = GGUF ] || die "$file is not a GGUF model file"
name=$(basename "$file")
case "$name" in
*[!A-Za-z0-9._-]* | .*) die "rename the file: use only letters, digits, '.', '_' and '-'" ;;
esac
size=$(wc -c < "$file")
# The board has 1 GB of RAM. The model, its cache and the system must fit.
[ "$size" -le $((600 * 1048576)) ] || die "$name is too big for the board (more than 600 MiB)"

start=$(date +%s)
if command -v sha256sum > /dev/null; then
    sum=$(sha256sum "$file" | cut -d' ' -f1)
else
    sum=$(shasum -a 256 "$file" | cut -d' ' -f1)
fi
echo "Sending $name ($((size / 1048576)) MiB) to the board."
run oraspi-llm install "$sum" "$name" < "$file"

echo "Waiting for the server to load the model."
end=$(($(date +%s) + 120))
while :; do
    out=$(run oraspi-llm status)
    case "$out" in
    *"Server: ready"*) break ;;
    *"Server: stopped"*) die "the server did not start. Run 'oraspi-llm status' on the board." ;;
    esac
    [ "$(date +%s)" -lt $end ] || die "the server did not load the model in 2 minutes"
    sleep 2
done
echo "$out"
echo "Done in $(($(date +%s) - start)) s."
