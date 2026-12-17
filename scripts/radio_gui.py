#!/usr/bin/env python3
"""UPduino AM radio - PC player with a window: tuning, band scan, volume, test tone, recording.

    python scripts/radio_gui.py             start on 700 kHz
    python scripts/radio_gui.py 1410        start on 1410 kHz
    python scripts/radio_gui.py --fb 1      if the comparator inputs are swapped (see --probe
                                            in scripts/radio.py)

Tuning: the -/+ buttons, Up/Down or Left/Right arrows (10 kHz), Page Up/Down (100 kHz), the
mouse wheel, or type a frequency and press Enter. Band scan: steps across 530-1700 kHz, reads the
carrier level on each channel and draws the band; click a bar to tune that station.

Uses the same link as scripts/radio.py (Link, Player): the FPGA build is unchanged. The scan's
level is the carrier average from rtl/dc_agc.sv, shown in dB above the channel's neighbours
(the median of the channels 20-60 kHz away on each side). The receiver's own noise floor is not
flat across the band (it rises about 9 dB from 530 kHz to a broad peak near 1000 kHz), so
comparing with the neighbours, not the whole band, is what makes a station stand out. A one-bit
front end has no absolute level: a channel reads how much of the comparator's input the station
is, so the scan compares channels with each other, not with a calibrated meter.
"""
import argparse
import ctypes
import os
import sys
import threading
import time
import tkinter as tk
import wave
from tkinter import filedialog, messagebox, ttk

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from radio import (BAND, DECIM, F_NOMINAL, Link, Player, find_port,  # noqa: E402
                   load_cal, save_cal)

CHANNELS = list(range(BAND[0], BAND[1] + 1, 10))  # 118 channels, 10 kHz apart
SETTLE_S = 0.20    # carrier average time constant is 2^10 / 23.4 kHz = 44 ms; 4.5 of them
READ_S = 0.15      # then average the carrier over this long (peaks are often only 1-2 dB)
NEAR = range(2, 7)  # neighbours 20-60 kHz away form the local floor
CAL_PERIOD_S = 10.0

# colors (light theme)
SURFACE = "#ffffff"
INK = "#191919"
INK2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
BAR = "#257de0"
BAR_HOVER = "#1757ac"
CRITICAL = "#dc3c3d"


def db(v):
    return 20.0 * np.log10(max(float(v), 1.0))


class Scanner(threading.Thread):
    """Steps the NCO across the band and records the carrier level (dB) of each channel."""

    def __init__(self, link, f_clk):
        super().__init__(daemon=True)
        self.link, self.f_clk = link, f_clk
        self.levels = [None] * len(CHANNELS)
        self.current = None  # index being measured
        self.stop = False
        self.done = False

    def run(self):
        for i, khz in enumerate(CHANNELS):
            if self.stop:
                break
            self.current = i
            self.link.send_tw(round(khz * 1e3 * 2**32 / self.f_clk))
            time.sleep(SETTLE_S)
            vals = []
            t_end = time.perf_counter() + READ_S
            while time.perf_counter() < t_end:
                vals.append(self.link.carrier)
                time.sleep(0.005)
            self.levels[i] = db(np.mean(vals))
        self.current = None
        self.done = True


