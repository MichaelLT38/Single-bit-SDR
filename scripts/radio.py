#!/usr/bin/env python3
"""UPduino AM radio - PC player. Plays the FPGA's audio on this computer and tunes the radio.

    python scripts/radio.py                 start on 700 kHz
    python scripts/radio.py 1410            start on 1410 kHz
    python scripts/radio.py --test          start with the built-in test transmitter on (1 kHz)
    python scripts/radio.py --record a.wav  also save the audio to a WAV file
    python scripts/radio.py --probe         check the comparator front end and exit

Keys:  Up/Right +10 kHz   Down/Left -10 kHz   f type a frequency   t test transmitter on/off
       + / - volume       q quit

How it works: the FPGA (MILESTONE 2-4 build) streams 23.4 kHz audio frames over the board's USB
cable at 3 Mbaud (see rtl/pc_link.sv). The app measures the board's real clock (it sends a burst
of 0x00 bytes, timed by the USB chip's crystal, and the FPGA counts its clocks while the line is
low) and sends the NCO tuning word computed from that clock, so tuning is right even when the
board runs on its internal oscillator. Close this app before running make prog.
"""
import argparse
import collections
import msvcrt
import os
import sys
import threading
import time
import wave

import numpy as np
import serial
import serial.tools.list_ports

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ftdi_reset import reset_ft232h  # noqa: E402

BAUD = 3_000_000
FRAME_LEN = 137
SAMPLES_PER_FRAME = 64
DECIM = 2048
F_NOMINAL = 48_000_000
BAND = (530, 1700)
CAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build",
                        "clock_cal.txt")


def find_port():
    for p in serial.tools.list_ports.comports():
        if p.vid == 0x0403 and p.pid == 0x6014:
            return p.device
    return None


