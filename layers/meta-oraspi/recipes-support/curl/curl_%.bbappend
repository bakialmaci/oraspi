# No internationalized domain names (libidn2, libunistring) and no AWS request
# signing. HTTPS (OpenSSL), proxies, compression and IPv6 stay.
PACKAGECONFIG:remove = "libidn aws"