class App:
    def __init__(self, root, args):
        self.root, self.args = root, args
        self.khz = min(max(args.khz, BAND[0]), BAND[1])
        self.f_clk = load_cal()
        self.link = None
        self.player = None
        self.wav = None
        self.scanner = None
        self.scan_levels = None  # last finished (or stopped) scan, dB per channel
        self.cal_thread = None
        self.last_cal = time.time()
        self.hover = None
        self.closing = False
        self.volume = args.volume  # mirrored here so worker threads never touch Tk
        self.notices = []  # (kind, message) posted by worker threads, shown by _tick

        root.title("UPduino AM radio")
        root.configure(bg=SURFACE)
        root.minsize(760, 480)
        self._build()
        self._bind_keys()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.status_var.set("Connecting to the board...")
        threading.Thread(target=self._connect, daemon=True).start()
        root.after(50, self._tick)

    # ---------------------------------------------------------------- layout
    def _build(self):
        style = ttk.Style()
        style.configure("TFrame", background=SURFACE)
        style.configure("TLabel", background=SURFACE, foreground=INK)
        style.configure("Dim.TLabel", background=SURFACE, foreground=INK2)
        style.configure("TCheckbutton", background=SURFACE)
        style.configure("Horizontal.TScale", background=SURFACE)

        top = ttk.Frame(self.root, padding=(16, 12, 16, 4))
        top.pack(fill="x")
        ttk.Button(top, text="- 10", width=6, command=lambda: self.step(-10)).pack(side="left")
        self.freq_lbl = tk.Label(top, text="", font=("Consolas", 36, "bold"), fg=INK, bg=SURFACE,
                                 width=9, anchor="e")
        self.freq_lbl.pack(side="left", padx=(8, 0))
        ttk.Label(top, text="kHz", font=("Segoe UI", 14), style="Dim.TLabel").pack(
            side="left", anchor="s", pady=(0, 10), padx=(4, 8))
        ttk.Button(top, text="+ 10", width=6, command=lambda: self.step(10)).pack(side="left")

        go = ttk.Frame(top)
        go.pack(side="right")
        ttk.Label(go, text="Go to", style="Dim.TLabel").pack(side="left", padx=(0, 6))
        self.entry = ttk.Entry(go, width=7, font=("Segoe UI", 11))
        self.entry.pack(side="left")
        self.entry.bind("<Return>", lambda e: self.goto())
        ttk.Label(go, text="kHz", style="Dim.TLabel").pack(side="left", padx=(4, 8))
        ttk.Button(go, text="Tune", command=self.goto).pack(side="left")

        ctl = ttk.Frame(self.root, padding=(16, 4, 16, 8))
        ctl.pack(fill="x")
        ttk.Label(ctl, text="Volume", style="Dim.TLabel").pack(side="left")
        self.vol = tk.DoubleVar(value=100 * self.args.volume)
        ttk.Scale(ctl, from_=0, to=400, variable=self.vol, length=180,
                  command=lambda v: self._set_volume()).pack(side="left", padx=(6, 4))
        self.vol_lbl = ttk.Label(ctl, width=5, style="Dim.TLabel")
        self.vol_lbl.pack(side="left")
        self.test_var = tk.BooleanVar(value=self.args.test)
        ttk.Checkbutton(ctl, text="Test tone (1 kHz)", variable=self.test_var,
                        command=self._set_test).pack(side="left", padx=(16, 0))
        self.rec_btn = ttk.Button(ctl, text="Record...", command=self.toggle_record)
        self.rec_btn.pack(side="right")
        self._set_volume()

        scan_bar = ttk.Frame(self.root, padding=(16, 8, 16, 0))
        scan_bar.pack(fill="x")
        ttk.Label(scan_bar, text="Band scan", font=("Segoe UI", 11, "bold")).pack(side="left")
        self.scan_info = ttk.Label(scan_bar, style="Dim.TLabel")
        self.scan_info.pack(side="left", padx=(12, 0))
        self.scan_btn = ttk.Button(scan_bar, text="Scan band", command=self.toggle_scan)
        self.scan_btn.pack(side="right")

        self.canvas = tk.Canvas(self.root, bg=SURFACE, highlightthickness=0, height=240)
        self.canvas.pack(fill="both", expand=True, padx=16, pady=(4, 8))
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", lambda e: self._set_hover(None))
        self.canvas.bind("<Button-1>", self._on_click)

        sb = tk.Frame(self.root, bg="#f9f9f9")
        sb.pack(fill="x", side="bottom")
        self.status_var = tk.StringVar()
        tk.Label(sb, textvariable=self.status_var, bg="#f9f9f9", fg=INK2, anchor="w",
                 font=("Consolas", 10)).pack(side="left", fill="x", expand=True, padx=12, pady=4)
        self.clip_lbl = tk.Label(sb, text="", bg="#f9f9f9", fg=CRITICAL,
                                 font=("Segoe UI", 10, "bold"))
        self.clip_lbl.pack(side="right", padx=12)
        self._show_freq()

    def _bind_keys(self):
        r = self.root
        for key, d in (("<Up>", 10), ("<Right>", 10), ("<Down>", -10), ("<Left>", -10),
                       ("<Prior>", 100), ("<Next>", -100)):
            r.bind(key, lambda e, d=d: None if e.widget is self.entry else self.step(d))
        r.bind("<MouseWheel>", lambda e: self.step(10 if e.delta > 0 else -10))

    # ---------------------------------------------------------------- board
    def _connect(self):
        port = self.args.port or find_port()
        if not port:
            return self._fail("No UPduino found (FTDI 0403:6014). Is it plugged in?")
        try:
            link = Link(port)
        except Exception as e:  # port busy, driver error, ...
            return self._fail(f"Could not open {port}: {e}\n\nIs scripts/radio.py or the "
                              "Radiant programmer still using the board?")
        link.send_tw(self._tw(self.khz))
        link.send_test(self.args.test)
        t0 = time.time()
        while link.frames < 10:
            if time.time() - t0 > 3:
                link.close()
                return self._fail(f"No audio frames from the board on {port}. Is the radio "
                                  "build programmed (make bit MILESTONE=3, make prog)?")
            time.sleep(0.05)
        link.send_fb(self.args.fb)
        f_m = link.measure_clock()
        if f_m and abs(f_m / F_NOMINAL - 1) < 0.15:
            self.f_clk = f_m
            save_cal(f_m)
        link.send_tw(self._tw(self.khz))
        self.link = link
        self.last_cal = time.time()
        if not self.args.no_audio:
            try:
                self.player = Player(self.f_clk / DECIM, self.volume)
            except Exception as e:
                self.notices.append(("warning", f"Could not open the sound output: {e}"))

    def _fail(self, msg):
        self.notices.append(("error", msg))

    def _tw(self, khz):
        return round(khz * 1e3 * 2**32 / self.f_clk)

    def _calibrate(self):
        f_meas = self.link.measure_clock()
        if f_meas and abs(f_meas / F_NOMINAL - 1) < 0.15 and abs(f_meas / self.f_clk - 1) > 50e-6:
            self.f_clk = f_meas
            if not self.scanner:
                self.link.send_tw(self._tw(self.khz))
            if self.player:
                self.player.fs_in = f_meas / DECIM
            save_cal(f_meas)

    # ---------------------------------------------------------------- controls
    def tune(self, khz):
        self.khz = min(max(int(khz), BAND[0]), BAND[1])
        self._show_freq()
        if self.link and not self.scanner:
            self.link.send_tw(self._tw(self.khz))
        self.draw()

    def step(self, d):
        if self.scanner:
            return
        span = BAND[1] - BAND[0] + 10
        self.tune(BAND[0] + (self.khz + d - BAND[0]) % span)  # wrap around the band

    def goto(self):
        try:
            self.tune(int(float(self.entry.get())))
        except ValueError:
            self.root.bell()
        self.entry.delete(0, "end")
        self.root.focus_set()

    def _show_freq(self):
        self.freq_lbl.configure(text=f"{self.khz:,}".replace(",", " "))

    def _set_volume(self):
        v = self.vol.get()
        self.vol_lbl.configure(text=f"{v:3.0f} %")
        self.volume = v / 100
        if self.player:
            self.player.volume = self.volume

    def _set_test(self):
        if self.link:
            self.link.send_test(self.test_var.get())

    def toggle_record(self):
        if self.wav:
            self.wav.close()
            self.wav = None
            self.rec_btn.configure(text="Record...")
            return
        path = filedialog.asksaveasfilename(
            title="Record to", defaultextension=".wav", filetypes=[("WAV audio", "*.wav")],
            initialfile=f"am_{self.khz}kHz_{time.strftime('%Y%m%d_%H%M%S')}.wav")
        if not path:
            return
        w = wave.open(path, "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(round(self.f_clk / DECIM)))
        self.wav = w
        self.rec_btn.configure(text="Stop recording")

    def toggle_scan(self):
        if not self.link:
            return
        if self.scanner:
            self.scanner.stop = True
            return
        if self.cal_thread and self.cal_thread.is_alive():
            self.root.after(200, self.toggle_scan)  # let the clock measurement finish first
            return
        self.scanner = Scanner(self.link, self.f_clk)
        self.scanner.start()
        self.scan_btn.configure(text="Stop scan")

    def _scan_finished(self):
        lv = self.scanner.levels
        if any(v is not None for v in lv):
            self.scan_levels = lv
        self.scanner = None
        self.scan_btn.configure(text="Scan band")
        self.link.send_tw(self._tw(self.khz))  # back to the station we were on
        if self.player:
            self.player.buf = self.player.buf[:0]  # don't play the scan's leftovers

    # ---------------------------------------------------------------- main loop
    def _tick(self):
        if self.closing:
            return
        while self.notices:
            kind, msg = self.notices.pop(0)
            if kind == "error":
                messagebox.showerror("UPduino AM radio", msg)
                self.close()
                return
            messagebox.showwarning("UPduino AM radio", msg)
        link = self.link
        if link:
            if not link.running:
                self._fail("Lost the connection to the board (USB unplugged?).")
                self.root.after(40, self._tick)  # the next tick shows the message and closes
                return
            s = link.take_audio()
            if len(s):
                if self.player and not self.scanner:  # mute while scanning
                    self.player.push(s)
                if self.wav:
                    self.wav.writeframes(s.astype("<i2").tobytes())
            if self.scanner and self.scanner.done:
                self._scan_finished()
            if (time.time() - self.last_cal > CAL_PERIOD_S and not self.scanner
                    and not (self.cal_thread and self.cal_thread.is_alive())):
                self.last_cal = time.time()
                self.cal_thread = threading.Thread(target=self._calibrate, daemon=True)
                self.cal_thread.start()
            self._update_status()
            if self.scanner:
                self.draw()
        self.root.after(40, self._tick)

    def _update_status(self):
        lk = self.link
        parts = [f"carrier {db(lk.carrier):5.1f} dB",
                 f"density {100 * lk.density / 255:4.1f} %",
                 f"clock {self.f_clk / 1e6:9.5f} MHz",
                 f"drops {lk.dropped}  bad {lk.bad}"]
        if self.player:
            parts.append(f"buf {self.player.buffered_ms():4.0f} ms")
        if self.wav:
            parts.append("REC")
        self.status_var.set("  |  ".join(parts))
        self.clip_lbl.configure(text="CLIP" if lk.clip else "")
        if self.scanner:
            i = self.scanner.current
            n = sum(v is not None for v in self.scanner.levels)
            self.scan_info.configure(
                text=f"measuring {CHANNELS[i] if i is not None else ''} kHz  "
                     f"({n}/{len(CHANNELS)}, about {(len(CHANNELS) - n) * (SETTLE_S + READ_S):.0f} s"
                     " left; audio muted)")
        elif self.scan_levels:
            self.scan_info.configure(text="click a bar to tune that channel")
        else:
            self.scan_info.configure(
                text=f"measures every channel in about "
                     f"{len(CHANNELS) * (SETTLE_S + READ_S):.0f} s")

    # ---------------------------------------------------------------- band chart
    def _geom(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        left, right, top, bottom = 44, 8, 20, 26
        return left, top, max(w - left - right, 10), max(h - top - bottom, 10)

    def _levels(self):
        return self.scanner.levels if self.scanner else self.scan_levels

    def draw(self):
        c = self.canvas
        c.delete("all")
        x0, y0, pw, ph = self._geom()
        n = len(CHANNELS)
        slot = pw / n
        lv = self._levels()
        have = [v for v in (lv or []) if v is not None]
        above = self._above_neighbours(lv)
        peak = max([a for a in above if a is not None] or [0.0])
        step = 1 if peak <= 5 else 2 if peak <= 10 else 5 if peak <= 25 else 10
        top_db = max(3.0, step * np.ceil(peak / step))

        def ypos(d):
            return y0 + ph - ph * d / top_db

        # grid and y axis (dB above the neighbouring channels)
        for d in np.arange(0, top_db + 0.01, step):
            y = ypos(d)
            c.create_line(x0, y, x0 + pw, y, fill=AXIS if d == 0 else GRID)
            c.create_text(x0 - 6, y, text=f"{d:.0f}", anchor="e", fill=INK2, font=("Segoe UI", 8))
        c.create_text(x0 - 6, y0 - 2, text="dB", anchor="se", fill=INK2, font=("Segoe UI", 8))
        # x axis labels
        for khz in range(600, BAND[1] + 1, 100):
            x = x0 + (CHANNELS.index(khz) + 0.5) * slot
            c.create_line(x, y0 + ph, x, y0 + ph + 4, fill=AXIS)
            c.create_text(x, y0 + ph + 6, text=str(khz), anchor="n", fill=INK2,
                          font=("Segoe UI", 8))

        # bars, with a gap between neighbours
        gap = 2 if slot >= 5 else 1
        for i, a in enumerate(above):
            if a is None:
                continue
            xa = x0 + i * slot + gap / 2
            xb = x0 + (i + 1) * slot - gap / 2
            yt = min(ypos(a), y0 + ph - 1)
            c.create_rectangle(xa, yt, xb, y0 + ph, fill=BAR_HOVER if i == self.hover else BAR,
                               outline="")

        # the channel being measured
        if self.scanner and self.scanner.current is not None:
            x = x0 + (self.scanner.current + 0.5) * slot
            c.create_line(x, y0, x, y0 + ph, fill=INK2, dash=(2, 3))

        # the tuned channel
        if not self.scanner:
            i = CHANNELS.index(self.khz) if self.khz in CHANNELS else None
            if i is None:  # off the 10 kHz grid
                x = x0 + ((self.khz - BAND[0]) / 10 + 0.5) * slot
            else:
                x = x0 + (i + 0.5) * slot
            c.tag_lower(c.create_line(x, y0, x, y0 + ph, fill=INK, width=1))  # behind the bars
            c.create_text(x + 4, y0 + 2, text=f"{self.khz} kHz", anchor="nw", fill=INK,
                          font=("Segoe UI", 8, "bold"))

        if not have and not self.scanner:
            c.create_text(x0 + pw / 2, y0 + ph / 2, fill=INK2, font=("Segoe UI", 10),
                          text="Press Scan band to measure every channel.\n"
                               "Bars show each channel's carrier level in dB above its "
                               "neighbours.")

        # hover tooltip
        if self.hover is not None and above[self.hover] is not None:
            i = self.hover
            xm = x0 + (i + 0.5) * slot
            txt = f"{CHANNELS[i]} kHz   {above[i]:.1f} dB above neighbours"
            t = c.create_text(0, 0, text=txt, anchor="nw", fill=INK, font=("Segoe UI", 9))
            bx = c.bbox(t)
            tw, th = bx[2] - bx[0], bx[3] - bx[1]
            tx = min(max(xm - tw / 2, x0), x0 + pw - tw)
            ty = y0 + 4
            c.coords(t, tx, ty)
            r = c.create_rectangle(tx - 6, ty - 3, tx + tw + 6, ty + th + 3, fill=SURFACE,
                                   outline=AXIS)
            c.tag_raise(t, r)

    @staticmethod
    def _above_neighbours(lv):
        """dB above the local floor: the median of the measured channels 20-60 kHz away."""
        n = len(CHANNELS)
        if not lv:
            return [None] * n
        out = []
        for i, v in enumerate(lv):
            near = [lv[j] for d in NEAR for j in (i - d, i + d) if 0 <= j < n and lv[j] is not None]
            out.append(None if v is None else max(v - float(np.median(near)), 0.0) if near else 0.0)
        return out

    def _index_at(self, x):
        x0, _, pw, _ = self._geom()
        i = int((x - x0) // (pw / len(CHANNELS)))
        return i if 0 <= i < len(CHANNELS) else None

    def _set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self.draw()

    def _on_motion(self, e):
        lv = self._levels()
        i = self._index_at(e.x)
        self._set_hover(i if lv and i is not None and lv[i] is not None else None)

    def _on_click(self, e):
        i = self._index_at(e.x)
        if i is not None and not self.scanner:
            self.tune(CHANNELS[i])

    # ---------------------------------------------------------------- shutdown
    def close(self):
        if self.closing:
            return
        self.closing = True
        if self.scanner:
            self.scanner.stop = True
            self.scanner.join(timeout=1)
        if self.player:
            self.player.close()
        if self.wav:
            self.wav.close()
        if self.link:
            try:
                self.link.send_test(False)
            except Exception:
                pass
            self.link.close()
        self.root.destroy()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("khz", nargs="?", type=int, default=700)
    ap.add_argument("--port")
    ap.add_argument("--test", action="store_true", help="start with the test transmitter on")
    ap.add_argument("--volume", type=float, default=0.8)
    ap.add_argument("--no-audio", action="store_true", help="don't play the audio")
    ap.add_argument("--fb", type=int, choices=[0, 1], default=0,
                    help="1 if the comparator inputs are swapped (feedback inverted)")
    a = ap.parse_args()
    try:  # sharp text on high-DPI Windows displays
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    App(root, a)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
