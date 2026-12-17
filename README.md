# UPduino 3.0 one-bit AM radio

An AM broadcast receiver (530–1700 kHz) built in an iCE40UP5K FPGA on a UPduino 3.0. A fast
comparator turns the antenna signal into a 1-bit stream sampled at 48 MHz, and the FPGA does
all the radio processing after that: tuning (NCO and mixer), filtering and decimation (CIC),
AM detection (CORDIC envelope), volume levelling (AGC) and audio output (sigma-delta DAC).
It powers up on **WHIO 1290 kHz** (Dayton, Ohio).

**No speaker needed:** the FPGA streams the audio to a small Python app on the PC over the
UPduino's own USB cable, and the app sends tuning commands back the same way. The only thing
to build on the breadboard is the comparator front end. Wiring:
[instructions/upduino-am-radio-wiring.pdf](instructions/upduino-am-radio-wiring.pdf).

The design is SystemVerilog, built with **Lattice Radiant** (Synplify Pro synthesis) and
simulated with **Questa**. The full specification is
[instructions/upduino-am-radio-build-prompt.md](instructions/upduino-am-radio-build-prompt.md).
How each part of the design works, from the math to Synplify's RTL and technology views:
[instructions/upduino-am-radio-design-manual.pdf](instructions/upduino-am-radio-design-manual.pdf).

## Status

| Milestone | What it adds | State |
|---|---|---|
| M0 | PLL 12 → 48 MHz, 1 Hz heartbeat on the green LED, PC link echo test | built; board check pending |
| M1 | 1 kHz test tone streamed to the PC app | folded into M2 (`radio.py --test`) |
| M2 | Full receiver + built-in test transmitter (loopback) | built and simulated; needs a working comparator |
| M3 | Antenna, listen to 1290 kHz | not started |
| M4 | Tuning from the PC app (buttons optional) | not started |
| M5 | FIR channel filter, AGC tuning (optional) | not started |
| M6 | On-chip comparator experiment (optional) | not started |

## 1. Prepare the board

1. **Short jumper R16** (the OSC jumper, a solder bridge across the R16 pads). This connects
   the UPduino's 12 MHz oscillator to FPGA pin gpio_20, which the design uses as its clock.
   Without it nothing runs. Leave the qSPI jumpers **open**: qSPI also uses gpio_20.
   (Designs that run from the chip's internal oscillator don't need R16, but that oscillator
   is only ±10 % accurate: fine for a blinking LED, far too poor to tune a station.)
2. **Silkscreen bug:** on the UPduino 3.0 the header labels for **GND** and **12M** (positions
   41 and 42) are swapped on the silkscreen. The online pinout is correct:
   https://upduino.readthedocs.io/en/latest/features/specs.html
3. Plug the board into USB. That's all M0 needs; no other wiring yet.

## 2. Software

1. **Lattice Radiant 2025.2** (or newer) from https://www.latticesemi.com/LatticeRadiant.
   In the installer, keep **Synplify Pro**, **QuestaSim Lattice OEM**, **Programmer** and the
   **FTDI USB cable drivers** selected.
