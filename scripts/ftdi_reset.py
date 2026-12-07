#!/usr/bin/env python3
"""Reset the UPduino's FT232H back to plain serial (COM port) mode.

Radiant Programmer leaves the FT232H in its MPSSE (programming) mode. Opening the COM port does
not undo that, so the PC link stays silent (writes can even block) until the chip is reset.
make prog runs this after programming; the link test and the radio app run it before opening
the port. It uses FTDI's D2XX driver (ftd2xx.dll, installed with Radiant's cable drivers) and
drives no pins.

Usage: python scripts/ftdi_reset.py
"""
import ctypes
import sys


def reset_ft232h(index=0):
    """Return True if the device was found and reset. Fails if the COM port is open elsewhere."""
    try:
        d = ctypes.WinDLL("ftd2xx.dll")
    except OSError:
        return False
    h = ctypes.c_void_p()
    if d.FT_Open(index, ctypes.byref(h)) != 0:
        return False
    try:
        ok = d.FT_ResetDevice(h) == 0 and d.FT_SetBitMode(h, 0x00, 0x00) == 0
        d.FT_Purge(h, 3)  # discard anything left in the receive and transmit buffers
    finally:
        d.FT_Close(h)
    return ok


if __name__ == "__main__":
    ok = reset_ft232h()
    print("FT232H reset to serial mode" if ok else
          "FT232H reset failed (board unplugged, or its COM port is open in another program)")
    sys.exit(0 if ok else 1)
