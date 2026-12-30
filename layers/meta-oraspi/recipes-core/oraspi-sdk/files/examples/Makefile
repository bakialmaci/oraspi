# Builds the C examples: "make" for all of them, "make realtime_tasks" for one.
CFLAGS ?= -O2 -g -Wall -Wextra
# Checks that cost almost nothing: a write over the end of a buffer ends the
# program at that place, and does not go on with damaged memory.
CFLAGS += -fstack-protector-strong -D_FORTIFY_SOURCE=2
LDLIBS ?= -loraspi -lm

PROGRAMS = $(basename $(wildcard *.c))

all: $(PROGRAMS)

clean:
	rm -f $(PROGRAMS)

.PHONY: all clean
