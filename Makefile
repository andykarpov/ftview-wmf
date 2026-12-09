# FTVIEW.WMF: the FT812 viewer of Wild Commander Improved 1.11i (TS-Conf: Karabas Go / Mini G,
# ZX Evolution + VDAC2) with the sound of an AVI through the ESP32 (ZiFi32) and -mode.
# SDCC 4.3.0 ($SDCC_HOME, default ~/.local/opt/sdcc-4.3.0): the WMF is the same to the byte only
# with the same SDCC (CI checks the committed one).
SDCC_HOME?=$(HOME)/.local/opt/sdcc-4.3.0
export PATH:=$(SDCC_HOME)/bin:$(PATH)
SRC=$(wildcard src/*.c src/*.h src/*.s) $(wildcard vendor/*/*)
BINARY=FTVIEW.WMF
# python with intelhex, z80 1.0b3, Pillow (the tests): make venv
PYTHON?=$(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

all: $(BINARY)

$(BINARY): $(SRC) build.py
	nice -n 19 $(PYTHON) -I build.py --out build
	cp build/FTVIEW.WMF $@

# z80 1.0b3 (the tests use its internals; 1.2.0 changed them): its setup.py finds its folder
# through inspect, which fails under pip; one line patched.
venv:
	python3 -m venv .venv
	.venv/bin/pip install -q -r requirements.txt
	rm -rf build/z80 && mkdir -p build/z80
	curl -sSL https://files.pythonhosted.org/packages/source/z/z80/z80-1.0b3.tar.gz | tar xz -C build/z80
	sed -i 's/^here = .*/here = os.path.abspath(os.path.dirname(__file__))/' build/z80/z80-1.0b3/setup.py
	.venv/bin/pip install -q build/z80/z80-1.0b3

# tests/test_gs.py needs the GS ROM (gs105a.rom in $GS_ROM_DIR), else it skips;
# tests/test_ftconv.py needs ffmpeg
test: $(BINARY)
	nice -n 19 $(PYTHON) -B tests/test_ftview.py --out build
	nice -n 19 $(PYTHON) -B tests/test_esp.py --out build
	nice -n 19 $(PYTHON) -B tests/test_gs.py --out build
	nice -n 19 $(PYTHON) -B tests/test_ftconv.py

clean:
	rm -rf build

.PHONY: all venv test clean
