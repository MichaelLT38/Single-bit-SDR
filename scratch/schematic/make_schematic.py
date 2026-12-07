#!/usr/bin/env python3
"""Draw the UPduino AM radio wiring as a PDF (page 1 schematic, page 2 wiring list and parts).

Pin facts used (verified):
  TLV3501 SOIC-8 (TI SBOS321E, pin table): 1 NC, 2 -IN, 3 +IN, 4 V-, 5 NC, 6 OUT, 7 V+, 8 SHDN.
    SHDN low = active ("connect the shutdown pin to the most negative supply" when unused).
  UPduino 3.0 header positions (upduino.readthedocs.io specs page): 9 +3.3V, 10 GND, 11 gpio_23,
    12 gpio_25, 13 gpio_26, 36 gpio_18, 37 gpio_19, 38 gpio_13, 39 gpio_21, 41 12 MHz (silkscreen
    says GND), 42 GND (silkscreen says 12M), 44 gpio_20.
  PC link: FPGA pins 14/15 are on-board traces to the FT232H (tested on this board).

Usage: python make_schematic.py [output.pdf]
"""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import schemdraw
import schemdraw.elements as elm

OUT = sys.argv[1] if len(sys.argv) > 1 else "upduino-am-radio-wiring.pdf"
BLUE = "#1f4e9c"
GREY = "#777777"
TITLE = "UPduino 3.0 one-bit AM radio: wiring (Path A, audio over USB)"


def schematic():
    d = schemdraw.Drawing(show=False)
    d.config(unit=2.4, fontsize=11, lw=1.3)

    # ---------------- +IN row: antenna, coupling, series resistor, bias, clamps, test injection
    d += (ant := elm.Antenna().label("Antenna\n10–20 m wire", loc="top", ofst=0.2))
    d += elm.Line().right(0.6)
    d += elm.Capacitor().right().label("C1\n100 nF", loc="top")
    d += elm.Resistor().right().label("R1\n1 kΩ", loc="top")
    d += (p1 := elm.Dot())
    d.push()
    d += elm.Resistor().up().label("R2\n10 kΩ", loc="bottom")
    d += elm.Vdd().label("3.3 V")
    d.pop()
    d.push()
    d += elm.Resistor().down().label("R3\n10 kΩ", loc="bottom")
    d += elm.Ground()
    d.pop()

    d += elm.Line().right(2.0)
    d += (p2 := elm.Dot())
    d.push()
    d += elm.Diode().up().label("D2\nBAT85", loc="bottom")  # anode at +IN, cathode at 3.3 V
    d += elm.Vdd().label("3.3 V")
    d.pop()
    d.push()
    d += elm.Diode().down().reverse().label("D1\nBAT85", loc="bottom")  # cathode at +IN
    d += elm.Ground()
    d.pop()

    d += elm.Line().right(2.0)
    d += (p3 := elm.Dot())
    d.push()
    d += elm.Resistor().up().label("R5\n100 kΩ", loc="bottom")
    d += elm.Dot(open=True).label("UPduino 38\ngpio_13 test_tx", loc="top", color=BLUE)
    d.pop()

    # ---------------- comparator. Flipped so +IN (pin 3) is the upper input. After the flip the
    # symbol's top power point is its "vs" anchor and the bottom one its "vd" anchor; they are
    # wired here as V+ (top) and V- (bottom).
    d += elm.Line().right(2.2)
    d += (u1 := elm.Opamp(leads=True).flip().anchor("in2"))
    d += elm.Label().at((u1.in2[0] + 0.05, u1.in2[1] + 0.3)).label("3", fontsize=9)
    d += elm.Label().at((u1.in1[0] + 0.05, u1.in1[1] - 0.3)).label("2", fontsize=9)
    d += elm.Label().at((u1.out[0] - 0.1, u1.out[1] + 0.3)).label("6", fontsize=9)
    d += elm.Label().at((u1.out[0] - 0.05, u1.out[1] - 0.75)).label(
        "U1  TLV3501", halign="left", fontsize=10.5)

    # V+ (pin 7): a raised rail with the decoupling capacitors
    d += elm.Line().at(u1.vs).up(2.2)
    d += (vp := elm.Dot())
    d += elm.Vdd().label("3.3 V")
    d += elm.Label().at((u1.vs[0] - 0.15, u1.vs[1] + 0.9)).label("7", fontsize=9)
    d += elm.Line().at(vp.center).right(1.6)
    d += (c3top := elm.Dot())
    d += elm.Capacitor().down(1.5).label("C3 100 nF", loc="bottom")
    d += elm.Ground()
    d += elm.Line().at(c3top.center).right(2.6)
    d += elm.Capacitor().down(1.5).label("C4 1 µF", loc="bottom")
    d += elm.Ground()

    # V- (pin 4) and SHDN (pin 8) to ground
    d += elm.Line().at(u1.vd).down(0.9)
    d += elm.Ground()
    d += elm.Label().at((u1.vd[0] + 0.45, u1.vd[1] - 1.1)).label(
        "pins 4 (V−) and 8 (SHDN) to GND", halign="left", fontsize=9)

    # -IN (pin 2): feedback integrator. C2 to ground, R4 from the FPGA's fb_out
    d += elm.Line().at(u1.in1).left(0.8)
    d += elm.Line().down(0.8)
    d += (n1 := elm.Dot())
    d.push()
    d += elm.Capacitor().down(1.6).label("C2\n220 pF\nC0G", loc="bottom")
    d += elm.Ground()
    d.pop()
    d += elm.Line().left(1.3)
    d += elm.Resistor().down().label("R4\n10 kΩ", loc="top")
    d += elm.Dot(open=True).label("UPduino 37\ngpio_19 fb_out", loc="left", color=BLUE)

    # OUT (pin 6) to the FPGA
    d += elm.Line().at(u1.out).right(1.4)
    d += elm.Dot(open=True).label("UPduino 39\ngpio_21 comp_in\n(wire < 5 cm)", loc="right",
                                  color=BLUE)

    # counterpoise note
    d += elm.Label().at((ant.start[0] - 0.5, ant.start[1] - 3.6)).label(
        "Counterpoise: a few metres\nof wire on the floor,\nfrom breadboard GND", loc="right",
        fontsize=9, color=GREY)
    return d