class Link:
    """Serial link: parses frames in a thread and keeps the latest status."""

    def __init__(self, port):
        reset_ft232h()  # the programmer may have left the FT232H in MPSSE mode
        self.ser = serial.Serial()
        self.ser.port, self.ser.baudrate = port, BAUD
        self.ser.timeout, self.ser.write_timeout = 0.1, 1.0
        self.ser.dtr = False  # DTR# drives the flash chip select: keep it inactive
        self.ser.rts = False
        self.ser.open()
        self.ser.reset_input_buffer()
        self.lock = threading.Lock()
        self.audio = []  # list of int16 arrays not yet taken by the player
        self.carrier = 0
        self.density = 128
        self.clip = False
        self.test_on = False
        self.frames = 0
        self.bad = 0
        self.dropped = 0
        self.samples = 0  # including dropped frames
        self.t_first = None
        self.t_open = None
        self.t_last = None
        self.points = collections.deque(maxlen=60000)  # (arrival time, sample count)
        self.meter_parts = {}   # clock-meter bytes of the frame group being assembled
        self.meters = []        # (arrival time of the snapshot frame, 24-bit value)
        self.write_lock = threading.Lock()
        self.last_count = None
        self.running = True
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()

    def _reader(self):
        buf = bytearray()
        while self.running:
            try:
                chunk = self.ser.read(4096)
            except serial.SerialException:
                self.running = False
                break
            if not chunk:
                continue
            now = time.perf_counter()
            buf += chunk
            while True:
                i = buf.find(b"\xA5\x5A")
                if i < 0:
                    del buf[:-1]
                    break
                if len(buf) - i < FRAME_LEN:
                    del buf[:i]
                    break
                frame = bytes(buf[i:i + FRAME_LEN])
                if np.bitwise_xor.reduce(np.frombuffer(frame[:136], np.uint8)) != frame[136]:
                    self.bad += 1
                    del buf[:i + 1]  # not a real frame start; resynchronize
                    continue
                del buf[:i + FRAME_LEN]
                self._frame(frame, now)

    def _frame(self, f, now):
        count = f[2]
        samples = np.frombuffer(f[8:136], dtype=">i2").astype(np.int16)
        with self.lock:
            if self.last_count is not None:
                missed = (count - self.last_count - 1) & 0xFF
                self.dropped += missed
                self.samples += missed * SAMPLES_PER_FRAME
            self.last_count = count
            # Clock measurement starts 1 s in: the first reads return data that queued up
            # before the port was opened, which would make the rate look too high.
            if self.t_first is None:
                if self.t_open is None:
                    self.t_open = now
                elif now - self.t_open > 1.0:
                    self.t_first, self.samples = now, 0
            else:
                self.samples += SAMPLES_PER_FRAME
                self.points.append((now, self.samples))
            self.t_last = now
            self.frames += 1
            self.carrier = (f[3] << 8) | f[4]
            self.density = f[5]
            self.clip = bool(f[6] & 0x80)
            self.test_on = bool(f[6] & 0x40)
            # clock meter: count % 4 = 0, 1, 2 carry the snapshot's bytes 2, 1, 0
            slot = count & 3
            if slot == 0:
                self.meter_parts = {"t": now, 0: f[7]}
            elif slot in (1, 2) and slot - 1 in self.meter_parts:
                self.meter_parts[slot] = f[7]
                if slot == 2:
                    p = self.meter_parts
                    self.meters.append((p["t"], (p[0] << 16) | (p[1] << 8) | p[2]))
                    del self.meters[:-50]
            else:
                self.meter_parts = {}
            self.audio.append(samples)

    def take_audio(self):
        with self.lock:
            a, self.audio = self.audio, []
        return np.concatenate(a) if a else np.zeros(0, np.int16)

    def sample_rate(self, min_span=5.0):
        """Measured audio sample rate (board clock / 2048), or None until enough data.

        USB delivers the frames in bursts, so the rate is the slope of a straight-line fit
        through every frame's (arrival time, sample count), which averages the bursts out."""
        with self.lock:
            if len(self.points) < 100:
                return None
            pts = np.array(self.points)
        span = pts[-1, 0] - pts[0, 0]
        if span < min_span:
            return None
        return float(np.polyfit(pts[:, 0] - pts[0, 0], pts[:, 1], 1)[0])

    def measured_span(self):
        with self.lock:
            return self.points[-1][0] - self.points[0][0] if len(self.points) > 1 else 0.0

    def _write(self, data):
        with self.write_lock:
            self.ser.write(data)

    def send_tw(self, tw):
        self._write(b"T" + int(tw).to_bytes(4, "big"))

    def send_test(self, on):
        self._write(b"E" + bytes([1 if on else 0]))

    def _meter_at(self, after=None, before=None, timeout=1.0):
        """A clock-meter value whose snapshot frame arrived after/before the given time."""
        t_end = time.perf_counter() + timeout
        while time.perf_counter() < t_end:
            with self.lock:
                for t, v in reversed(self.meters):
                    if (after is None or t > after) and (before is None or t < before):
                        return v
            time.sleep(0.01)
        return None

    def measure_clock(self, n=40000):
        """Board clock in Hz, measured against the FT232H's crystal (see rtl/pc_link.sv)."""
        with self.write_lock:
            t0 = time.perf_counter()
            v1 = self._meter_at(before=t0, timeout=0.5)
            if v1 is None:
                return None
            self.ser.write(bytes(n))  # n x 0x00: each holds the line low for 9 bit times
            self.ser.flush()
            t_done = time.perf_counter() + n * 10 / BAUD + 0.05
        time.sleep(max(0.0, t_done - time.perf_counter()))
        v2 = self._meter_at(after=t_done + 0.03, timeout=1.0)
        if v2 is None:
            return None
        low_clocks = (v2 - v1) % (1 << 24)
        return low_clocks * BAUD / (9 * n)

    def send_bias(self, level):
        """Test-pin idle level 0..4 (0/25/50/75/100 % high): shifts +IN's bias through R5."""
        self._write(b"B" + bytes([level]))

    def send_fb(self, mode):
        """Feedback mode: 0 normal, 1 inverted, 2 force low, 3 force high."""
        self._write(b"F" + bytes([mode]))

    def density_now(self, settle=0.3):
        """Average bit density (0..1) of the frames arriving after a short settle time."""
        time.sleep(settle)
        vals = []
        t_end = time.time() + 0.3
        while time.time() < t_end:
            vals.append(self.density)
            time.sleep(0.01)
        return sum(vals) / len(vals) / 255.0

    def close(self):
        self.running = False
        self.thread.join(timeout=1)
        self.ser.close()


