#!/usr/bin/env python3
"""Check the USB serial link between this PC and the UPduino (needs the M0 build).

The M0 build echoes every byte it receives. This script sends random bytes over the board's
COM port at 3 Mbaud and checks that the same bytes come back.

Usage: python scripts/link_test.py [COMx]

Safety: the FT232H's DTR# line drives the configuration flash's chip select. The port is
opened with DTR and RTS de-asserted (high), so the flash stays deselected. Close this script
(and the radio app) before running make prog: the programmer needs the USB port to itself.
"""
import os
import sys
import time

import serial
import serial.tools.list_ports

BAUD = 3_000_000
FTDI_VID, FT232H_PID = 0x0403, 0x6014


def find_port():
    for p in serial.tools.list_ports.comports():
        if p.vid == FTDI_VID and p.pid == FT232H_PID:
            return p.device
    return None


def open_link(port):
    ser = serial.Serial()
    ser.port = port
    ser.baudrate = BAUD
    ser.timeout = 0.2
    ser.write_timeout = 1.0
    ser.dtr = False  # DTR# high: flash chip select stays inactive
    ser.rts = False
    ser.open()
    ser.reset_input_buffer()
    return ser


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else find_port()
    if not port:
        print("no UPduino (FTDI 0403:6014) COM port found")
        return 1
    print(f"link test on {port} at {BAUD} baud")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ftdi_reset import reset_ft232h
    reset_ft232h()  # in case the programmer left the FT232H in MPSSE mode
    ser = open_link(port)
    total, bad, t0 = 0, 0, time.time()
    try:
        for _ in range(50):
            block = os.urandom(512)
            ser.write(block)
            back = ser.read(len(block))
            total += len(block)
            if back != block:
                missing = len(block) - len(back)
                wrong = sum(a != b for a, b in zip(block, back))
                bad += missing + wrong
    finally:
        ser.close()
    dt = time.time() - t0
    print(f"sent and received {total} bytes in {dt:.2f} s, {bad} bad or missing")
    print("== " + ("LINK OK" if bad == 0 else "LINK ERRORS"))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
