PS5_PAYLOAD_SDK ?= /opt/ps5-payload-sdk
PS5_CC := $(PS5_PAYLOAD_SDK)/bin/prospero-clang
PS5_INCDIR := $(PS5_PAYLOAD_SDK)/target/include
PS5_LIBDIR := $(PS5_PAYLOAD_SDK)/target/lib

CFLAGS := -O2 -Wall -D_BSD_SOURCE -std=gnu11 -Isrc -I$(PS5_INCDIR)
LDFLAGS := -L$(PS5_LIBDIR)
LIBS := -lkernel_sys -lkernel -lSceUserService -lSceFsInternalForVsh -lSceNet

CMP_SRCS := \
	src/CMP/chives.c \
	src/CMP/key_capture.c \
	src/CMP/metadata_layout.c \
	src/CMP/native_key.c \
	src/CMP/pfs_rebuild.c \
	src/CMP/ps5param.c \
	src/CMP/upload_io.c

all: savegarage-jb-ps5.elf

src/miniz_tinfl.o: src/miniz_tinfl.c
	$(PS5_CC) -O2 -D_BSD_SOURCE -std=gnu11 -Isrc -I$(PS5_INCDIR) -w -c -o $@ $<

savegarage-jb-ps5.elf: src/main.c src/miniz_tinfl.o $(CMP_SRCS)
	$(PS5_CC) $(CFLAGS) $(LDFLAGS) -o $@ src/main.c src/miniz_tinfl.o $(CMP_SRCS) $(LIBS)

clean:
	rm -f savegarage-jb-ps5.elf src/miniz_tinfl.o

.PHONY: all clean
