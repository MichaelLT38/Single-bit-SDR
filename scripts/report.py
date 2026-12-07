#!/usr/bin/env python3
"""Summarize a Radiant build: resource use (map report) and timing (timing report).

Usage: python scripts/report.py build/m0 [--copy]

--copy also copies the bitstream to build/am_radio.bin, the file scripts/upduino3.xcf
(make prog) programs. Exit status is 1 if the build has timing errors or no bitstream.
"""
import os
import re
import shutil
import sys

FMAX_GOAL_MHZ = 55.0


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    copy = "--copy" in sys.argv
    if not args:
        print(__doc__)
        return 2
    impl = os.path.join(args[0], "impl_1")
    mrp = os.path.join(impl, "am_radio_impl_1.mrp")
    twr = os.path.join(impl, "am_radio_impl_1.twr")
    bit = os.path.join(impl, "am_radio_impl_1.bin")
    ok = True

    print(f"== Build report: {args[0]}")
    if os.path.exists(mrp):
        m = read(mrp)
        rows = [
            ("LUT4s", r"Number of LUT4s:\s+(\d+) out of\s+(\d+)"),
            ("Flip-flops (fabric)", r"Number of slice registers:\s+(\d+) out of\s+(\d+)"),
            ("Flip-flops (I/O cells)", r"Number of I/O registers:\s+(\d+) out of\s+(\d+)"),
            ("EBR (4 kbit blocks)", r"Number of EBRs:\s+(\d+) out of\s+(\d+)"),
            ("DSP (MAC16)", r"Number of DSPs:\s+(\d+) out of\s+(\d+)"),
            ("PLL", r"Number of PLLs:\s+(\d+) out of\s+(\d+)"),
            ("I/O sites", r"Number of IO sites used:\s+(\d+) out of\s+(\d+)"),
        ]
        for name, pat in rows:
            r = re.search(pat, m)
            if r:
                used, total = int(r.group(1)), int(r.group(2))
                print(f"   {name:<24} {used:>5} / {total:<5} ({100.0 * used / total:4.1f}%)")
    else:
        print("   (no map report)")
        ok = False

    if os.path.exists(twr):
        t = read(twr)
        for corner in re.findall(r"^\s*((?:Setup|Hold) at .*?Timing Errors: \d+ endpoints;.*)$", t, re.M):
            print("   " + re.sub(r"\s{2,}", "  ", corner.strip()))
            if not re.search(r"Timing Errors: 0 endpoints", corner):
                ok = False
        r = re.search(r"From clk\s+\|\s+Target \|\s+([\d.]+) ns \|\s+([\d.]+) MHz\s*\n"
                      r"\s+\|\s+Actual \(all paths\) \|\s+([\d.]+|----)\s*(?:ns)?\s*\|\s+([\d.]+|----)", t)
        if r:
            target, actual = float(r.group(2)), r.group(4)
            if actual == "----":
                print(f"   clk: target {target:.3f} MHz, no constrained paths")
            else:
                fmax = float(actual)
                note = "OK" if fmax >= FMAX_GOAL_MHZ else (
                    f"below the {FMAX_GOAL_MHZ:.0f} MHz goal" if fmax >= target else "FAILS 48 MHz")
                print(f"   clk: target {target:.3f} MHz, fmax {fmax:.3f} MHz  ({note})")
                ok = ok and fmax >= target
        else:
            print("   clk: not found in the timing report (PLL clock not derived?)")
            ok = False
    else:
        print("   (no timing report)")
        ok = False

    if os.path.exists(bit):
        print(f"   bitstream: {bit} ({os.path.getsize(bit)} bytes)")
        if copy:
            dst = os.path.join(os.path.dirname(os.path.normpath(args[0])), "am_radio.bin")
            shutil.copyfile(bit, dst)
            print(f"   copied to {dst} (make prog programs this file)")
    elif copy:
        print("   (no bitstream)")
        ok = False

    print("== " + ("OK" if ok else "PROBLEMS: see above"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
