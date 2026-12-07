#!/usr/bin/env python3
"""Generate rom/sin256.hex: one period of a sine wave, 256 entries, 8-bit signed.

Entry i holds round(127 * sin(2*pi*i/256)) in two's complement, written as two hex digits
per line for $readmemh. The values are symmetric (+127 ... -127, never -128), so the NCO's
sine and cosine have no DC offset. The NCO reads cosine from the same table at index + 64
(a quarter period ahead).

Usage: python scripts/gen_sincos.py [output_path]
"""
import math
import os
import sys


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.dirname(__file__), "..", "rom", "sin256.hex")
    vals = [round(127 * math.sin(2 * math.pi * i / 256)) for i in range(256)]
    assert max(vals) == 127 and min(vals) == -127
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", newline="\n") as f:
        for v in vals:
            f.write(f"{v & 0xFF:02x}\n")
    print(f"wrote {out} (256 entries, range {min(vals)}..{max(vals)})")


if __name__ == "__main__":
    main()
