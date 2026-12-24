# Native installer plus a standalone PC setup host.
PYTHON := python3
LOADER ?= $(if $(wildcard third_party/ps5-webkit-remote-loader/installer/common/common.mk),third_party/ps5-webkit-remote-loader,../..)
INSTALLER_COMMON := $(LOADER)/installer/common
include $(INSTALLER_COMMON)/common.mk
SDK := /opt/ps5-payload-sdk
CC := $(SDK)/bin/prospero-clang
STRIP := $(SDK)/bin/prospero-strip
TARGET := $(SDK)/target
CFLAGS := -Os -Wall -ffunction-sections -fdata-sections -Iinclude -I$(INSTALLER_COMMON) -I$(TARGET)/include
LDFLAGS := -Wl,--gc-sections
LIBS := $(TARGET)/lib/libmicrohttpd.a -L$(TARGET)/lib -lpthread \
        -lSceNetCtl -lSceUserService -lSceSystemService -lSceAppInstUtil
EMBEDDED_AUTOLOAD_H := include/embedded_autoload.h
EMBEDDED_AUTOLOAD_C := include/embedded_autoload.c
SRCS := src/main.c src/http_server.c $(INSTALLER_COMMON_SRCS) $(EMBEDDED_AUTOLOAD_C)
ELF := installer.elf

# One version per make invocation, including dirty-tree builds.
ifndef BUILD_VERSION
BUILD_VERSION := $(shell $(PYTHON) tools/gen_version.py --print)
endif
export BUILD_VERSION

ifndef BUILD_TITLE
BUILD_TITLE := $(shell $(PYTHON) tools/gen_version.py --title)
endif

# Modular autoloader page carrying autoloader.js (selection orchestrator),
# Wobkot Relapse, autoload.js, autoload.elf, and elfldr.elf.
# All assets are cached individually via AppCache or served via HTTP.
ELFLDR_TAG ?= $(shell git -C third_party/ps5-elfldr describe --tags --always 2>/dev/null || echo v0.27-b57d0e9)
ELFLDR_VIRTUAL := shared/elfldr-ps5-$(ELFLDR_TAG).elf
APP_PAGE := build/autoloader/index.html
HOST_PAGE := build/host/index.html
STAGE := frontend/dist
REGISTRY := include/file_registry.h include/file_registry.c
ICONS := assets/icon0.png assets/icon.ico
# ElNino project logo (project-logo.png) is the homescreen icon and the
# installer page logo; assets/icon0.png is a committed 512x512 copy of it.
INSTALLER_LOGO := frontend/elnino/project-logo.png
HOST_PAYLOAD ?= $(ELF)
PAYLOAD_TAG ?= $(shell git -C third_party/ps5-unified-autoloader describe --tags --always 2>/dev/null || echo v0.1.6-e7093cd)
AUTOLOAD_PAYLOAD_VIRTUAL ?= ps5-unified-autoloader-$(PAYLOAD_TAG).elf
HOST_PAYLOAD_VIRTUAL ?= $(if $(filter-out installer.elf,$(notdir $(HOST_PAYLOAD))),$(notdir $(HOST_PAYLOAD)),webkit-autoloader-installer_v$(BUILD_VERSION).elf)

# Optional cache-repair hardware test builds; use make clean all when changing.
SIMULATE ?= 0
ifneq ($(SIMULATE),0)
CFLAGS += -DINSTALLER_SIMULATE_CACHE_CORRUPTION=$(SIMULATE)
endif

all: $(ELF)

version:
	$(PYTHON) tools/gen_version.py

print-version:
	@echo $(BUILD_VERSION)

test:
	$(PYTHON) tools/test_modular_build.py
	node tools/test_elfldr_check.js
	node tools/test_autoload_payload.js
	node tools/test_installer.js
	node tools/test_selection_flow.js

# Run on Linux or in the SDK container; PS5 services are stubbed.
test-native:
	$(PYTHON) $(LOADER)/tools/installer_common_test.py

icons: $(ICONS) $(INSTALLER_LOGO)
# Both icons are committed (generated from frontend/elnino/project-logo.png).
assets/icon0.png:
	@test -f $@ || (echo "Missing assets/icon0.png (512x512 copy of frontend/elnino/project-logo.png)" && exit 1)
assets/icon.ico:
	@test -f $@ || $(PYTHON) tools/gen_icons.py

payload-deps:
	./tools/download_deps.sh

$(EMBEDDED_AUTOLOAD_C): payloads/autoload.elf tools/gen_embedded_autoload.py
	$(PYTHON) tools/gen_embedded_autoload.py

# Offline autoloader page: the self-contained ElNino frontend (PS5 14.00-14.42)
# with its own WebKit/kernel chain and bundled elfldr; no Wobkot/remote-loader
# runtime is staged.
page:
	@mkdir -p build/autoloader
	$(PYTHON) tools/build_elnino_page.py \
	    --output-dir build/autoloader \
	    --title "$(BUILD_TITLE)" \
	    --version $(BUILD_VERSION)

registry: version page $(INSTALLER_LOGO)
	rm -rf $(STAGE)
	@mkdir -p $(STAGE)/app/$(BUILD_VERSION)
	cp frontend/installer-page/index.html $(STAGE)/
	cp $(INSTALLER_LOGO) $(STAGE)/logo.png
	cp frontend/pointer/index.html $(STAGE)/app/index.html
	cp -R build/autoloader/. $(STAGE)/app/$(BUILD_VERSION)/
	@echo "$(BUILD_VERSION)" > $(STAGE)/VERSION
	$(PYTHON) tools/gen_file_registry.py $(STAGE) $(word 1,$(REGISTRY)) $(word 2,$(REGISTRY))

$(ELF): registry icons $(SRCS) $(wildcard include/*.h) $(INSTALLER_COMMON_HEADERS) $(EMBEDDED_AUTOLOAD_C)
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $(SRCS) include/file_registry.c $(LIBS)
	$(STRIP) $@

# The setup host embeds the modular autoloader and installer ELF for PC serving.
host: $(HOST_PAYLOAD) payload-deps assets/icon.ico
	@mkdir -p build/host
	$(PYTHON) tools/build_modular_page.py \
	    --output-dir build/host \
	    --loader-dir $(LOADER) \
	    --title "$(BUILD_TITLE)" \
	    --version $(BUILD_VERSION) \
	    --elfldr-name $(notdir $(ELFLDR_VIRTUAL)) \
	    --elfldr-bin build/deps/elfldr.elf \
	    --payload-name $(HOST_PAYLOAD_VIRTUAL) \
	    --payload-bin $(HOST_PAYLOAD)
	$(PYTHON) $(LOADER)/tools/build_host.py \
	    --dir build/host \
	    --version $(BUILD_VERSION) --name "PS5 WEBKIT AUTOLOADER" --output webkit-autoloader-host.py

dev: page
	$(PYTHON) -m http.server 8123 --bind 127.0.0.1 --directory build/autoloader

clean:
	rm -rf $(STAGE) build/autoloader build/host
	rm -f $(ELF) $(REGISTRY) $(EMBEDDED_AUTOLOAD_H) $(EMBEDDED_AUTOLOAD_C) include/wkali_version.h webkit-autoloader-host.py

.PHONY: all version print-version test test-native icons payload-deps page registry host dev clean
