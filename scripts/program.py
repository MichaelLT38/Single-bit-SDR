#!/usr/bin/env python3
"""Program build/am_radio.bin into the UPduino's SPI flash with Radiant Programmer (pgrcmd).

Usage: python scripts/program.py <path to pgrcmd.exe>

Uses scripts/upduino3.xcf (cable USB2 / FTUSB-0, W25Q32 flash, erase + program + verify).
The FPGA reloads from flash when programming finishes, so the new design starts by itself.
"""
import os
import subprocess
import sys
import time

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    pgrcmd = sys.argv[1]
    xcf = os.path.join(ROOT, "scripts", "upduino3.xcf")
    bit = os.path.join(ROOT, "build", "am_radio.bin")
    log = os.path.join(ROOT, "build", "prog.log")
    if not os.path.exists(bit):
        print(f"no bitstream at {bit}: run make bit first")
        return 1
    print(f"programming {bit} ({os.path.getsize(bit)} bytes) via {xcf}")
    # "FTDI Port is busy" and "Failed Synchronize MPSSEInterface" are usually transient: another
    # program has just used the board's USB serial port (COM) and released it. Retry those.
    for attempt in range(1, 4):
        if os.path.exists(log):
            os.remove(log)
        proc = subprocess.run([pgrcmd, "-infile", xcf, "-logfile", log],
                              cwd=os.path.join(ROOT, "scripts"),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        text = proc.stdout
        if os.path.exists(log):
            with open(log, encoding="utf-8", errors="replace") as f:
                text += f.read()
        failed = proc.returncode != 0 or "operation: successful" not in text.lower()
        transient = "port is busy" in text.lower() or "synchronize mpsse" in text.lower()
        if not (failed and transient) or attempt == 3:
            break
        print(f"   FTDI port busy or not in sync (attempt {attempt}); retrying in 5 s")
        time.sleep(5)
    lines = [l for l in text.splitlines() if l.strip()]
    print("\n".join(lines[-15:]))
    if not failed:
        # The programmer leaves the FT232H in MPSSE mode; put it back in serial mode so the
        # PC link (COM port) works without unplugging the board.
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from ftdi_reset import reset_ft232h
        time.sleep(0.5)
        print("FT232H reset to serial mode" if reset_ft232h() else
              "warning: could not reset the FT232H; run python scripts/ftdi_reset.py")
    print("== " + ("PROGRAMMING FAILED (full log: build/prog.log)" if failed else
                   "programmed and verified"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