class Player:
    """Resamples the board's audio rate to the sound card's and plays it."""

    def __init__(self, fs_in, volume):
        import sounddevice as sd
        self.fs_in = fs_in
        self.volume = volume
        self.lock = threading.Lock()
        self.buf = np.zeros(0, np.float32)
        self.pos = 0.0
        self.underruns = 0
        dev = sd.query_devices(kind="output")
        self.fs_out = int(dev["default_samplerate"])
        self.target = int(0.15 * fs_in)  # aim for 150 ms of buffered input
        self.stream = sd.OutputStream(samplerate=self.fs_out, channels=1, dtype="float32",
                                      callback=self._callback, blocksize=1024)
        self.stream.start()

    def push(self, samples):
        with self.lock:
            self.buf = np.concatenate([self.buf, samples.astype(np.float32) / 32768.0])
            if len(self.buf) > 4 * self.target:  # far behind (e.g. after a pause): skip ahead
                self.buf = self.buf[-self.target:]
                self.pos = 0.0

    def buffered_ms(self):
        with self.lock:
            return 1000.0 * len(self.buf) / self.fs_in

    def _callback(self, out, frames, time_info, status):
        with self.lock:
            # resampling ratio, nudged by up to 0.5 % to hold the buffer near its target
            fill_err = (len(self.buf) - self.target) / max(self.target, 1)
            step = self.fs_in / self.fs_out * (1.0 + 0.005 * np.clip(fill_err, -1, 1))
            idx = self.pos + step * np.arange(frames)
            if len(self.buf) < 2 or idx[-1] + 1 >= len(self.buf):
                out[:, 0] = 0.0
                self.underruns += 1
                return
            i0 = idx.astype(np.int64)
            frac = (idx - i0).astype(np.float32)
            y = self.buf[i0] * (1 - frac) + self.buf[i0 + 1] * frac
            out[:, 0] = np.clip(y * self.volume, -1.0, 1.0)
            end = self.pos + step * frames
            used = int(end)
            self.buf = self.buf[used:]
            self.pos = end - used

    def close(self):
        self.stream.stop()
        self.stream.close()


def load_cal():
    try:
        with open(CAL_FILE) as f:
            return float(f.read().strip())
    except (OSError, ValueError):
        return float(F_NOMINAL)


def save_cal(f_clk):
    os.makedirs(os.path.dirname(CAL_FILE), exist_ok=True)
    with open(CAL_FILE, "w") as f:
        f.write(f"{f_clk:.1f}\n")


def read_key():
    """Non-blocking key read on Windows. Returns a name or None."""
    if not msvcrt.kbhit():
        return None
    ch = msvcrt.getwch()
    if ch in ("\x00", "\xe0"):
        code = msvcrt.getwch()
        return {"H": "up", "P": "down", "M": "right", "K": "left"}.get(code)
    return ch


