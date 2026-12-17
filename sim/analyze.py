#!/usr/bin/env python3
"""Check the audio from tb_radio: the strongest tone must be 1 kHz +/- 20 Hz, SNR >= 20 dB.

Usage: python sim/analyze.py [sim/out/audio.csv]
"""
import sys

import numpy as np

FS = 48e6 / 2048  # 23,437.5 Hz


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "sim/out/audio.csv"
    data = np.genfromtxt(path, delimiter=",", names=True)
    audio = data["audio"].astype(float)
    if len(audio) < 600:
        print(f"only {len(audio)} samples")
        return 1
    x = audio[len(audio) // 3:]  # skip the AGC settling
    x = x - x.mean()
    n = len(x)
    spec = np.abs(np.fft.rfft(x * np.hanning(n))) ** 2
    freqs = np.fft.rfftfreq(n, 1 / FS)
    spec[freqs < 100] = 0  # ignore DC and the AGC's slow wander
    k = int(np.argmax(spec))
    peak = freqs[k]
    band = (np.abs(freqs - peak) <= 3 * FS / n)
    p_sig = spec[band].sum()
    p_noise = spec[(~band) & (freqs >= 100) & (freqs <= 5000)].sum()
    snr = 10 * np.log10(p_sig / max(p_noise, 1e-12))
    print(f"{n} samples analysed: peak {peak:.1f} Hz, SNR {snr:.1f} dB (300 Hz-5 kHz noise)")
    print(f"audio rms {np.sqrt(np.mean(x**2)):.0f}, carrier mean {data['carrier'].mean():.0f}, "
          f"density mean {data['density'].mean():.0f}/255")
    ok = abs(peak - 1000) <= 20 and snr >= 20
    print("== " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
