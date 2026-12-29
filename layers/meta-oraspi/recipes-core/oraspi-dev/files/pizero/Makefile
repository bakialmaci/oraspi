# Builds and installs pizero inside the development environment (dev setup).
CFLAGS = -O2 -Wall -Wextra -Wno-unused-parameter
PYTHON_INCLUDE != python3 -c 'import sysconfig; print(sysconfig.get_paths()["include"])'
# Where pizero.py and _pizero.so go. A .pth file adds it to Python.
PYTHON_DIR = /usr/lib/pizero

all: libpizero.a libpizero.so pz _pizero.so

pizero.o: pizero.c pizero.h
	$(CC) $(CFLAGS) -fPIC -c pizero.c

libpizero.a: pizero.o
	$(AR) rcs $@ pizero.o

libpizero.so: pizero.o
	$(CC) -shared -o $@ pizero.o

pz: pz.c libpizero.a
	$(CC) $(CFLAGS) -o $@ pz.c libpizero.a

_pizero.so: pizero_py.c pizero.o
	$(CC) $(CFLAGS) -fPIC -shared -I$(PYTHON_INCLUDE) -o $@ pizero_py.c pizero.o

install: all
	install -D -m 0644 pizero.h /usr/include/pizero.h
	install -D -m 0644 libpizero.a /usr/lib/libpizero.a
	install -D -m 0755 libpizero.so /usr/lib/libpizero.so
	install -D -m 0755 pz /usr/bin/pz
	install -D -m 0755 _pizero.so $(PYTHON_DIR)/_pizero.so
	install -D -m 0644 pizero.py $(PYTHON_DIR)/pizero.py
