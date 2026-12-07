#!/usr/bin/env python3
"""Print NCO tuning words for the AM radio.

The NCO adds a 32-bit tuning word (tw) to its phase accumulator on every 48 MHz clock,
so its output frequency is f = tw * 48e6 / 2**32, and tw = round(f * 2**32 / 48e6).

The tuner does not compute tw from kHz in hardware. It uses tw = TW_530K + n * STEP_10K,
where n is the channel index (0 = 530 kHz ... 117 = 1700 kHz). This script prints both
values and the frequency error of the tuner's method.

Usage:
    python scripts/tuning.py            # reference table (section 14 of the build prompt)
    python scripts/tuning.py 1290 700   # specific frequencies in kHz
"""
import sys

F_CLK = 48_000_000
TW_530K = 47423597
STEP_10K = 894785


def tw_exact(f_hz: float) -> int:
    return round(f_hz * 2**32 / F_CLK)


def tw_tuner(khz: int) -> int:
    n = (khz - 530) // 10
    return TW_530K + n * STEP_10K


def tw_to_hz(tw: int) -> float:
    return tw * F_CLK / 2**32


def main(argv):
    assert tw_exact(530e3) == TW_530K, "TW_530K constant is wrong"
    assert tw_exact(10e3) == STEP_10K, "STEP_10K constant is wrong"
    if len(argv) > 1:
        freqs = [int(a) for a in argv[1:]]
    else:
        freqs = [530, 700, 980, 1290, 1410, 1700]
    print(f"{'kHz':>6} {'chan n':>6} {'tw exact':>11} {'tw tuner':>11} {'tuner err Hz':>12}")
    for khz in freqs:
        exact = tw_exact(khz * 1e3)
        if 530 <= khz <= 1700 and khz % 10 == 0:
            n = (khz - 530) // 10
            tuner = tw_tuner(khz)
            err = tw_to_hz(tuner) - khz * 1e3
            print(f"{khz:>6} {n:>6} {exact:>11} {tuner:>11} {err:>12.3f}")
        else:
            print(f"{khz:>6} {'-':>6} {exact:>11} {'-':>11} {'(off-grid)':>12}")
    print(f"10 kHz step: {STEP_10K}")
    worst = max(abs(tw_to_hz(tw_tuner(k)) - k * 1e3) for k in range(530, 1701, 10))
    print(f"worst tuner error over the band: {worst:.3f} Hz")


if __name__ == "__main__":
    main(sys.argv)
