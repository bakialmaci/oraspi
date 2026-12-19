# Build container for oraspi. Ubuntu 24.04 is a supported Yocto 6.0 host.
# The base image is pinned by digest so every machine builds on the same system.
FROM ubuntu:24.04@sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18

# Host user and group on Linux, so files written to the project folder keep the
# right owner. Docker Desktop (macOS, Windows) maps ownership itself.
ARG UID=1000
ARG GID=1000

# Yocto host requirements only (Yocto Project manual, "Required Packages for
# the Build Host"), without the packages for building the documentation.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        build-essential chrpath cpio debianutils diffstat file gawk gcc git \
        iputils-ping libacl1 locales lz4 python3 python3-git python3-jinja2 \
        python3-pexpect python3-subunit socat texinfo unzip wget xz-utils zstd \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && locale-gen en_US.UTF-8

RUN userdel -r ubuntu 2> /dev/null || true; \
    getent group "${GID}" > /dev/null || groupadd -g "${GID}" builder; \
    useradd -m -u "${UID}" -g "${GID}" -s /bin/bash builder \
    && mkdir -p /work \
    && chown "${UID}:${GID}" /work \
    && git config --system --add safe.directory /src

COPY entrypoint.sh /usr/local/bin/oraspi-entrypoint

ENV LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
USER builder
WORKDIR /work
ENTRYPOINT ["/usr/local/bin/oraspi-entrypoint"]
CMD ["help"]
