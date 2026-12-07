# UPduino 3.0 one-bit AM radio: build prompt (SystemVerilog)

**How to use this file:** Open a new coding-agent session (for example Claude Code) in an empty folder. Attach or paste this whole file and say: *"Build this project exactly as specified. Work milestone by milestone and stop at each hardware checkpoint so I can test."* Everything below the line is addressed to that agent.

---

## 1. Your role and the goal

You are building a complete, synthesizable **SystemVerilog** project for a **UPduino 3.0** board (Lattice iCE40UP5K-SG48). It receives **AM broadcast radio** and plays the audio through a powered speaker. This is a "1-bit SDR". A fast comparator turns the antenna signal into a 1-bit stream, sampled at 48 MHz. The FPGA does all of the radio processing after that.

- **Default station: WHIO, 1290 kHz, Dayton, Ohio** (news/talk).
- **The human:** a student or hobbyist with some programming and basic electronics experience, building a first SDR. Explain hardware steps plainly in the README.
- **Success:** intelligible audio from WHIO 1290 kHz (or another local AM station) through the speaker. Version 1 will have weak sensitivity and poor selectivity, and that is acceptable.

## 2. Fixed decisions (ask the human before changing any of these)

| Decision | Value |
|---|---|
| HDL | SystemVerilog (IEEE 1800-2017): synthesizable RTL as supported by Synplify Pro, full language in testbenches under Questa (see section 5) |
| Board | UPduino 3.0 (iCE40UP5K-SG48) with its 12 MHz on-board oscillator |
| System clock | 48 MHz from the iCE40 PLL, single clock domain |
| Band | AM medium wave, 530–1700 kHz, 10 kHz US channel steps |
| Default frequency | 1290 kHz (WHIO Dayton) |
| Sampler | External fast comparator (Path A, default). On-chip differential input is an optional experiment (Path B) |
| Down-conversion | NCO + quadrature mixer, then CIC decimator ÷2048, giving 23,437.5 Hz complex baseband |
| Demodulation | Envelope detection (exact magnitude via CORDIC), DC removal, simple AGC |
| Audio out | Streamed to a Python app on the PC over the UPduino's own USB cable (FT232H serial link, section 3), which plays it on the PC's speakers. The first-order sigma-delta DAC on `audio_out` stays in the design as an optional speaker output |
| Tuning control | From the PC app over the same link. Two push buttons (optional) still work |
| Toolchain | Lattice: Radiant (project, map, place and route, timing, bitstream), Synplify Pro for Lattice (synthesis), QuestaSim Lattice OEM (simulation), Radiant Programmer. No open-source FPGA tools (see section 4) |

## 3. Target hardware facts