def optional_parts():
    d = schemdraw.Drawing(show=False)
    d.config(unit=2.0, fontsize=9.5, lw=1.2, color=GREY)
    rows = [("UPduino 11  gpio_23", "push", "Button"), ("UPduino 12  gpio_25", "push", "Button"),
            ("UPduino 13  gpio_26", "jumper", "Switch")]
    for i, (lab, swlab, kind) in enumerate(rows):
        d.move_from(schemdraw.util.Point((0, 0)), dx=0, dy=-2.0 * i)
        d += elm.Dot(open=True).label(lab, loc="left")
        d += elm.Line().right(0.4)
        sw = elm.Button() if kind == "Button" else elm.Switch()
        d += sw.right().label(swlab, loc="top")
        d += elm.Line().right(0.9)
        d += elm.Ground()
    d.move_from(schemdraw.util.Point((0, 0)), dx=0, dy=-6.6)
    d += elm.Dot(open=True).label("UPduino 36  gpio_18", loc="left")
    d += elm.Resistor().right().label("1 kΩ", loc="top")
    d += elm.Dot()
    d.push()
    d += elm.Capacitor().down(1.4).label("22 nF", loc="bottom")
    d += elm.Ground()
    d.pop()
    d += elm.Capacitor(polar=True).right().label("10 µF", loc="top")
    d += elm.Speaker().right().label("powered\nspeaker", loc="right")
    return d


def fit(ax, drawing, pad=(1.0, 1.0, 1.0, 1.0)):
    """Draw into ax and set the limits to the drawing's extent plus padding (l, r, b, t)."""
    drawing.draw(show=False, canvas=ax)
    bb = drawing.get_bbox()
    ax.set_xlim(bb.xmin - pad[0], bb.xmax + pad[1])
    ax.set_ylim(bb.ymin - pad[2], bb.ymax + pad[3])
    ax.set_aspect("equal")
    ax.set_axis_off()


