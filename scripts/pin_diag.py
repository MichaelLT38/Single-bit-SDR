#!/usr/bin/env python3
"""PC-link pin diagnostic (needs the MILESTONE=99 build).

The FPGA drives pin 14 with a ~2.9 Hz square wave ANDed with pin 15. This script uses FTDI's
D2XX driver (ftd2xx.dll, installed with Radiant's cable drivers) in bit-bang mode to watch the
FT232H's ADBUS pins, which shows which FPGA pins really reach which FT232H pins:
  1. All ADBUS pins inputs: ADBUS1 should toggle (pin 14 -> ADBUS1).
  2. ADBUS0 driven low: ADBUS1 should stop toggling (ADBUS0 -> pin 15).
Only ADBUS0 is ever driven, and only during step 2. Close any program using the COM port first.
"""
import ctypes
import sys
import time

d = ctypes.WinDLL("ftd2xx.dll")


def watch(h, seconds):
    seen = {}
    t_end = time.time() + seconds
    while time.time() < t_end:
        v = ctypes.c_ubyte()
        d.FT_GetBitMode(h, ctypes.byref(v))
        for bit in range(8):
            seen.setdefault(bit, set()).add((v.value >> bit) & 1)
        time.sleep(0.01)
    return {bit: sorted(vals) for bit, vals in seen.items()}


def main():
    h = ctypes.c_void_p()
    if d.FT_Open(0, ctypes.byref(h)) != 0:
        print("FT_Open failed (is the COM port open in another program?)")
        return 1
    try:
        d.FT_SetBitMode(h, 0x00, 0x00)
        d.FT_SetBitMode(h, 0x00, 0x01)  # async bit-bang, all pins inputs
        time.sleep(0.05)
        r1 = watch(h, 2.0)
        print("step 1, all inputs:   " + "  ".join(f"AD{b}={r1[b]}" for b in range(8)))
        # drive ADBUS0 low (mask bit 0 = output, value 0)
        d.FT_SetBitMode(h, 0x01, 0x01)
        buf = (ctypes.c_ubyte * 1)(0x00)
        written = ctypes.c_ulong()
        d.FT_Write(h, buf, 1, ctypes.byref(written))
        time.sleep(0.05)
        r2 = watch(h, 2.0)
        print("step 2, AD0 held low: " + "  ".join(f"AD{b}={r2[b]}" for b in range(8)))
    finally:
        d.FT_SetBitMode(h, 0x00, 0x00)
        d.FT_Close(h)
    def toggles(r, bit):
        return r[bit] == [0, 1]

    print("results:")
    print(f"  internal oscillator + pin 14 -> ADBUS1 : {'OK' if toggles(r1, 1) else 'NO'}")
    print(f"  PLL 48 MHz clock    + pin 17 -> ADBUS2 : {'OK' if toggles(r1, 2) else 'NO'}")
    print(f"  12 MHz board osc    + ADBUS0 -> pin 15 : {'OK' if toggles(r2, 1) else 'NO'}")
    if toggles(r1, 1) and not toggles(r1, 2) and not toggles(r2, 1):
        print("  -> pins work, but no 12 MHz clock: short jumper R16 (or ADBUS0 -> pin 15 broken)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
