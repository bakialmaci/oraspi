SUMMARY = "Reads the text of PDF files, in Python only"
HOMEPAGE = "https://github.com/py-pdf/pypdf"
LICENSE = "BSD-3-Clause"
LIC_FILES_CHKSUM = "file://LICENSE;md5=15692a75ec5daafc92ff9e5505a17cc5"

SRC_URI[sha256sum] = "f1051628b0743fbbb547b7d2a2cfac8a66dafd038605502b8a0f5fd815ce9f59"

inherit pypi python_flit_core

RDEPENDS:${PN} = "python3-core python3-io python3-compression python3-datetime python3-numbers \
    python3-logging python3-math python3-crypt python3-stringold python3-xml"