def page_schematic(pdf):
    fig = plt.figure(figsize=(11, 8.5))
    fig.suptitle(TITLE, fontsize=14, fontweight="bold", y=0.975)
    ax = fig.add_axes([0.01, 0.33, 0.98, 0.60])
    fit(ax, schematic(), pad=(0.8, 4.2, 0.8, 0.6))
    fig.text(0.03, 0.305, "Optional — not needed when you tune and listen with the PC app",
             fontsize=10.5, color=GREY, fontweight="bold")
    ax2 = fig.add_axes([0.03, 0.02, 0.46, 0.27])
    fit(ax2, optional_parts(), pad=(3.6, 2.2, 0.4, 0.6))
    notes = (
        "Board preparation\n"
        "•  Short jumper R16 (12 MHz clock to gpio_20).\n"
        "    Without it nothing runs. Keep the qSPI\n"
        "    jumpers open.\n"
        "•  Silkscreen error: header positions 41 and 42\n"
        "    are swapped (41 = 12 MHz, 42 = GND).\n"
        "    Use GND at position 10.\n\n"
        "Power and the PC link\n"
        "•  UPduino 9 (+3.3 V) and 10 (GND) to the rails.\n"
        "•  Audio and tuning travel over the USB cable\n"
        "    (FPGA pins 14/15 are wired to the USB chip\n"
        "    on the board): nothing to wire.\n\n"
        "U1: SOIC-8 on a SOIC-to-DIP adapter. Pins 1\n"
        "and 5 not connected. C3 and C4 right at pin 7.\n"
        "Open circles = wires to UPduino header positions."
    )
    fig.text(0.60, 0.025, notes, fontsize=9.5, va="bottom")
    pdf.savefig(fig)
    plt.close(fig)


def header_map(ax):
    """The UPduino 3.0 header positions (docs pinout drawing), used positions highlighted."""
    left = ["GND", "VIO", "RST", "DONE", "led_red", "led_green", "led_blue", "+5V", "+3.3V",
            "GND", "gpio_23", "gpio_25", "gpio_26", "gpio_27", "gpio_32", "gpio_35", "gpio_31",
            "gpio_37", "gpio_34", "gpio_43", "gpio_36", "gpio_42", "gpio_38", "gpio_28"]
    right_top_down = ["spi_ssn", "spi_sck", "spi_mosi", "spi_miso", "gpio_20", "gpio_10",
                      "GND", "12 MHz", "gpio_12", "gpio_21", "gpio_13", "gpio_19", "gpio_18",
                      "gpio_11", "gpio_9", "gpio_6", "gpio_44", "gpio_4", "gpio_3", "gpio_48",
                      "gpio_45", "gpio_47", "gpio_46", "gpio_2"]
    use = {9: ("+ rail (3.3 V)", "req"), 10: ("− rail (GND)", "req"),
           39: ("U1 pin 6 (OUT)", "req"), 37: ("R4 (fb_out)", "req"),
           38: ("R5 (test_tx)", "req"), 11: ("button up", "opt"), 12: ("button down", "opt"),
           13: ("test jumper", "opt"), 36: ("speaker circuit", "opt"),
           41: ("silkscreen wrongly says GND", "warn"), 42: ("silkscreen wrongly says 12M", "warn"),
           44: ("12 MHz in (via R16)", "info")}
    colours = {"req": BLUE, "opt": "#2e8b57", "warn": "#c0392b", "info": GREY}
    ax.set_xlim(-1.0, 13.0)
    ax.set_ylim(-1.8, 26.0)
    ax.set_axis_off()
    ax.add_patch(plt.Rectangle((3.0, 0.3), 6.0, 24.4, fill=False, lw=1.6))
    ax.text(6.0, 25.3, "UPduino 3.0 header positions", ha="center", fontsize=11,
            fontweight="bold")
    for i, name in enumerate(left):
        pos, y = i + 1, 24 - i
        u = use.get(pos)
        c = colours[u[1]] if u else "black"
        ax.plot(3.3, y, "o", ms=6, color=c, mfc=c if u else "white")
        ax.text(3.6, y, f"{pos:>2}  {name}", va="center", fontsize=8.5, color=c,
                family="monospace")
        if u:
            ax.text(2.8, y, u[0], va="center", ha="right", fontsize=9, color=c)
    for i, name in enumerate(right_top_down):
        pos, y = 48 - i, 24 - i
        u = use.get(pos)
        c = colours[u[1]] if u else "black"
        ax.plot(8.7, y, "o", ms=6, color=c, mfc=c if u else "white")
        ax.text(8.4, y, f"{name}  {pos:>2}", va="center", ha="right", fontsize=8.5, color=c,
                family="monospace")
        if u:
            ax.text(9.2, y, u[0], va="center", fontsize=9, color=c)
    ax.text(6.0, -0.7, "blue = required    green = optional    red = silkscreen error",
            ha="center", fontsize=9)
    ax.text(6.0, -1.5, "Numbers follow the pinout drawing at upduino.readthedocs.io "
            "(position 1-24 down the left, 25-48 up the right).", ha="center", fontsize=8,
            color=GREY)


