# Single-bit SDR: an AM radio in a small FPGA

A software-defined AM broadcast receiver (530–1700 kHz) built on a **UPduino 3.0**
(Lattice iCE40UP5K). A single fast comparator turns the antenna signal into **one bit**, sampled
48 million times a second; the FPGA does everything else: tuning, filtering, decimation and AM
detection. The audio streams to the PC over the board's own USB cable, so the only circuit on the
breadboard is the comparator.

![The receiver on the breadboard: a UPduino 3.0 and a TLV3501 comparator on a SOIC adapter](docs/images/board.jpg)

![Signal chain: antenna, comparator, then inside the FPGA a 1-bit front end, NCO and mixer, two CIC decimators, a CORDIC envelope detector, DC removal and AGC, and a 3 Mbaud link to the PC app](docs/images/signal-chain.png)

- **One bit in, audio out.** With the antenna noise as dither, the comparator's sign carries the
  radio signal on average, and decimating by 2048 recovers it.
- **A classic digital down-converter, in about 2,300 LUTs:** NCO and quadrature mixer, 3-stage
  CIC decimators, a CORDIC magnitude, DC removal and AGC. No multipliers and no DSP blocks.
- **SystemVerilog, Lattice Radiant (Synplify Pro), Questa.** Every block has a self-checking
  testbench, and the whole chain is verified end to end in simulation.
- **Tunes from the PC.** A small Python app plays the audio, tunes the radio, and measures the
  board's clock against the USB chip's crystal, so tuning stays accurate even on the FPGA's internal
  oscillator.

## How it works

The station's carrier is mixed down to 0 Hz by multiplying the bit stream by a complex
exponential from the NCO. A one-bit sample times a sine is just "the sine or its negative", so the
mixer needs no multiplier. The CIC filters then keep a narrow band around 0 Hz and reduce the rate
from 48 MHz to 23.4 kHz.

