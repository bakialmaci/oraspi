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

usage() {
    cat << 'EOF'
Usage: oraspi <command>

  build       Build the image and the update file in out/. Asks for the
              Wi-Fi and SSH settings the first time and saves them in .env.
  flash       Write the image to an SD card in this computer, for a new card.
              Asks which card if there are several, and asks before erasing.
  ota         Send the build to the board. Builds first if something changed.
              --status shows the systems, --rollback goes back.
  ssh         Log in to the board
  dev         Open the development environment on the board (gcc, python3)
  board       Search the local network for the board again
  configure   Ask for the settings again
  format      Make the project folder as it is on GitHub again: removes .env,
              the builds and every local change. Asks first. With --all it
              also removes the build container and its data.
  shell       Open a shell in the build environment (bitbake, devtool)
  clean       Remove the build output, keep downloads and the sstate cache
  help        Show this help

The board is found on the local network. With several boards you choose one.
Set ORASPI_BOARD to use a name or address directly.

EOF
}

check_mounts() {
    [ -f "$SRC/layers.conf" ] || die "The project folder is not mounted at $SRC."
    [ -w "$WORK" ] || die "$WORK is not writable. Remove the volume: docker volume rm oraspi-work"
}

check_env() {
    [ -f "$ENV_FILE" ] || die "No .env file. Run: oraspi build"
    local key
    for key in ORASPI_WIFI_SSID ORASPI_WIFI_PSK ORASPI_SSH_AUTHORIZED_KEY; do
        grep -q "^$key=." "$ENV_FILE" || die "$key is not set in .env. Run: oraspi configure"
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

cmd_configure() {
    [ -t 0 ] || die "configure needs an interactive terminal."
    local answer ssid psk country key password
    if [ -f "$ENV_FILE" ]; then
        read -rp ".env already exists. Replace it? [y/N] " answer
        [[ $answer == [yY] ]] || exit 0
    fi

    # The defaults come from the computer (see the oraspi script).
    local default_ssid=${ORASPI_DEFAULT_SSID:-}
    IFS= read -rp "Wi-Fi name (SSID, 2.4 GHz)${default_ssid:+ [$default_ssid]}: " ssid
    ssid=${ssid:-$default_ssid}
    [ -n "$ssid" ] || die "The SSID is empty."

    IFS= read -rsp "Wi-Fi passphrase (hidden): " psk
    echo
    [ ${#psk} -ge 8 ] && [ ${#psk} -le 63 ] || die "The passphrase must be 8 to 63 characters."

    read -rp "Wi-Fi country code [NL]: " country
    country=${country:-NL}
    [[ $country =~ ^[A-Za-z]{2}$ ]] || die "The country code must be two letters."

    key=${ORASPI_DEFAULT_KEY:-}
    if [ -n "$key" ]; then
        echo "SSH key: the key of this computer may log in as root."
    else
        echo "Paste the SSH public key that may log in as root (one line, for example"
        echo "the content of ~/.ssh/id_ed25519.pub):"
        IFS= read -r key
    fi
    [[ $key =~ ^(ssh-ed25519|ecdsa-sha2-nistp(256|384|521)|ssh-rsa)\  ]] ||
        die "That is not an SSH public key line."

    IFS= read -rsp "Password of root for SSH (hidden, empty for key-only login): " password
    echo
    [ -z "$password" ] || [ ${#password} -ge 8 ] || die "The password must be 8 characters or more."

    (
        umask 077
        printf 'ORASPI_WIFI_SSID=%s\nORASPI_WIFI_PSK=%s\nORASPI_WIFI_COUNTRY=%s\nORASPI_SSH_AUTHORIZED_KEY=%s\nORASPI_ROOT_PASSWORD=%s\n' \
            "$ssid" "$psk" "${country^^}" "$key" "$password" > "$ENV_FILE"
    )
    echo "Saved .env."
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

case "${1:-help}" in
configure) check_mounts; cmd_configure ;;
build) check_mounts; cmd_build ;;
shell) check_mounts; cmd_shell ;;
clean) check_mounts; cmd_clean ;;
help | -h | --help) usage ;;
*) usage; exit 1 ;;
esac