def tlv3501_pinout(ax):
    ax.set_xlim(0, 7)
    ax.set_ylim(-0.6, 5.2)
    ax.set_axis_off()
    ax.text(3.5, 4.9, "U1 TLV3501, SOIC-8, top view", ha="center", fontsize=11,
            fontweight="bold")
    ax.add_patch(plt.Rectangle((2.5, 0.5), 2.0, 3.8, fill=False, lw=1.6))
    ax.add_patch(plt.Circle((2.85, 3.95), 0.13, color="black"))
    names_l = ["1  NC", "2  −IN", "3  +IN", "4  V− (GND)"]
    names_r = ["8  SHDN → GND", "7  V+ (3.3 V)", "6  OUT", "5  NC"]
    for i in range(4):
        y = 3.75 - i * 0.95
        ax.plot([2.1, 2.5], [y, y], color="black", lw=1.4)
        ax.plot([4.5, 4.9], [y, y], color="black", lw=1.4)
        ax.text(2.0, y, names_l[i], ha="right", va="center", fontsize=10)
        ax.text(5.0, y, names_r[i], ha="left", va="center", fontsize=10)
    ax.text(3.5, -0.3, "Dot = pin 1. Check that your adapter's DIP pin numbers match.",
            ha="center", fontsize=8.5, color=GREY)


