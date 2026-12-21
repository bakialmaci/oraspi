SUMMARY = "llama.cpp: language model inference in C/C++ (llama-server only)"
HOMEPAGE = "https://github.com/ggml-org/llama.cpp"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://LICENSE;md5=223b26b3c1143120c87e2b13111d3e99"

SRC_URI = "git://github.com/ggml-org/llama.cpp.git;protocol=https;nobranch=1;tag=v${PV}"
# LFM2 chat format: mark where each message starts, so a repeated system prompt
# is not processed again.
SRC_URI += "file://0001-chat-LFM2-mark-where-each-message-starts.patch"
SRCREV = "7b923e60af99239b876f33c192b736623ab573cf"

inherit cmake

# One static llama-server for the CPU, built for the machine's tune (no
# -march=native). No OpenMP (ggml's own thread pool), no HTTPS, and nothing is
# downloaded at build time (no prebuilt web UI, no llama-connect). The
# "no assets available" note in log.do_compile is this: no web UI.
EXTRA_OECMAKE = " \
    -DCMAKE_BUILD_TYPE=Release \
    -DGGML_LTO=ON \
    -DBUILD_SHARED_LIBS=OFF \
    -DGGML_NATIVE=OFF \
    -DGGML_OPENMP=OFF \
    -DLLAMA_BUILD_TESTS=OFF \
    -DLLAMA_BUILD_EXAMPLES=OFF \
    -DLLAMA_BUILD_APP=OFF \
    -DLLAMA_BUILD_TOOLS=ON \
    -DLLAMA_BUILD_SERVER=ON \
    -DLLAMA_BUILD_UI=OFF \
    -DLLAMA_USE_PREBUILT_UI=OFF \
    -DLLAMA_CONNECT=OFF \
    -DLLAMA_OPENSSL=OFF \
    -DLLAMA_SUBPROCESS=OFF \
    -DLLAMA_TOOLS_INSTALL=OFF \
    -DLLAMA_TESTS_INSTALL=OFF \
"
OECMAKE_TARGET_COMPILE = "llama-server"

# The inner loops are the whole work of this program: build them with -O3
# and let the linker inline across files.
TARGET_CFLAGS:append = " -O3"
TARGET_CXXFLAGS:append = " -O3"

do_install() {
    install -D -m 0755 ${B}/bin/llama-server ${D}${bindir}/llama-server
}