2. **License:** request the free Radiant license from the Lattice website (it is tied to
   your PC's network adapter address) and save it as `C:\lscc\radiant\<version>\license\license.dat`.
   Set the environment variable `LM_LICENSE_FILE` to that file. The simulation scripts also set
   `SALT_LICENSE_SERVER`, which Questa 2025 uses, to the same file.
3. **GNU Make** for Windows (for example `winget install ezwinports.make`) and **Python 3**.
4. The Makefile expects Radiant at `C:/lscc/radiant/2025.2.1`. For another location, pass it:
   `make bit RADIANT=C:/lscc/radiant/2026.1`.

No Zadig or WinUSB driver is needed: Radiant Programmer uses the normal FTDI driver.

## 3. Build, simulate, program

Run these from the project folder in PowerShell (or cmd, or Git Bash):

| Command | What it does |
|---|---|
| `make bit MILESTONE=0` | Synthesize, place and route, and make the bitstream for milestone 0. Prints resource use and fmax, and copies the bitstream to `build/am_radio.bin` |
| `make prog` | Program `build/am_radio.bin` into the board's flash (takes about 5 s). The FPGA restarts with the new design |
| `make sim` | Run every unit testbench in Questa (each prints PASS or FAIL) |
| `make lint` | Compile all RTL with Questa's lint checks |
| `python scripts/link_test.py` | Check the USB serial link to the FPGA (M0 build echoes bytes back) |
| `python scripts/ftdi_reset.py` | Put the USB chip back in serial mode (`make prog` does this for you) |
| `make bit MILESTONE=99` then `python scripts/pin_diag.py` | Diagnostic: checks the 12 MHz clock, the PLL and the USB link pins one by one |
| `make report MILESTONE=0` | Print the resource and timing summary again |
| `make clean` | Delete everything generated |

Options: `FREQ_KHZ=700` sets the power-on station (milestones 2–4), `FB_INVERT=1` flips the
comparator feedback if the comparator inputs are wired the other way round.

Each build is a normal Radiant project: open `build/m0/am_radio.rdf` in the Radiant GUI to
look at timing paths, placement, or the reports.

## 4. Listening on the PC

1. `make bit MILESTONE=3` (add `USE_HSOSC=1` if jumper R16 is not bridged: the board then runs
   from its internal oscillator, and the app corrects the tuning for it), then `make prog`.
2. `python scripts/radio.py --probe` checks the comparator wiring and says what is wrong if
   it is not working.
3. `python scripts/radio.py` (or `python scripts/radio.py 700` for another station) plays the
   radio through the PC's speakers. Keys: Up/Down tune 10 kHz, `f` type a frequency, `t` test
   tone on/off, `+`/`-` volume, `q` quit. `--test` starts with the built-in 1 kHz test
   transmitter on, which needs no antenna. Needs `pip install sounddevice pyserial numpy`.

Close the app before running `make prog`: they cannot share the USB port.

## 5. What to expect at each milestone

**M0, heartbeat and link.** `make bit MILESTONE=0`, then `make prog`. The RGB LED blinks
**green**, on for 0.5 s and off for 0.5 s (exactly 1 Hz). To check the rate, count blinks
against a clock for 60 seconds: you should count 60. Then run `python scripts/link_test.py`:
it should print `LINK OK`, and the LED flashes blue while it runs.
- Exactly 1 Hz proves the 12 MHz oscillator (jumper R16) and the PLL work.
- No blink at all: R16 is not shorted, or the PLL never locked. `make bit MILESTONE=99`,
  `make prog`, `python scripts/pin_diag.py` tells which.
- If the blink is not green, your board's LED colour order differs: see the pin map below.

## 6. Pin map

| Signal | UPduino pin | Direction | Notes |
|---|---|---|---|
| `clk_12m` | gpio_20 | in | 12 MHz oscillator, needs R16 shorted |
| `comp_in` | gpio_21 | in | Comparator output (M2 on) |
| `fb_out` | gpio_19 | out | Comparator threshold feedback (M2 on) |
| `audio_out` | gpio_18 | out | Sigma-delta audio for an optional speaker |
| `test_tx` | gpio_13 | out | Built-in test transmitter (M2 on) |
| `btn_up` | gpio_23 | in | Button to GND, internal pull-up (optional) |
| `btn_down` | gpio_25 | in | Button to GND, internal pull-up (optional) |
| `test_en_n` | gpio_26 | in | Jumper to GND turns the test transmitter on (optional) |
| `pc_tx` | pin 14 | out | Serial to the PC, on the board (no wire) |
| `pc_rx` | pin 15 | in | Serial from the PC, on the board (no wire) |
| `led_r` / `led_g` / `led_b` | 39 / 40 / 41 | out | RGB LED (see the note below) |

**LED colour order:** the UPduino documentation gives green on 39, blue on 40 and red on 41,
but a board has been observed with red on 39, green on 40 and blue on 41, and this build uses
that order. If your M0 blink is not green, swap the `RGB0PWM`/`RGB1PWM`/`RGB2PWM` signals in
`rtl/top.sv`.

**The PC link uses configuration-flash pins.** Pins 14 and 15 are wired on the board to the
FT232H USB chip, and after configuration the FPGA uses them as a 3 Mbaud serial link. Pin 16
(flash chip select) and pin 17 are never driven, and the PC software opens the port with DTR
off, so the flash stays deselected. gpio_35 (PLL input) is deliberately left unused.

## 7. Parts list (for M2 onward)

The full schematic, build steps and header map are in
[instructions/upduino-am-radio-wiring.pdf](instructions/upduino-am-radio-wiring.pdf).
The speaker parts, buttons and test jumper below are optional now that the PC app plays the
audio and tunes the radio.

| Qty | Part | Purpose |
|---|---|---|
| 1 | TI TLV3501 (SOIC-8) + SOIC-8-to-DIP adapter | 1-bit sampler (a TLV3601 also works) |
| 1 | BAT54S on a SOT-23 adapter, or 2× BAT85 (through-hole) | Input protection clamp |
| 4 | 10 kΩ resistor | Bias ×2, feedback ×1, spare |
| 2 | 1 kΩ resistor | Input series, audio filter |
| 1 | 100 kΩ resistor | Test-signal injection |
| 1 | 220 pF C0G ceramic capacitor | Feedback integrator |
| 1 | 22 nF capacitor | Audio filter |
| 2 | 100 nF capacitor | Antenna coupling, decoupling |
| 1 | 1 µF capacitor | Decoupling |
| 1 | 10 µF capacitor | Audio DC block |
| 2 | Momentary push buttons | Tune up / down |
| — | Breadboard, jumper wires, 10–20 m of insulated wire for the antenna, a powered PC speaker (or a PAM8403 / LM386 amplifier module) | |

M1 needs no parts at all: the test tone plays through the PC app.

## 8. Troubleshooting

| Symptom | Check |
|---|---|
| `make prog`: "FTDI Port is busy" or "Failed Synchronize MPSSEInterface" | Another program has the board's USB serial port (COM) open: the radio app, a serial terminal, or the Radiant Programmer window. Close it. `make prog` retries these errors 3 times by itself |
| `make prog`: "Failed to Open FTDI USB port" every time | USB cable and port. The Radiant FTDI driver must be installed. If a Zadig/WinUSB driver was ever installed on the board, revert it in Device Manager |
| LED doesn't blink at exactly 1 Hz | R16 not shorted, or wrong clock pin |
| `link_test.py` says LINK ERRORS, or a COM-port write hangs | Run `python scripts/ftdi_reset.py` (Radiant Programmer leaves the USB chip in its programming mode), then try again. No clock (R16) also gives this |
| `make sim`: "Unable to checkout a license" | `SALT_LICENSE_SERVER` / `LM_LICENSE_FILE` must point at the Radiant license file |

## 9. Safety

Never connect anything in this project to mains power. Disconnect long outdoor antennas during
thunderstorms.

## Repository layout

```
rtl/          SystemVerilog design (files.f lists the files in compile order)
rom/          ROM contents (sin256.hex, generated by scripts/gen_sincos.py)
constraints/  upduino3.pdc (pins, I/O standards, pull-ups), upduino3.sdc (clocks)
sim/          Questa testbenches (tb_*.sv); logs in sim/out/
scripts/      build.tcl (Radiant), upduino3.xcf (programmer setup), report.py, program.py,
              run_sim.py, link_test.py, ftdi_reset.py, pin_diag.py,
              tuning.py (tuning word for any frequency), gen_sincos.py
instructions/ the build specification and the wiring PDF
build/        generated Radiant projects and bitstreams
```
