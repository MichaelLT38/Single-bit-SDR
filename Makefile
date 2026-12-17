# UPduino 3.0 one-bit AM radio - build with Lattice Radiant (Synplify Pro), simulate with Questa.
#
#   make bit MILESTONE=0        build a milestone (0..6) -> build/m0/, then build/am_radio.bin
#   make prog                   program build/am_radio.bin into the board's flash
#   make sim                    run all unit testbenches in Questa
#   make help                   list every target
#
# Works from PowerShell, cmd or Git Bash: recipes only run programs (no shell built-ins).

RADIANT   ?= C:/lscc/radiant/2025.2.1
PY        ?= python
MILESTONE ?= 0
FREQ_KHZ  ?= 1290
USE_FIR   ?= 0
FB_INVERT ?= 0
USE_HSOSC ?= 0

RADIANTC := $(RADIANT)/bin/nt64/radiantc.exe
PGRCMD   := $(RADIANT)/programmer/bin/nt64/pgrcmd.exe
QUESTA   := $(RADIANT)/questasim/win64
BUILD    := build/m$(MILESTONE)

# scripts/build.tcl reads its settings from the environment
export MILESTONE FREQ_KHZ USE_FIR FB_INVERT USE_HSOSC

.PHONY: help roms lint sim sim-radio synth pnr bit prog report clean

help:
	@$(PY) -c "print(open('Makefile').read().split('.PHONY')[0])"
	@$(PY) -c "print('targets: roms lint sim sim-radio synth pnr bit prog report clean')"

roms:
	$(PY) scripts/gen_sincos.py

lint:
	$(PY) scripts/run_sim.py --questa $(QUESTA) --radiant $(RADIANT) --lint

sim:
	$(PY) scripts/run_sim.py --questa $(QUESTA) --radiant $(RADIANT) --units

sim-radio:
	$(PY) scripts/run_sim.py --questa $(QUESTA) --radiant $(RADIANT) tb_radio
	$(PY) sim/analyze.py

synth: export STAGE = synth
synth:
	$(RADIANTC) scripts/build.tcl

pnr: export STAGE = pnr
pnr:
	$(RADIANTC) scripts/build.tcl
	$(PY) scripts/report.py $(BUILD)

bit: export STAGE = bit
bit:
	$(RADIANTC) scripts/build.tcl
	$(PY) scripts/report.py $(BUILD) --copy

prog:
	$(PY) scripts/program.py $(PGRCMD)

report:
	$(PY) scripts/report.py $(BUILD)

clean:
	$(PY) -c "import shutil; [shutil.rmtree(d, True) for d in ('build', 'sim/work', 'sim/lib', 'sim/out')]"