![Spectra from simulation: the 1290 kHz carrier in the comparator's bit stream, and the same carrier at 0 Hz after the mixer](docs/images/spectrum.png)

The whole design, block by block, is explained in the
**[design manual (PDF, 70 pages)](instructions/upduino-am-radio-design-manual.pdf)**. It starts
with receiver architectures (superheterodyne, direct conversion, direct sampling) and the math of
one-bit sampling. Then, for every block, it covers the SystemVerilog, what Synplify Pro made of it,
and the simulation results. For example, this is Synplify's RTL view of the mixer at a 3-bit
teaching size. It built `-cos` as an inverter plus an adder, and noticed that bit 0 of `±x` never
depends on the sign:

![Synplify Pro RTL view of the mixer: inverters, +1 adders, 2:1 multiplexers and output registers](docs/images/synplify-rtl-mixer.png)

## Results

| | |
|---|---|
| Reception | on a wire antenna: WLW (700 kHz) readable with difficulty, about R2 S2; WING (1410 kHz) and WHIO (1290 kHz) barely perceptible, R1 S1; WONE (980 kHz) and WIZE (1340 kHz) not heard |
| Simulation | a 1290 kHz AM signal in noise decodes to a 1 kHz tone at 22 dB SNR |
| PC link | 3 Mbaud, 0 dropped or corrupted frames in testing |
| FPGA | 2270 LUTs (43 %), 1341 flip-flops, 1 block RAM, 0 DSP blocks; meets 48 MHz at 100 °C |

**Limitations, honestly:** sensitivity is modest, and as in any one-bit receiver a strong signal
suppresses weaker ones nearby. There is no channel filter beyond the CIC yet, so adjacent stations
bleed through. On the internal oscillator, tuning is accurate to a few hundred hertz, fine for AM
but not for SSB.

## Hardware

![The comparator front end](docs/images/wiring.png)

About a dozen parts around a TI TLV3501 comparator. The full schematic, build steps, parts
list and header map are in
**[the wiring PDF](instructions/upduino-am-radio-wiring.pdf)**. For more signal, an optional
add-on puts a tuned ferrite loopstick and a two-transistor preamp in front of it:
**[the front-end PDF](instructions/upduino-am-radio-frontend.pdf)** (schematic, parts, DC checks
and how to tune it with the band scan).

| Qty | Part | Purpose |
|---|---|---|
| 1 | TI TLV3501 (SOIC-8) + SOIC-8-to-DIP adapter | the 1-bit sampler (a TLV3601 also works) |
| 2 | BAT85 Schottky diodes (or 1× BAT54S) | input protection |
| 1, 3, 1 | 1 kΩ, 10 kΩ, 100 kΩ resistors | input, bias and feedback, test injection |
| 4 | capacitors: 2× 100 nF, 220 pF C0G, 1 µF | coupling, feedback integrator, decoupling |
| — | breadboard, jumper wires, 10–20 m of wire | antenna and counterpoise |

**Board preparation:** the radio needs the UPduino's 12 MHz oscillator on gpio_20. Either short
jumper **R16** on the board, or run a jumper wire from the 12 MHz header pin to **gpio_20** (header
position 44). Leave the qSPI jumpers open. On the UPduino 3.0 the silkscreen swaps the **GND** and
**12M** labels (header positions 41 and 42): the 12 MHz is on the pin printed **GND**, header position
41, as the [online pinout](https://upduino.readthedocs.io/en/latest/features/specs.html) shows. A
multimeter on DC volts reads about 1.6 V on the clock pin and 0 V on ground. `make bit MILESTONE=99`
followed by `python scripts/pin_diag.py` confirms the clock arrives. Without it, build with
`USE_HSOSC=1` to run on the FPGA's internal oscillator; the PC app measures that clock and corrects
the tuning.

## Quick start

**Software:** [Lattice Radiant](https://www.latticesemi.com/LatticeRadiant) 2025.2 or newer
(install Synplify Pro, QuestaSim Lattice OEM, the Programmer and the FTDI cable drivers) with its
free license, GNU Make, and Python 3 with `pip install pyserial numpy sounddevice`.

```
make bit MILESTONE=3            # synthesize, place and route, bitstream (add USE_HSOSC=1 without the 12 MHz)
make prog                       # program the board's flash
python scripts/radio.py --probe # check the comparator wiring
python scripts/radio_gui.py     # listen in a window (starts on 700 kHz)
python scripts/radio.py         # or in the terminal; either takes a frequency: radio.py 1410
```

The window player tunes with its buttons, the arrow keys, Page Up/Down, the mouse wheel or a typed
frequency, and has volume, the test tone and WAV recording. **Scan band** steps across all 118
channels (about 40 s) and charts each one's carrier level in dB above its neighbours (the
receiver's own noise floor is not flat across the band, so a station is judged against the
channels around it); click a bar to tune that station. A one-bit front end has no absolute signal
level, so the scan compares channels with each other rather than acting as a calibrated S-meter.

![The window player tuned to WHIO on 1290 kHz, with a band scan showing WLW (700 kHz), WHIO (1290 kHz) and WING (1410 kHz) above the noise floor](docs/images/radio-gui.png)

In the terminal player: **Up/Down** tune 10 kHz, **f** type a frequency, **t** built-in test tone (needs no
antenna), **+/-** volume, **q** quit. The status line shows the carrier level, the front end's bit
density and the measured board clock:

```
 1290 kHz | carrier  60.1 dB | density 46.7 % | clock  48.05062 MHz |           | drops 0 bad 0 | buf  151 ms
```

Close either player before running `make prog`: they cannot share the USB port.

### More commands

| Command | What it does |
|---|---|
| `make sim` / `make sim-radio` | unit testbenches / end-to-end receiver simulation in Questa |
| `make lint` | compile all RTL with Questa's lint checks |
| `make report MILESTONE=3` | resource use and timing of the last build |
| `make bit MILESTONE=0` | heartbeat build: the LED blinks green at exactly 1 Hz, and the PC link echoes bytes (`python scripts/link_test.py`) |
| `make bit MILESTONE=99` then `python scripts/pin_diag.py` | diagnostic: checks the 12 MHz clock, the PLL and the USB link pins one by one |
| `python scripts/ftdi_reset.py` | put the USB chip back in serial mode (`make prog` does this for you) |

Each build is a normal Radiant project: open `build/m3/am_radio.rdf` in Radiant to look at
timing, placement or the reports, or launch Synplify Pro from Radiant's Tools menu.

## How the PC link works

The UPduino's FT232H USB chip is wired on the board to FPGA pins 14 and 15, the configuration-flash
pins. After configuration the FPGA uses them as a 3 Mbaud serial link: audio frames out, tuning
commands in. Pin 16 (flash chip select) is never driven, and the PC software opens the port with
DTR off, so the flash stays deselected.

| Signal | UPduino pin | Notes |
|---|---|---|
| `clk_12m` | gpio_20 | 12 MHz oscillator (R16 or a jumper wire) |
| `comp_in` | gpio_21 | comparator output |
| `fb_out` | gpio_19 | comparator threshold feedback |
| `test_tx` | gpio_13 | built-in test transmitter, into the input through 100 kΩ |
| `audio_out` | gpio_18 | optional sigma-delta audio for a speaker |
| `pc_tx` / `pc_rx` | 14 / 15 | serial link to the PC, on the board (no wire) |
| `led_r` / `led_g` / `led_b` | 39 / 40 / 41 | RGB LED |

## Troubleshooting

| Symptom | Check |
|---|---|
| Windows doesn't see the board, or it disappears | the UPduino's micro-USB socket can be loose: reseat or wiggle the plug, try another cable and port |
| `make prog`: "FTDI Port is busy" or "Failed Synchronize MPSSEInterface" | another program has the board's COM port open (the player, a serial terminal, Radiant Programmer). Close it; `make prog` retries these errors 3 times |
| `make prog`: "Failed to Open FTDI USB port" every time | the Radiant FTDI driver must be installed; if a Zadig/WinUSB driver was ever installed on the board, revert it in Device Manager |
| `radio.py --probe` says the FPGA always reads 1 | the comparator output isn't reaching gpio_21, U1 isn't powered, or U1 pin 8 (SHDN) isn't grounded |
| `radio.py --probe` says the inputs are swapped | swap the wires on U1 pins 2 and 3, or run the player with `--fb 1` |
| `link_test.py` reports errors, or a COM-port write hangs | run `python scripts/ftdi_reset.py`; no 12 MHz clock also causes this |
| the heartbeat LED doesn't blink at exactly 1 Hz | no 12 MHz on gpio_20: short R16, or check the jumper wire starts on the pin printed GND (the labels are swapped) |
| the player shows no frames after a non-HSOSC build | same cause: without the 12 MHz the PLL doesn't run. `pin_diag.py` (MILESTONE=99) tells you which |
| `make sim`: "Unable to checkout a license" | `SALT_LICENSE_SERVER` (Questa 2025) and `LM_LICENSE_FILE` must point at the Radiant license file |
| stations are weak or noisy | a longer antenna, outdoors and high, a counterpoise wire on the floor, away from LED lamps and chargers; reception is better at night |

**Safety:** never connect anything in this project to mains power, and disconnect long outdoor
antennas during thunderstorms.

## Repository layout

```
rtl/          SystemVerilog design (rtl/files.f lists the files in compile order)
sim/          Questa testbenches (tb_*.sv) and the audio analysis script
constraints/  upduino3.pdc (pins, I/O standards, pull-ups), upduino3.sdc (clocks)
scripts/      Radiant build, programming, the PC players (radio_gui.py, radio.py) and diagnostics
rom/          the NCO's sine table (generated by scripts/gen_sincos.py)
instructions/ the build specification, the wiring and front-end PDFs, and the design manual
docs/images/  images for this README
```

## Acknowledgments

The one-bit architecture follows the [1bitSDR](https://github.com/alberto-grl/1bitSDR) project,
which showed that a comparator and an FPGA are enough for a working AM/SW receiver. This design is an independent implementation in SystemVerilog for the iCE40UP5K.

## License

[MIT](LICENSE)