def page_wiring(pdf):
    fig = plt.figure(figsize=(11, 8.5))
    fig.suptitle("Build steps and parts", fontsize=14, fontweight="bold", y=0.975)
    steps = [
        "Short jumper R16 on the UPduino. Plug the UPduino into the breadboard.",
        "UPduino 9 (+3.3 V) → + rail.   UPduino 10 (GND) → − rail.",
        "U1 (TLV3501 on its adapter): pin 7 → + rail, pin 4 → − rail, pin 8 (SHDN) → − rail.",
        "C3 100 nF and C4 1 µF from U1 pin 7 to the − rail, as close to the chip as possible.",
        "+IN node (U1 pin 3): R2 10 kΩ to the + rail, R3 10 kΩ to the − rail (bias ≈ 1.65 V).",
        "D1 BAT85: band (cathode) to U1 pin 3, other end to the − rail.",
        "D2 BAT85: band (cathode) to the + rail, other end to U1 pin 3.",
        "     (Or one BAT54S instead of D1 + D2: common pin to U1 pin 3; check its datasheet.)",
        "Antenna → C1 100 nF → R1 1 kΩ → U1 pin 3.",
        "R5 100 kΩ from UPduino 38 (gpio_13, test_tx) to U1 pin 3. Never connect an antenna to "
        "gpio_13.",
        "−IN node (U1 pin 2): R4 10 kΩ to UPduino 37 (gpio_19, fb_out); C2 220 pF to the − rail.",
        "U1 pin 6 (OUT) → UPduino 39 (gpio_21, comp_in). Under 5 cm, kept away from pin 3.",
        "Counterpoise: a few metres of wire on the floor from the − rail.",
        "USB cable to the PC. That carries power, programming, the audio and the tuning.",
    ]
    y = 0.905
    fig.text(0.06, y, "Build steps", fontsize=12, fontweight="bold")
    n = 0
    for st in steps:
        y -= 0.030
        if st.startswith("     "):
            fig.text(0.06, y, "         " + st.strip(), fontsize=10, color=GREY)
        else:
            n += 1
            fig.text(0.06, y, f"{n:>2}.  {st}", fontsize=10)

    parts = [
        ("U1", "TLV3501 (SOIC-8) on a SOIC-to-DIP adapter", "comparator: the 1-bit sampler"),
        ("D1, D2", "BAT85 Schottky ×2 (or 1× BAT54S)", "input protection clamp"),
        ("R1", "1 kΩ", "input series resistor"),
        ("R2, R3, R4", "10 kΩ ×3", "bias divider ×2, feedback"),
        ("R5", "100 kΩ", "self-test injection"),
        ("C1", "100 nF", "antenna coupling"),
        ("C2", "220 pF, C0G type", "feedback integrator (10 kΩ × 220 pF = 2.2 µs)"),
        ("C3, C4", "100 nF and 1 µF", "U1 supply decoupling"),
        ("—", "10–20 m insulated wire", "antenna, plus a few metres for the counterpoise"),
        ("—", "breadboard, jumper wires", ""),
    ]
    y -= 0.055
    fig.text(0.06, y, "Parts", fontsize=12, fontweight="bold")
    for ref, part, why in parts:
        y -= 0.028
        fig.text(0.07, y, ref, fontsize=10)
        fig.text(0.17, y, part, fontsize=10)
        fig.text(0.50, y, why, fontsize=10, color=GREY)
    y -= 0.045
    fig.text(0.06, y, "Not needed with the PC app: the speaker parts (1 kΩ, 22 nF, 10 µF, "
             "powered speaker), the two push buttons and the test jumper.\nThey still work if "
             "you add them (page 1, bottom left).", fontsize=10, color=GREY, va="top")
    y -= 0.065
    fig.text(0.06, y, "Safety: never connect anything to mains power. Disconnect an outdoor "
             "antenna during thunderstorms.", fontsize=10, fontweight="bold", va="top")
    pdf.savefig(fig)
    plt.close(fig)


def page_pinmaps(pdf):
    fig = plt.figure(figsize=(11, 8.5))
    fig.suptitle("Pin maps", fontsize=14, fontweight="bold", y=0.975)
    header_map(fig.add_axes([0.02, 0.03, 0.62, 0.90]))
    tlv3501_pinout(fig.add_axes([0.64, 0.50, 0.34, 0.36]))
    fig.text(0.66, 0.42,
             "Signals on the UPduino\n\n"
             "gpio_21  comp_in    comparator output in\n"
             "gpio_19  fb_out     threshold feedback out\n"
             "gpio_13  test_tx    self-test carrier out\n"
             "gpio_20  clk_12m    12 MHz (needs R16)\n"
             "pins 14, 15         USB link to the PC\n"
             "                    (on the board, no wire)",
             fontsize=9.5, family="monospace", va="top")
    pdf.savefig(fig)
    plt.close(fig)


def main():
    # CreationDate None: no timestamp (and time zone) in the file
    with PdfPages(OUT, metadata={"CreationDate": None}) as pdf:
        page_schematic(pdf)
        page_wiring(pdf)
        page_pinmaps(pdf)
        info = pdf.infodict()
        info["Title"] = TITLE
    print("wrote", OUT)


if __name__ == "__main__":
    main()
