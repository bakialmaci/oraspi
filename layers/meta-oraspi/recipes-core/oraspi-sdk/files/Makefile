# Builds and installs the oraspi library in the development environment
# ("dev setup" runs it). oraspi.h is the whole library for C, oraspi.py the
# whole library for Python, and pins.c is the tool made with it.
CFLAGS ?= -O2 -Wall -Wextra
PREFIX ?= /usr
# Where oraspi.py goes. A .pth file adds the folder to Python.
PYTHON_DIR ?= $(PREFIX)/lib/oraspi

all: liboraspi.a liboraspi.so pins

oraspi.o: oraspi.h
	$(CC) $(CFLAGS) -fPIC -x c -DORASPI_IMPLEMENTATION -c oraspi.h -o $@

liboraspi.a: oraspi.o
	$(AR) rcs $@ oraspi.o

liboraspi.so: oraspi.o
	$(CC) -shared -o $@ oraspi.o

pins: pins.c oraspi.h
	$(CC) $(CFLAGS) -o $@ pins.c

install: all
	install -D -m 0644 oraspi.h $(DESTDIR)$(PREFIX)/include/oraspi.h
	install -D -m 0644 liboraspi.a $(DESTDIR)$(PREFIX)/lib/liboraspi.a
	install -D -m 0755 liboraspi.so $(DESTDIR)$(PREFIX)/lib/liboraspi.so
	install -D -m 0755 pins $(DESTDIR)$(PREFIX)/bin/pins
	install -D -m 0644 oraspi.py $(DESTDIR)$(PYTHON_DIR)/oraspi.py

clean:
	rm -f oraspi.o liboraspi.a liboraspi.so pins
