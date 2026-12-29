#!/bin/bash
# Entry point of the oraspi build container.
#
# Mounts:
#   /src   the project folder (layer, .env, out/)
#   /work  the oraspi-work volume (upstream layers, build, downloads, sstate)
#
# The build runs in the volume, never in /src: a Docker Desktop bind mount is
# slow and not case sensitive on macOS and Windows, which breaks Yocto.
set -euo pipefail

SRC=/src
WORK=/work
ENV_FILE=$SRC/.env
OUT=$SRC/out
MACHINE=raspberrypi0-wifi
IMAGE=oraspi-image

die() {
    echo "error: $*" >&2
    exit 1
}

check_mounts() {
    [ -f "$SRC/layers.conf" ] || die "The project folder is not mounted at $SRC."
    [ -w "$WORK" ] || die "$WORK is not writable. Remove the volume: docker volume rm oraspi-work"
}

check_env() {
    [ -f "$ENV_FILE" ] || die "No .env file. Run: oraspi build"
    local key
    for key in ORASPI_WIFI_SSID ORASPI_WIFI_PSK ORASPI_SSH_AUTHORIZED_KEY; do
        grep -q "^$key=." "$ENV_FILE" || die "$key is not set in .env. Run: oraspi menu"
    done
}

# Fetch the upstream layers at the commits pinned in layers.conf.
fetch_layers() {
    local name url rev rest dir
    mkdir -p "$WORK/layers"
    while read -r name url rev rest; do
        case "$name" in '' | '#'*) continue ;; esac
        dir=$WORK/layers/$name
        [ "$(git -C "$dir" rev-parse HEAD 2> /dev/null)" = "$rev" ] && continue
        echo "Fetching $name"
        [ -d "$dir/.git" ] || git clone -q "$url" "$dir"
        git -C "$dir" cat-file -e "$rev^{commit}" 2> /dev/null || git -C "$dir" fetch -q origin
        git -C "$dir" -c advice.detachedHead=false checkout -q "$rev"
    done < "$SRC/layers.conf"
    ln -sfn "$SRC/layers/meta-oraspi" "$WORK/layers/meta-oraspi"
}

enter_build_env() {
    fetch_layers
    export ORASPI_ENV_FILE=$ENV_FILE
    export BB_ENV_PASSTHROUGH_ADDITIONS="ORASPI_ENV_FILE BB_PRESSURE_MAX_MEMORY"
    # From the environment, so a build folder made for another board is fine.
    export MACHINE
    # One job per CPU, but at most one per GB of memory (rounded up). No new
    # task starts while the machine is short of memory.
    local jobs gb
    gb=$(awk '/^MemTotal/ { print int($2 / 1048576) + 1 }' /proc/meminfo)
    jobs=$(nproc)
    [ "$jobs" -le "$gb" ] || jobs=$gb
    export BB_NUMBER_THREADS=${BB_NUMBER_THREADS:-$jobs}
    export PARALLEL_MAKE=${PARALLEL_MAKE:--j $((jobs + 1))}
    export BB_PRESSURE_MAX_MEMORY=${BB_PRESSURE_MAX_MEMORY:-20000}
    cd "$WORK"
    set +u
    TEMPLATECONF=$WORK/layers/meta-oraspi/conf/templates/default \
        source layers/openembedded-core/oe-init-build-env build > /dev/null
    set -u
}

cmd_build() {
    check_env
    enter_build_env
    bitbake "$IMAGE"

    local deploy=$WORK/build/tmp/deploy/images/$MACHINE
    mkdir -p "$OUT"
    (
        # The image holds the Wi-Fi key hash and the SSH key: keep it private.
        umask 077
        # Copy, then rename: a build that is stopped leaves no half file.
        local ext
        for ext in wic.xz wic.bmap ota; do
            cp -L "$deploy/$IMAGE-$MACHINE.rootfs.$ext" "$OUT/oraspi-$MACHINE.$ext.tmp"
            mv "$OUT/oraspi-$MACHINE.$ext.tmp" "$OUT/oraspi-$MACHINE.$ext"
        done
    )
    echo
    echo "Image: out/oraspi-$MACHINE.wic.xz"
    echo "Update file: out/oraspi-$MACHINE.ota"
}

cmd_shell() {
    enter_build_env
    exec bash -i
}

cmd_clean() {
    rm -rf "$WORK/build/tmp"
    echo "Removed the build output. Downloads and the sstate cache are kept."
}

# The "oraspi" script of the project folder starts these, and has the help.
case "${1:-}" in
build) check_mounts; cmd_build ;;
shell) check_mounts; cmd_shell ;;
clean) check_mounts; cmd_clean ;;
*) die "The build container runs build, shell and clean only. See: ./oraspi help" ;;
esac