def probe(link):
    """Diagnose the comparator front end by forcing the feedback pin (which drives -IN)."""
    names = {2: "fb forced LOW  (-IN -> 0 V)  ", 3: "fb forced HIGH (-IN -> 3.3 V)",
             0: "normal feedback              ", 1: "inverted feedback            "}
    d = {}
    for mode in (2, 3, 0, 1):
        link.send_fb(mode)
        d[mode] = link.density_now()
        print(f"  {names[mode]}: bit density {100 * d[mode]:5.1f} %")
    link.send_fb(0)
    link.close()
    print()
    lo, hi = d[2], d[3]
    if lo > 0.9 and hi > 0.9:
        print("The FPGA always reads 1: the comparator output is not reaching gpio_21 (UPduino\n"
              "position 39), or U1 is unpowered, or U1 pin 8 (SHDN) is not tied to GND, which\n"
              "leaves the output floating (the FPGA pin has a pull-up). Check U1 pin 6 -> gpio_21,\n"
              "pin 7 = 3.3 V, pins 4 and 8 = GND.")
    elif lo < 0.1 and hi < 0.1:
        print("The FPGA always reads 0: U1 pin 6 may be shorted to GND, or +IN is near 0 V\n"
              "(check R2/R3: U1 pin 3 should sit at about 1.65 V).")
    elif lo > 0.9 and hi < 0.1:
        print("The comparator answers the feedback correctly, so U1, its output wire and the\n"
              "fb_out -> R4 -> -IN path all work.")
        if 0.25 < d[0] < 0.75:
            print("Normal feedback settles near 50 %: the front end is healthy.")
        elif 0.25 < d[1] < 0.75:
            print("Only INVERTED feedback settles near 50 %: +IN and -IN are swapped. Swap the\n"
                  "wires on U1 pins 2 and 3, or run the app with --fb 1.")
        else:
            print("Neither polarity settles near 50 %: check C2 (220 pF on -IN) and R4 (10 k).")
    elif lo < 0.1 and hi > 0.9:
        print("The comparator answers backwards: +IN and -IN are swapped. Swap the wires on\n"
              "U1 pins 2 and 3, or run the app with --fb 1.")
    else:
        print("The comparator does not follow the feedback: check R4 (gpio_19 = UPduino\n"
              "position 37 -> U1 pin 2) and that U1 pin 3 sits at about 1.65 V.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("khz", nargs="?", type=int, default=700)
    ap.add_argument("--port")
    ap.add_argument("--test", action="store_true", help="turn the test transmitter on")
    ap.add_argument("--record", metavar="WAV", help="also save the audio to this file")
    ap.add_argument("--volume", type=float, default=0.8)
    ap.add_argument("--no-audio", action="store_true", help="don't play (e.g. only --record)")
    ap.add_argument("--seconds", type=float, default=0, help="quit after this many seconds")
    ap.add_argument("--probe", action="store_true", help="check the comparator front end")
    ap.add_argument("--fb", type=int, choices=[0, 1], default=0,
                    help="1 if the comparator inputs are swapped (feedback inverted)")
    a = ap.parse_args()

    port = a.port or find_port()
    if not port:
        print("No UPduino found (FTDI 0403:6014). Is it plugged in?")
        return 1
    link = Link(port)
    khz = min(max(a.khz, BAND[0]), BAND[1])
    f_clk = load_cal()
    link.send_tw(round(khz * 1e3 * 2**32 / f_clk))
    link.send_test(a.test)

    # wait for the first frames
    t0 = time.time()
    while link.frames < 10:
        if time.time() - t0 > 3:
            print(f"No audio frames from the board on {port}. Is the radio build programmed "
                  "(make bit MILESTONE=3, make prog)?")
            link.close()
            return 1
        time.sleep(0.05)

    if a.probe:
        return probe(link)
    link.send_fb(a.fb)
    f_m = link.measure_clock()
    if f_m and abs(f_m / F_NOMINAL - 1) < 0.15:
        f_clk = f_m
        save_cal(f_clk)
        link.send_tw(round(khz * 1e3 * 2**32 / f_clk))
    else:
        print("warning: could not measure the board clock; tuning may be off")

    player = None if a.no_audio else Player(f_clk / DECIM, a.volume)
    wav = None
    if a.record:
        wav = wave.open(a.record, "wb")
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(round(f_clk / DECIM)))

    print(f"UPduino AM radio on {port}.  Up/Down: tune   f: frequency   t: test tone   "
          "+/-: volume   q: quit")
    last_cal = time.time()
    test = a.test
    t_start = time.time()
    try:
        while link.running:
            s = link.take_audio()
            if len(s):
                if player:
                    player.push(s)
                if wav:
                    wav.writeframes(s.astype("<i2").tobytes())

            # clock calibration every 10 s (the internal oscillator drifts with temperature);
            # retune if the clock moved by more than 50 ppm (65 Hz at 1290 kHz)
            if time.time() - last_cal > 10.0:
                last_cal = time.time()
                f_meas = link.measure_clock()
                if f_meas and abs(f_meas / F_NOMINAL - 1) < 0.15 and \
                        abs(f_meas / f_clk - 1) > 50e-6:
                    f_clk = f_meas
                    link.send_tw(round(khz * 1e3 * 2**32 / f_clk))
                    if player:
                        player.fs_in = f_clk / DECIM
                    save_cal(f_clk)

            k = read_key()
            if k in ("q", "Q", "\x1b"):
                break
            if k in ("up", "right", "down", "left"):
                khz += 10 if k in ("up", "right") else -10
                khz = BAND[0] + (khz - BAND[0]) % (BAND[1] - BAND[0] + 10)  # wrap
                link.send_tw(round(khz * 1e3 * 2**32 / f_clk))
            elif k in ("t", "T"):
                test = not test
                link.send_test(test)
            elif k in ("+", "="):
                if player:
                    player.volume = min(player.volume * 1.25, 8.0)
            elif k == "-":
                if player:
                    player.volume /= 1.25
            elif k in ("f", "F"):
                sys.stdout.write("\nfrequency in kHz: ")
                sys.stdout.flush()
                try:
                    khz = min(max(int(input()), BAND[0]), BAND[1])
                    link.send_tw(round(khz * 1e3 * 2**32 / f_clk))
                except ValueError:
                    pass

            level_db = 20 * np.log10(max(link.carrier, 1))
            status = (f"\r{khz:5d} kHz | carrier {level_db:5.1f} dB | density "
                      f"{100 * link.density / 255:4.1f} % | clock {f_clk / 1e6:9.5f} MHz | "
                      f"{'CLIP ' if link.clip else '     '}{'TEST ' if link.test_on else '     '}"
                      f"| drops {link.dropped} bad {link.bad}"
                      + (f" | buf {player.buffered_ms():4.0f} ms" if player else ""))
            sys.stdout.write(status + "   ")
            sys.stdout.flush()
            if a.seconds and time.time() - t_start > a.seconds:
                break
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        print()
        if player:
            player.close()
        if wav:
            wav.close()
        link.send_test(False)
        link.close()
    print(f"frames {link.frames}, dropped {link.dropped}, bad {link.bad}, "
          f"clock {f_clk / 1e6:.5f} MHz")
    return 0


if __name__ == "__main__":
    sys.exit(main())
