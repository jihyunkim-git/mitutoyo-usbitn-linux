#!/usr/bin/env python3
"""Show the Mitutoyo gauge reading in large digits in a window, updated live,
and record the readings over time to a CSV file with the record button.

Talks to the USB-ITN cable through mitutoyo_read.py (same folder).
Run: python3 mitutoyo_gui.py   (close the window to stop)
Recordings are saved in the data/ folder next to this file.
"""
import csv
import queue
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path

import usb.core

from mitutoyo_read import ItnError, UsbItn

REFRESH_MS = 20  # how often the window picks up new readings
DATA_DIR = Path(__file__).resolve().parent / "data"
LIVE, STALE = "#3cff6e", "#555555"


def decimals(raw):
    """Digits after the decimal point in the cable's reply, e.g. '01A+00000.00' -> 2."""
    return len(raw.rsplit(".", 1)[1]) if "." in raw else 0


def reader(out, stop):
    """Read the gauge in the background.

    Puts (clock time, monotonic time, value text or None, status text) on out for every
    reply, stamped when the reply arrived, so a recording gets each reading's own time.
    """
    itn = None
    while not stop.is_set():
        try:
            if itn is None:
                itn = UsbItn()
            value, raw = itn.read_value()
            now, mono = datetime.now(), time.monotonic()
            # read_value waits for the cable (about 5 values per second), so read again right away
            if value is not None:
                out.put((now, mono, f"{value:.{decimals(raw)}f}", "측정 중 · " + now.strftime("%H:%M:%S")))
                continue
            if raw is None:
                status = "응답 없음 — 인디케이터 전원과 케이블 연결을 확인하세요"
            else:
                status = f"알 수 없는 응답: {raw!r}"
            out.put((now, mono, None, status))
        except (ItnError, usb.core.USBError) as e:
            out.put((datetime.now(), time.monotonic(), None, f"{e} — 다시 연결 시도 중"))
            if itn is not None:
                try:
                    itn.close()
                except usb.core.USBError:
                    pass
                itn = None
            stop.wait(1.0)
            continue
        stop.wait(0.2)  # no value this time: pause briefly instead of asking in a tight loop
    if itn is not None:
        try:
            itn.close()
        except usb.core.USBError:
            pass


class Recorder:
    """Writes readings to a new CSV file (time, elapsed_s, value_mm) while recording is on."""

    def __init__(self):
        self.file = None

    @property
    def on(self):
        return self.file is not None

    def start(self):
        DATA_DIR.mkdir(exist_ok=True)
        self.path = DATA_DIR / datetime.now().strftime("mitutoyo_%Y%m%d_%H%M%S.csv")
        self.file = open(self.path, "w", newline="")
        self.writer = csv.writer(self.file)
        self.writer.writerow(["time", "elapsed_s", "value_mm"])
        self.t0 = time.monotonic()
        self.count = 0

    def add(self, stamp, mono, text):
        if mono < self.t0:  # read before the button was pressed
            return
        self.writer.writerow([stamp.isoformat(timespec="milliseconds"), f"{mono - self.t0:.3f}", text])
        self.file.flush()  # keep the data even if the program is killed
        self.count += 1

    def stop(self):
        self.file.close()
        self.file = None


def main():
    root = tk.Tk()
    root.title("Mitutoyo 인디케이터")
    root.configure(bg="black")

    value_var = tk.StringVar(value="----")
    status_var = tk.StringVar(value="연결 중…")
    rec_var = tk.StringVar(value=f"저장 위치: {DATA_DIR}")
    recorder = Recorder()

    def toggle_record():
        if recorder.on:
            recorder.stop()
            rec_var.set(f"저장됨 ({recorder.count}개): {recorder.path}")
            rec_btn.config(text="● 기록 시작", bg="#333333", activebackground="#444444")
            return
        try:
            recorder.start()
        except OSError as e:
            rec_var.set(f"파일을 만들 수 없음: {e}")
            return
        rec_btn.config(text="■ 기록 정지", bg="#c0392b", activebackground="#e74c3c")

    row = tk.Frame(root, bg="black")
    row.pack(padx=30, pady=(20, 0))
    value_lbl = tk.Label(row, textvariable=value_var, font=("Monospace", 96, "bold"), fg=STALE, bg="black")
    value_lbl.pack(side="left")
    unit_lbl = tk.Label(row, text="mm", font=("Sans", 32), fg=STALE, bg="black")
    unit_lbl.pack(side="left", anchor="s", pady=(0, 24), padx=(10, 0))
    tk.Label(root, textvariable=status_var, font=("Sans", 14), fg="#aaaaaa", bg="black").pack(padx=30, pady=(0, 12))

    bottom = tk.Frame(root, bg="black")
    bottom.pack(padx=30, pady=(0, 20), fill="x")
    rec_btn = tk.Button(bottom, text="● 기록 시작", font=("Sans", 14), width=10, command=toggle_record,
                        fg="white", bg="#333333", activeforeground="white", activebackground="#444444")
    rec_btn.pack(side="left")
    tk.Label(bottom, textvariable=rec_var, font=("Sans", 12), fg="#aaaaaa", bg="black").pack(side="left", padx=(12, 0))

    results = queue.Queue()
    stop = threading.Event()
    worker = threading.Thread(target=reader, args=(results, stop), daemon=True)
    worker.start()

    def poll():
        latest = None
        while not results.empty():
            latest = results.get_nowait()
            stamp, mono, text, _ = latest
            if text is not None and recorder.on:
                recorder.add(stamp, mono, text)  # every reading, not only the one shown
        if latest:
            _, _, text, status = latest
            if text is not None:
                value_var.set(text)
            color = LIVE if text is not None else STALE  # grey = the number shown is not current
            value_lbl.config(fg=color)
            unit_lbl.config(fg=color)
            status_var.set(status)
        if recorder.on:
            rec_var.set(f"● 기록 중 · {recorder.count}개 · {time.monotonic() - recorder.t0:.0f}초")
        root.after(REFRESH_MS, poll)

    def on_close():
        if recorder.on:
            recorder.stop()
        stop.set()
        worker.join(timeout=2)  # let the reader hand the cable back to the keyboard driver
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    poll()
    root.mainloop()


if __name__ == "__main__":
    main()