- **FPGA:** iCE40UP5K-SG48 with 5,280 LUTs, 8 DSP blocks (Radiant primitive `MAC16`: 16×16 multiply, 32-bit accumulate), 120 kbit EBR, 1 Mbit SPRAM and one PLL. It has only I/O banks 0, 1 and 2.
- **Primitive names:** Radiant uses its own iCE40UP primitive names, not the iCEcube2/open-source `SB_*` names: `PLL_B` (not `SB_PLL40_CORE`/`SB_PLL40_PAD`), `RGB` (not `SB_RGBA_DRV`), `IFD1P3AZ`/`OFD1P3AZ` I/O-cell registers (not registered `SB_IO`) and `MAC16` (not `SB_MAC16`). Their parameter values are strings, for example `.DIVF("63")`.
- **Pin labels:** UPduino header labels `gpio_N` match FPGA package pin N. For example, the global inputs are G0 = gpio_35, G1 = gpio_37, G3 = gpio_20 and G6 = gpio_44. **Check every pin you use against the UPduino 3.0 pinout** (https://upduino.readthedocs.io/en/latest/features/specs.html) before finalizing the `.pdc`.
- **12 MHz clock:** The on-board oscillator reaches **gpio_20** (global input G3) only when the **OSC jumper R16 is shorted**. The human must short R16. Leave the qSPI jumpers open, because qSPI also uses gpio_20.
- **Silkscreen bug:** On the UPduino 3.0 the silkscreen swaps the GND and 12 MHz header pins (positions 41 and 42). The online pinout is correct. Mention this in the README.
- **Leave gpio_35 unused.** The UPduino docs say that using it as a non-clock input prevents use of the PLL. The only exception is the PLL fallback in section 9.
- **RGB LED:** Drive it through the RGB LED driver hard IP (Radiant primitive `RGB`) on package pins 39 (RGB0, green), 40 (RGB1, blue) and 41 (RGB2, red). The outputs are open-drain current sinks. Use `CURRENT_MODE("1")` (half current) and the lowest setting, `RGB0_CURRENT("0b000001")` and the same for RGB1 and RGB2 (2 mA in half-current mode). Tie `CURREN` and `RGBLEDEN` high, and connect the RGB0–RGB2 outputs straight to top-level ports.
- **Flash pins:** Pins 14 and 15 carry the PC link after configuration (below). Never drive pin 16 (flash CS#, held high by R8) or pin 17 (flash data out).
- **USB and the PC link:** The FT232H has a single channel. Radiant Programmer uses it (MPSSE mode) to program the flash. After configuration, when the PC opens the board's COM port, the FT232H runs as a serial port whose TXD (ADBUS0) reaches FPGA pin 15 and whose RXD (ADBUS1, through R12) listens to FPGA pin 14. These are on-board traces, so the link needs no wiring. Tested on a UPduino 3.0 at 3 Mbaud (16 clocks per bit at 48 MHz), with 0 errors in 25,600 echoed bytes. Rules:
  - After programming, reset the FT232H (D2XX `FT_ResetDevice` + `FT_SetBitMode(0, 0)`, `scripts/ftdi_reset.py`), or the COM port stays silent and writes can block. `make prog` does this.
  - Open the COM port with DTR and RTS de-asserted. DTR# drives the flash chip select.
  - The programmer and the COM port cannot share the chip: the PC app must close the port before `make prog`.

## 4. Toolchain

Use the **Lattice Radiant** toolchain throughout. Do not use yosys, nextpnr, icestorm, Icarus Verilog or Verilator.

| Job | Tool |
|---|---|
| Project, map, place and route, timing analysis, bitstream | Lattice Radiant 2025.2 or newer |
| Synthesis | Synplify Pro for Lattice, run from inside Radiant |
| Simulation | QuestaSim Lattice OEM edition (ships with Radiant) |
| Programming | Radiant Programmer (GUI, or `pgrcmd` from the command line) |
| Scripts (ROM and FIR generation, FFT analysis) | Python 3 with numpy and scipy |
| Build wrapper | GNU Make for Windows |

- **Install location:** Radiant installs to `C:\lscc\radiant\<version>` (this project uses 2025.2.1) and does not put its tools on PATH. Set `RADIANT ?= C:/lscc/radiant/2025.2.1` in the Makefile and call each tool by full path: `$(RADIANT)/bin/nt64/radiantc.exe`, `$(RADIANT)/questasim/win64/vlib.exe`, `vlog.exe` and `vsim.exe`, and `$(RADIANT)/programmer/bin/nt64/pgrcmd.exe`.
- **License:** The free Radiant license from Lattice covers Radiant, Synplify Pro and Questa OEM. `LM_LICENSE_FILE` must point at it. Questa 2025 reads `SALT_LICENSE_SERVER` instead, so the simulation scripts set that to the same file.
- **Use Synplify Pro, not LSE.** Radiant's default synthesis engine is LSE (Lattice Synthesis Engine), which supports less SystemVerilog. Create the project with `-synthesis "synplify"` and check that the synthesis log (`.srr`) comes from Synplify Pro.
- **Build flow (Radiant Tcl in `scripts/build.tcl`, run with `radiantc scripts/build.tcl` and wrapped in the Makefile):**
  ```
  prj_create -name am_radio -dir build -impl impl_1 -dev iCE40UP5K-SG48I \
      -performance "High-Performance_1.2V" -synthesis "synplify"
  prj_add_source rtl/am_radio_pkg.sv rtl/top.sv ...        ;# package first
  prj_add_source constraints/upduino3.sdc constraints/upduino3.pdc
  prj_set_top_module top
  prj_set_impl_opt -impl impl_1 HDL_PARAM "MILESTONE=$m;DEFAULT_KHZ=$khz"
  prj_save
  prj_run Synthesis -impl impl_1
  prj_run Map       -impl impl_1
  prj_run PAR       -impl impl_1
  prj_run Export    -impl impl_1                           ;# writes the .bin
  prj_close
  ```
  - Confirm the exact device string and performance grade with `dev_list_device -family iCE40UP` in `radiantc`, and the top-level-parameter option name in the Radiant Tcl Command Reference Guide (installed under `<radiant>/docs`). If setting parameters through the project doesn't work, have the script generate a small wrapper in `build/` that instantiates `top` with the chosen parameters.
  - Pass `MILESTONE` and `FREQ_KHZ` from make to the script through environment variables (`$::env(MILESTONE)` in Tcl).
  - The project in `build/` also opens in the Radiant GUI, which the human can use to look at timing and placement.
- **Simulation flow (Questa, wrapped in the Makefile):**
  ```
  vlib sim/work
  vlog -sv -work sim/work rtl/am_radio_pkg.sv rtl/<module>.sv sim/tb_<module>.sv
  vsim -c -work sim/work tb_<module> -do "run -all; quit -f"
  ```
  Testbenches that reach Lattice primitives (`PLL_B`, `RGB`, `IFD1P3AZ`, `OFD1P3AZ`) need the iCE40UP simulation models from `<radiant>/cae_library/simulation/verilog/iCE40UP/`. Compile the ones you need into a library `sim/lib/iCE40UP` once and add `-L iCE40UP` to `vsim`. Radiant's Simulation Wizard shows the exact compile commands it uses.
- **Programming:** Use Radiant Programmer with device family iCE40 UltraPlus, device iCE40UP5K, cable HW-USBN-2B (FTDI), port FTUSB-0 and operation SPI Flash Program. Select the flash part fitted to the UPduino (read the chip marking). Save the setup as `scripts/upduino3.xcf` and program from make with `pgrcmd -infile scripts/upduino3.xcf`.
  - Radiant Programmer talks to the board through the normal FTDI driver that Radiant installs, so Zadig is not needed.
  - If Radiant Programmer cannot see the UPduino's single-channel FT232H, stop and ask the human. The fallback is the standalone `iceprog` utility with a WinUSB driver installed by Zadig. Radiant's `.bin` is a standard iCE40 bitstream, so `iceprog` can flash it. Zadig replaces the FTDI driver, which stops Radiant Programmer working until the driver is reverted in Device Manager. Document both directions if you use it.
- **PLL check:** Confirm the settings with Radiant's IP Catalog PLL module (iCE40UP, 12 MHz in, 48 MHz out). Expect DIVR=0, DIVF=63, DIVQ=4, FILTER_RANGE=1. By hand: VCO = 12 MHz × (DIVF+1) / (DIVR+1) = 768 MHz, and output = VCO / 2^DIVQ = 48 MHz. The PFD is 12 MHz. All of these are inside the UltraPlus limits (VCO 533–1066 MHz, PFD 10–133 MHz, PLLOUT 16–275 MHz).

## 5. SystemVerilog rules (Synplify Pro for synthesis, Questa for simulation)

Synplify Pro and Questa both support IEEE 1800-2017 SystemVerilog, so you can write normal modern SystemVerilog. Synthesizable RTL is still a subset of the language: write RTL that Synplify Pro accepts, and use the richer features in testbenches.

- **Use freely in RTL:** `logic`, `always_ff`, `always_comb`, packages (put shared constants such as tuning words, sample rates and widths in `rtl/am_radio_pkg.sv` and `import am_radio_pkg::*;`), `typedef enum`, `typedef struct packed`, `unique case`/`priority case`, `function automatic`, `$clog2`, `generate`, parameterized widths, explicit `$signed`, and `initial` + `$readmemh` for ROM initialization (Synplify uses it to initialize inferred ROM and EBR).
- **Interfaces** are allowed where they make the code clearer, but keep `top`'s ports as plain signals so the constraint files can name them.
- **Assertions:** SVA is welcome. Put assertions that live inside RTL files between `// synthesis translate_off` and `// synthesis translate_on`, or put them in testbenches or `bind` files.
- **Testbenches only:** classes, `real` math, file I/O and `$fatal`. Check that the Questa OEM edition allows randomization (`randomize`) and functional coverage before relying on them.
- **Don't use in RTL:** `real`, classes, delays (`#`), and `initial` blocks other than ROM initialization.
- **Lint:** Every RTL file must compile with no errors or warnings in `vlog -sv -lint` and synthesize in Synplify Pro without errors. Review every Synplify warning in the `.srr` log (inferred latches, width mismatches, removed logic). Fix it, or add a comment explaining why it is safe.
- **Vendor primitives:** Use the Radiant names from section 3. The exact ports and parameters are in `<radiant>/cae_library/synthesis/verilog/iCE40UP.v`, and the behavioral models are in `<radiant>/cae_library/simulation/verilog/iCE40UP/`.
- **Style:** one module per file (the package in its own file), `snake_case` names, a synchronous active-high `rst` from a power-on reset generator, explicit signed arithmetic, parameterized widths, and comments that explain the radio math.

## 6. Front-end hardware (what the human wires on a breadboard)

### Why an external comparator is the default

The iCE40 UltraPlus has differential comparators on paired I/O pins, but three things make them a risky first path on the UPduino:

1. Lattice's own FAQ says UltraPlus does not support the LVDS I/O standards.
2. The datasheet only specifies the comparator at VCCIO = 2.5 V, with a guaranteed threshold of ±250 mV. The UPduino runs its banks at 3.3 V.
3. The open-source icestorm docs describe `SB_LVDS_INPUT` only for bank 3 of older iCE40 parts, and the UP5K has no bank 3.

So **Path A (external comparator) is the default.** Path B is an optional experiment once version 1 works.

### Path A: external comparator (default)

The wiring is drawn in [upduino-am-radio-wiring.pdf](upduino-am-radio-wiring.pdf): schematic, build steps, parts, and the UPduino header map.

**Comparator: TI TLV3501** (4.5 ns, 2.7–5.5 V supply, rail-to-rail I/O, push-pull output). Use the SOIC-8 version on a SOIC-to-DIP adapter, powered from the UPduino's 3.3 V pin. The TLV3601 (2.5 ns) is an acceptable substitute. Tie the shutdown pin to its enabled level according to the datasheet pin table. Decouple V+ with 100 nF and 1 µF right at the chip. The TLV3501 has a little internal hysteresis. That's fine, because the antenna noise dithers past it.

**Wiring:**

- **+IN node (the signal):** antenna → 100 nF → 1 kΩ → +IN. Bias +IN to about 1.65 V with 10 kΩ to 3.3 V and 10 kΩ to GND. Clamp +IN to both rails with Schottky diodes (BAT54S, or two BAT85) to protect against static.
- **−IN node (the self-adjusting threshold):** FPGA `fb_out` → 10 kΩ → −IN, with 220 pF (C0G) from −IN to GND, for a time constant of about 2.2 µs. The FPGA drives `fb_out` with the most recent comparator bit, not inverted. −IN then slowly follows the average of +IN, which keeps the comparator sitting at its switching point, while RF noise on the signal dithers the 1-bit samples. This is the scheme used by the 1bitSDR project (section 15).
- **Comparator OUT** → FPGA `comp_in`. Keep this wire under 5 cm and route it away from +IN.
- **Self-test injection:** FPGA `test_tx` → 100 kΩ → +IN. This connection is wired only. Never connect an antenna to `test_tx`.
- **Audio (optional, the PC app plays the audio):** FPGA `audio_out` → 1 kΩ → node, with 22 nF from the node to GND (about a 7.2 kHz low-pass). Then a 10 µF series capacitor → powered speaker input (tip). Speaker sleeve → GND.
- **Buttons (optional, the PC app tunes):** `btn_up` and `btn_down` are momentary switches to GND, using internal pull-ups. A jumper from `test_en_n` to GND turns on the test transmitter.
- **Antenna:** 10–20 m of insulated wire, mounted as high as practical and away from LED bulbs and switching power supplies. Run a few meters of wire along the floor from board GND as a counterpoise. Disconnect the antenna during thunderstorms.

### Path B: on-chip differential comparator (optional, after version 1)

Path B uses the same passives, but +IN and −IN go to an FPGA differential pair and the TLV3501 is removed. Before trying it:

1. Find a valid pair from Lattice's iCE40UP5K pinout spreadsheet: same pair number with `a`/`b` suffixes, same bank, and both pins on a UPduino header.
2. Confirm that Radiant offers a differential input `IO_TYPE` for that pair on the iCE40UP5K (look in the Device Constraint Editor), and that Map and PAR complete with it set in the `.pdc`.
3. Make the front-end selectable with a top-level parameter `FRONTEND = "EXT"` or `"DIFF"`.

If the tools reject it, write down why in the README and stop. Don't work around the tools.

### Optional upgrades (document them, don't build them in version 1)

- **Tuned input:** an AM ferrite loopstick (about 240 µH) with a variable capacitor between the antenna and +IN. About 63 pF resonates at 1290 kHz. It boosts the wanted station and rejects others.
- **RF preamp:** a single-transistor or op-amp RF preamp, if sensitivity is too low.

### Bill of materials

| Qty | Part | Purpose |
|---|---|---|
| 1 | TLV3501 (SOIC-8) + SOIC-8-to-DIP adapter | 1-bit sampler (TLV3601 also works) |
| 1 | BAT54S on a SOT-23 adapter, or 2× BAT85 (through-hole) | Input clamp |
| 4 | 10 kΩ | Bias ×2, feedback ×1, spare |
| 2 | 1 kΩ | Input series, audio filter |
| 1 | 100 kΩ | Test-signal injection |
| 1 | 220 pF C0G ceramic | Feedback integrator |
| 1 | 22 nF | Audio filter |
| 2 | 100 nF | Antenna coupling, decoupling |
| 1 | 1 µF | Decoupling |
| 1 | 10 µF | Audio DC block |
| 2 | Momentary push buttons | Tune up/down |
| — | Breadboard, jumper wires, 10–20 m wire, powered PC speaker (or a PAM8403/LM386 amp module) | |

## 7. Pin map (`constraints/upduino3.pdc`)

These are proposed pins. Verify them against the pinout, and change one only if it isn't available. Record any change in the README.

| Signal | UPduino label (package pin) | Dir | Notes |
|---|---|---|---|
| `clk_12m` | gpio_20 (20) | in | Needs R16 shorted |
| `comp_in` | gpio_21 (21) | in | Sampled in the I/O-cell flip-flop |
| `fb_out` | gpio_19 (19) | out | Registered in the I/O cell |
| `audio_out` | gpio_18 (18) | out | Sigma-delta DAC |
| `test_tx` | gpio_13 (13) | out | Self-test carrier |
| `btn_up` | gpio_23 (23) | in | Pull-up |
| `btn_down` | gpio_25 (25) | in | Pull-up |
| `test_en_n` | gpio_26 (26) | in | Pull-up. Jumper to GND turns it on (optional: the PC app can turn the test transmitter on) |
| `pc_tx` | 14 (on-board trace) | out | Serial to the PC (FT232H RXD), 3 Mbaud 8N1 |
| `pc_rx` | 15 (on-board trace) | in | Serial from the PC (FT232H TXD) |
| `led_g` / `led_b` / `led_r` | 39 / 40 / 41 | out | Through the `RGB` primitive (RGB0/1/2) |

Radiant splits constraints into two files:

- **`constraints/upduino3.pdc`** (physical): pin locations, I/O standard and pull-ups. For example:
  ```
  ldc_set_location -site {23} [get_ports btn_up]
  ldc_set_port -iobuf {IO_TYPE=LVCMOS33 PULLMODE=100K} [get_ports btn_up]
  ```
  Set `IO_TYPE=LVCMOS33` on every user pin and `PULLMODE=100K` (Radiant's name for the iCE40UP weak pull-up) on `btn_up`, `btn_down` and `test_en_n`.
- **`constraints/upduino3.sdc`** (timing): `create_clock -name clk_12m -period 83.333 [get_ports clk_12m]`. Check in the timing report that Radiant derived the 48 MHz PLL output clock from it. If it didn't, add an explicit 48 MHz constraint (period 20.833 ns) on the PLL output.

## 8. Architecture

Everything runs in one 48 MHz clock domain. Slower stages use clock-enable strobes. Do not create derived clocks.

| # | Block | Input | Output | Rate |
|---|---|---|---|---|
| 1 | `frontend` | Comparator pin | `bit` (1 b), drives `fb_out` | 48 MHz |
| 2 | `nco` | Tuning word (32 b) | sin, cos (8 b signed) | 48 MHz |
| 3 | `mixer` | bit, sin, cos | I, Q (8 b signed) | 48 MHz |
| 4 | `cic_decim` ×2 | I or Q | 16 b + strobe | 23,437.5 Hz |
| 5 | `fir_lp` ×2 (optional) | 16 b | 16 b | 23,437.5 Hz |
| 6 | `cordic_mag` | I, Q | Magnitude (16 b) | 23,437.5 Hz |
| 7 | `dc_agc` | Magnitude | Audio (16 b signed) + carrier level | 23,437.5 Hz |
| 8 | `sd_dac` | Audio | 1-bit pin (optional speaker) | 48 MHz |
| 9 | `pc_link` (`uart_tx`, `uart_rx`) | Audio, carrier level, density, tuning | Serial frames to the PC; commands from the PC | 3 Mbaud |
| — | `tuner` | Buttons | Tuning word | — |
| — | `led_meter` | Carrier level, bit density, test enable | RGB | — |
| — | `test_tx` | Tuning word, `test_en_n` | `test_tx` pin | 48 MHz |

## 9. Module specifications

**`pll_48m.sv`**
- Wraps the Radiant `PLL_B` primitive with `FEEDBACK_PATH("SIMPLE")`, `DIVR("0")`, `DIVF("63")`, `DIVQ("4")`, `FILTER_RANGE("1")`, `PLLOUT_SELECT_PORTA("GENCLK")` and `FREQUENCY_PIN_REFERENCECLK("12.0")`. Note that the primitive's default for `PLLOUT_SELECT_PORTA` is `"SHIFTREG_0deg"`, which is wrong here.
- Wire `FEEDBACK` to `INTFBOUT`, as Radiant's own PLL IP does in SIMPLE mode (`<radiant>/ip/iCE40UP/pll/rtl/lscc_pll.v`). Tie `RESET_N` high and `BYPASS`, `LATCH`, `SCLK`, `SDI` and `DYNAMICDELAY7..0` low.
- The reference clock comes from the `clk_12m` input on gpio_20. Take `clk` from `OUTGLOBAL`.
- Outputs `clk` (48 MHz) and `locked` (from `LOCK`).
- **Fallback if placement fails:** the human runs a jumper wire from the 12 MHz header pin to gpio_35, the PLL's dedicated input pin, and you feed `PLL_B` from that pin instead. Document both options.

**`reset_gen.sv`**
- Holds `rst` high until `locked` goes high, then for about 2^16 more cycles.

**`frontend.sv`**
- **Sampling:** an `IFD1P3AZ` input register on `comp_in` (`D` wired straight to the top-level port, `CK = clk`, `SP = 1`), so sampling happens in the I/O-cell flip-flop with the lowest jitter. Add one more fabric register after it.
- **Feedback:** `fb_out` goes through an `OFD1P3AZ` output register (`Q` wired straight to the top-level port) and drives the sampled bit.
- **Parameter `FB_INVERT`** (default 0), in case the comparator inputs are wired the other way round.
- **Bit-density monitor:** count the ones over 2^16 samples and output `density` (8 b) for the LED meter. A healthy front-end sits around 40–60%.
- Check in the Map report that both registers were placed in the I/O cells, not in the fabric.
- For Path B, parameter `FRONTEND` selects the differential input. Its `IO_TYPE` is set in the `.pdc`.

**`nco.sv`**
- 32-bit phase accumulator: `phase <= phase + tw` on every clock.
- 256-entry × 8-bit signed sine ROM (`rom/sin256.hex`, generated by `scripts/gen_sincos.py`) with symmetric values of ±127.
- Cosine reads the same ROM at index + 64. The index is `phase[31:24]`. Register the outputs.
- **Tuning word:** `tw = round(f_hz × 2^32 / 48e6)`. 1290 kHz gives **115427246**, and one 10 kHz step is **894785**.

**`mixer.sv`**
- The input bit b represents +1 (b=1) or −1 (b=0). So `I = b ? cos : -cos` and `Q = b ? -sin : sin`. No multipliers are needed. Register the outputs.

**`cic_decim.sv`**
- N = 3 stages, R = 2048, M = 1, 8-bit input. The internal width is 8 + 3·11 = **41 bits** and the DC gain is R^N = 2^33.
- Output 16 bits from the top bits, with rounding.
- Integrators run at 48 MHz and combs run on the decimation strobe. Two's-complement wraparound in the integrators is intentional. Document that in a comment.
- If the 41-bit adders miss 48 MHz timing, pipeline the integrators (split the carry) instead of lowering the clock. Report fmax.

**`fir_lp.sv`** (milestone 5, optional)
- 63-tap symmetric low-pass at fs = 23,437.5 Hz. Passband at most 4 kHz, stopband from 6 kHz, target −40 dB. Apply it to I and Q before the detector.
- Add CIC droop compensation if it's easy.
- Generate coefficients with `scripts/gen_fir.py` (scipy `firwin` or `remez`) into a Q1.15 hex file.
- Run it sequentially on one DSP block. Synplify Pro maps a registered `*` onto a `MAC16`; check the Map report, and instantiate `MAC16` directly if it doesn't. There are 2048 clocks per output sample, so 2 × 63 taps fits easily. Keep the sample history in EBR.

**`cordic_mag.sv`**
- Vectoring-mode CORDIC, iterative: about 16 iterations at one per clock, started by the decimation strobe.
- The output is magnitude × K (K ≈ 1.6468). The AGC absorbs K, so you don't need to correct it.
- Don't use the alpha-max-beta-min shortcut. The crystal's ppm error leaves a carrier offset of tens of Hz, so the I/Q vector rotates. The approximation error would then show up as an audible buzz.

**`dc_agc.sv`**
- **Carrier level:** `avg <= avg + ((mag - avg) >>> 10)`, about a 3.6 Hz corner at 23,437.5 Hz.
- **Audio:** `a = mag - avg`.
- **AGC:** normalize by `avg` with a leading-one detector and an arithmetic shift (6 dB steps). Optionally add a fine gain stage on a `MAC16`.
- Saturate the output to 16-bit signed. Also output `carrier_level` for the LED meter.

**`sd_dac.sv`**
- First-order sigma-delta at 48 MHz from 16-bit signed audio, converted to offset binary internally.
- Drive the pin through an `OFD1P3AZ` output register. A second-order version is optional.

**`tuner.sv` + `debounce.sv`**
- **Debounce:** 20 ms, about 960,000 cycles (a 20-bit counter).
- **Channel index n:** 0 = 530 kHz through 117 = 1700 kHz. The default is **n = 76 (1290 kHz)**, set by parameter `DEFAULT_KHZ = 1290`.
- **Tuning word:** `tw = TW_530K + n × STEP_10K`, with TW_530K = 47423597 and STEP_10K = 894785. The worst-case error is under 20 Hz, which doesn't matter for envelope detection.
- **Hold to repeat:** after 500 ms held, repeat at 5 steps/s. Wrap around at the band edges.

**`led_meter.sv`**
- **Green:** brightness follows log2(`carrier_level`), via PWM into the `RGB` primitive's `RGBnPWM` inputs. Flash briefly on each tuning step.
- **Red:** on when bit density is outside 25–75% (the front-end bias is wrong) or when the audio clips.
- **Blue:** on while the test transmitter is enabled.

**`test_tx.sv`**
- When `test_en_n` is low, run a separate 32-bit accumulator at the current `tw` and output its MSB, a square-wave carrier at the tuned frequency. Gate it on and off with a 1 kHz square wave (24,000-cycle half period). The result is a 100%-modulated AM test signal.
- Use a registered output and drive it low when disabled.
- **Purpose:** check the whole receiver end to end without needing a real station.

**`top.sv`**
- Connects everything.
- Parameters: `DEFAULT_KHZ`, `FRONTEND`, `USE_FIR`, `FB_INVERT`, `MILESTONE`.

## 10. Simulation and verification (before any hardware step)

**Unit testbenches** (`sim/tb_*.sv`) run in Questa (`vsim -c`). Each one checks itself, using SVA and immediate assertions where they help, and prints `RESULT: PASS` or `RESULT: FAIL` as its last line. The Makefile searches the Questa transcript and fails the target on `RESULT: FAIL`, on any `$error`/`$fatal`, or if the result line is missing.

| Module | Pass condition |
|---|---|
| `nco` | Measured output frequency within 1 Hz of 1290 kHz |
| `cic_decim` | DC gain = 2^33 before output scaling; correct impulse-response length; no overflow at full-scale input |
| `cordic_mag` | Error under 0.5% across angles and magnitudes |
| `sd_dac` | Average output density matches the input over 2^16 cycles |
| `tuner` | Default is 1290 kHz; each button press steps 10 kHz; wraps at the band edges |

**End-to-end testbench `tb_radio.sv`.** Compile it with the iCE40UP simulation models (section 4). Model the comparator in the testbench, where real math is allowed:
- `v_plus = 1.65 + A·(1 + 0.5·sin(2π·1 kHz·t))·cos(2π·1290 kHz·t) + noise`
- `v_minus` integrates `fb_out` with τ = 2.2 µs
- `comp = v_plus > v_minus`

Simulate at least 60 ms and write the decimated audio to `sim/out/audio.csv`.

**`sim/analyze.py`** runs an FFT on the audio:
- **Pass:** the strongest tone is 1 kHz ± 20 Hz with SNR of at least 20 dB.
- **Adjacent-channel test:** add a second station at 1300 kHz with equal amplitude and report how much it is rejected. Expect poor rejection without the FIR and better rejection with it.

**Optional timing simulation:** Radiant can export a post-route netlist and SDF for Questa. Run a short timing simulation of the M2 build if setup or hold margins in the timing report look thin.

## 11. Milestones

Stop after each hardware milestone. Tell the human exactly what to wire, and what they should see or hear.

| M | What you build | What the human checks |
|---|---|---|
| 0 | Toolchain, PLL, heartbeat: green LED blinks at 1 Hz from the 48 MHz clock | Steady 1 Hz blink, which proves the PLL and the R16 jumper |
| 1 | Audio path: 1 kHz test tone streamed to the PC app (and through `sd_dac`) | Clean beep from the PC app |
| 2 | Full receiver plus `test_tx` loopback (comparator wired, no antenna yet) | 1 kHz beep with the TEST_EN jumper fitted; red LED off (bias OK) |
| 3 | Antenna connected, default 1290 kHz | WHIO audio; green LED brightens on the carrier. If it's silent, try 700 kHz (WLW Cincinnati, a strong signal) |
| 4 | Tuning from the PC app (buttons optional) | Step through 980 (WONE), 1290 (WHIO) and 1410 (WING) |
| 5 (optional) | FIR channel filter and AGC tuning | Less bleed from neighboring stations |
| 6 (optional) | Path B on-chip comparator experiment | Same results as M2–M3, without the TLV3501 |

After each milestone, report:
- LUT, FF, EBR and DSP usage, from the Radiant Map report.
- fmax for `clk` from the Radiant timing report (`.twr`) at the worst-case corner. It must be at least 48 MHz with margin; aim for 55 MHz or more.
- Test results.

Select milestone builds with the `MILESTONE` parameter, not with copies of the RTL.

## 12. Repository layout

```
upduino-am-radio/
├─ rtl/          am_radio_pkg.sv top.sv pll_48m.sv reset_gen.sv frontend.sv
│                nco.sv mixer.sv cic_decim.sv fir_lp.sv cordic_mag.sv dc_agc.sv
│                sd_dac.sv tuner.sv debounce.sv led_meter.sv test_tx.sv
├─ rom/          sin256.hex fir63.hex
├─ constraints/  upduino3.pdc (pins, I/O types, pull-ups)  upduino3.sdc (clocks)
├─ sim/          tb_*.sv  tb_radio.sv  analyze.py  out/
│                (Questa libraries go in sim/work and sim/lib; both generated)
├─ scripts/      gen_sincos.py gen_fir.py tuning.py   (tuning.py prints tw for any kHz)
│                build.tcl (Radiant project and run)  upduino3.xcf (Radiant Programmer setup)
├─ build/        (generated: Radiant project, reports, bitstream)
├─ Makefile      lint, sim, sim-radio, synth, pnr, bit, prog, report, clean
│                variables: MILESTONE=0..6, FREQ_KHZ=1290, RADIANT=C:/lscc/radiant/2025.2.1
└─ README.md
```

## 13. What the README for the human must cover

- Wiring for Path A as a diagram (ASCII or Mermaid) and as a table, plus the BOM.
- The R16 jumper step, with the silkscreen bug called out.
- Install steps for Lattice Radiant (with Synplify Pro, Questa and Radiant Programmer), how to get and install the free license, and GNU Make and Python on Windows.
- The Radiant Programmer settings for the UPduino, and the exact `make` commands for each milestone. Also how to open the generated project in the Radiant GUI.
- What to expect at each milestone.
- A troubleshooting table:

| Symptom | Check |
|---|---|
| Radiant Programmer can't find the board | USB cable and port; cable set to HW-USBN-2B (FTDI), port FTUSB-0; a Zadig WinUSB driver blocks it (revert it in Device Manager) |
| LED doesn't blink at exactly 1 Hz | R16 not shorted, or wrong clock pin |
| Red LED on | Front-end bias: about 1.65 V on +IN, feedback wiring, `FB_INVERT` |
| Test tone works but no stations | Antenna too short or indoors; try a different time of day; try 700 kHz (WLW); add the tuned loop |
| Buzz or whine | Shorten the comparator wires; separate `fb_out` from +IN; move away from LED bulbs and switching supplies; run the laptop on battery |
| Distorted audio | Lower the AGC target |

- Safety: never connect anything to mains, and disconnect long antennas during thunderstorms.

## 14. Precomputed reference numbers (re-check them with the tools)

| Item | Value |
|---|---|
| PLL 12 → 48 MHz | `PLL_B`: DIVR 0, DIVF 63, DIVQ 4, FILTER_RANGE 1, PLLOUT_SELECT_PORTA GENCLK (VCO 768 MHz) |
| Tuning word formula | round(f × 2^32 / 48,000,000) |
| 530 kHz | 47423597 |
| 700 kHz (WLW Cincinnati) | 62634940 |
| 980 kHz (WONE Dayton) | 87688916 |
| **1290 kHz (WHIO Dayton, default)** | **115427246** |
| 1410 kHz (WING Dayton) | 126164664 |
| 1700 kHz | 152113425 |
| 10 kHz step | 894785 |
| CIC | N=3, R=2048, 41-bit registers, output rate 23,437.5 Hz |
| Feedback RC | 10 kΩ × 220 pF = 2.2 µs |
| Audio RC | 1 kΩ × 22 nF ≈ 7.2 kHz corner |
| DC-block corner | about 3.6 Hz (shift 10 at 23,437.5 Hz) |
| Test-tone gate | 24,000 cycles per half period = 1 kHz |

## 15. Sources to consult

- Lattice Radiant software: https://www.latticesemi.com/LatticeRadiant. The installed help, including the Tcl Command Reference Guide, is under `<radiant>/docs`.
- Radiant iCE40UP primitive port lists: `<radiant>/cae_library/synthesis/verilog/iCE40UP.v`. Behavioral models: `<radiant>/cae_library/simulation/verilog/iCE40UP/`. Radiant's PLL IP, a working `PLL_B` example: `<radiant>/ip/iCE40UP/pll/rtl/lscc_pll.v`.
- Synplify Pro for Lattice manuals (user guide, HDL reference, attribute reference): `<radiant>/synpbase/doc/`
- QuestaSim manuals: `<radiant>/questasim/docs/`
- UPduino 3.0 pinout and specs: https://upduino.readthedocs.io/en/latest/features/specs.html
- UPduino overview (R16 oscillator jumper): https://upduino.readthedocs.io/
- Xark's UPduino 3.0 notes: https://hackaday.io/page/8864-upduino-30-third-time-appears-to-be-the-charm
- 1bitSDR reference architecture (Apache-2.0): https://github.com/alberto-grl/1bitSDR and https://hackaday.io/project/170916-fpga-3-r-1-c-mw-and-sw-sdr-receiver
- Lattice Simple Sigma-Delta ADC reference design: https://www.latticesemi.com/products/designsoftwareandip/intellectualproperty/referencedesigns/referencedesign03/simplesigmadeltaadc
- Lattice FAQs on iCE40 differential inputs: https://www.latticesemi.com/support/answerdatabase/6/1/6/6161 and https://www.latticesemi.com/support/answerdatabase/5/5/1/5518
- iCE40 UltraPlus datasheet (FPGA-DS-02008): https://pages.hmc.edu/brake/class/e155/fa23/assets/doc/FPGA-DS-02008-2-0-iCE40-UltraPlus-Family-Data-Sheet.pdf
- iCE40 UltraPlus documents, including the iCE40UP5K pinout spreadsheet: https://www.latticesemi.com/Products/FPGAandCPLD/iCE40UltraPlus
- Project IceStorm I/O tile notes (LVDS input): https://sources.debian.org/data/main/f/fpga-icestorm/0~20160913git266e758-3/docs/io_tile.html
- TI TLV3501: https://www.ti.com/product/TLV3501
- WHIO 1290 kHz: https://en.wikipedia.org/wiki/WHIO_(AM)
- Dayton-area AM stations: https://en.wikipedia.com/wiki/Media_in_Dayton,_Ohio
