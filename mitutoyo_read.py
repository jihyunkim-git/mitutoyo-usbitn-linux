#!/usr/bin/env python3
"""Read a Mitutoyo Digimatic gauge through the USB-ITN cable (USB 0fe7:4001) on Linux.

The cable normally acts as a USB keyboard: press its DATA button and it types the value.
This script switches the cable to command mode and asks for a value itself, so nobody
has to press the button. The protocol follows rabryan/pytuyo (MIT):
https://github.com/rabryan/pytuyo

Needs pyusb (sudo apt install python3-usb) and access to the USB device (udev rule:
SUBSYSTEM=="usb", ATTRS{idVendor}=="0fe7", ATTRS{idProduct}=="4001", MODE="0660", GROUP="plugdev").

Examples:
  python3 mitutoyo_read.py                      # one reading
  python3 mitutoyo_read.py -n 0 -i 0.5          # every 0.5 s until Ctrl+C
  python3 mitutoyo_read.py -n 100 --csv out.csv # 100 readings, also saved to CSV
  python3 mitutoyo_read.py --raw                # show the cable's raw replies
"""
import argparse
import csv
import re
import sys
import time
from datetime import datetime

import usb.core
import usb.util

VID, PID = 0x0FE7, 0x4001
ETIMEDOUT = 110
BUSY = "918"  # the cable's reply while it is not ready for the next reading yet
NUMBER_AT_END = re.compile(r"[+-]?\d+(?:\.\d+)?$")


class ItnError(Exception):
    """The cable can't be opened (not plugged in, or no permission)."""


class UsbItn:
    def __init__(self):
        dev = usb.core.find(idVendor=VID, idProduct=PID)
        if dev is None:
            raise ItnError("USB-ITN 케이블을 찾을 수 없음 (lsusb에 0fe7:4001이 보여야 함)")
        try:
            # Take the cable away from the keyboard driver, then switch it to command mode.
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
            dev.reset()
            if dev.is_kernel_driver_active(0):
                dev.detach_kernel_driver(0)
            dev.set_configuration(1)
            usb.util.claim_interface(dev, 0)
            dev.ctrl_transfer(0x40, 0x01, 0xA5A5, 0, None)
            dev.ctrl_transfer(0xC0, 0x02, 0, 0, 1)
        except usb.core.USBError as e:
            if e.errno == 13:
                raise ItnError("USB 장치 접근 권한 없음: udev 규칙 추가 후 케이블을 다시 꽂으세요")
            raise
        self.dev = dev
        self.ep = dev.get_active_configuration()[(0, 0)][0]
        self.buf = bytearray()

    def close(self):
        usb.util.dispose_resources(self.dev)
        try:
            self.dev.attach_kernel_driver(0)  # hand it back to the keyboard driver
        except usb.core.USBError:
            pass

    def request(self, cmd, timeout=1.0):
        """Send an ASCII command and return the reply line (without CR), or None on timeout."""
        self.buf.clear()
        self.dev.ctrl_transfer(0x40, 0x03, 0, 0, cmd.encode("ascii") + b"\r")
        end = time.monotonic() + timeout
        while True:
            i = self.buf.find(b"\r")
            if i >= 0:
                line = bytes(self.buf[:i]).decode("ascii", "replace")
                del self.buf[: i + 1]
                return line
            left = end - time.monotonic()
            if left <= 0:
                return None
            try:
                data = self.ep.read(self.ep.wMaxPacketSize, max(1, int(left * 1000)))
            except usb.core.USBError as e:
                if e.errno == ETIMEDOUT:
                    continue
                raise
            self.buf.extend(b for b in data if b)  # drop any zero padding

    def read_value(self, timeout=1.0):
        """Ask the gauge for one value. Returns (value or None, raw reply).

        The cable gives a new value only about every 0.18 s and answers "918" (busy)
        in between, so on "918" this asks again until a value comes or timeout passes.
        """
        end = time.monotonic() + timeout
        while True:
            line = self.request("1", max(0.05, end - time.monotonic()))
            if line != BUSY or time.monotonic() >= end:
                break
            time.sleep(0.02)
        if line is None:
            return None, None
        # A value reply looks like "01A+00012.345": the number is at the end.
        m = NUMBER_AT_END.search(line) if line.startswith("0") else None
        return (float(m.group()) if m else None), line


def main():
    ap = argparse.ArgumentParser(description="Read a Mitutoyo gauge through the USB-ITN cable")
    ap.add_argument("-n", "--count", type=int, default=1, help="number of readings; 0 = until Ctrl+C (default 1)")
    ap.add_argument("-i", "--interval", type=float, default=0.5, help="seconds between readings (default 0.5)")
    ap.add_argument("--csv", help="also write readings to this CSV file")
    ap.add_argument("--raw", action="store_true", help="also print the cable's raw replies")
    args = ap.parse_args()

    try:
        itn = UsbItn()
    except ItnError as e:
        sys.exit(str(e))
    out = writer = None
    try:
        if args.raw:
            print(f"device info: {itn.request('V')!r}", file=sys.stderr)
        if args.csv:
            out = open(args.csv, "w", newline="")
            writer = csv.writer(out)
            writer.writerow(["time", "value", "raw"])

        n = 0
        while args.count == 0 or n < args.count:
            start = time.monotonic()
            stamp = datetime.now().isoformat(timespec="milliseconds")
            value, raw = itn.read_value()
            if raw is None:
                print(f"{stamp}  응답 없음 (인디케이터 전원과 케이블 연결 확인)", file=sys.stderr)
            elif value is None:
                print(f"{stamp}  알 수 없는 응답: {raw!r}", file=sys.stderr)
            else:
                print(f"{stamp}  {value}" + (f"   raw={raw!r}" if args.raw else ""), flush=True)
            if writer:
                writer.writerow([stamp, "" if value is None else value, raw or ""])
                out.flush()
            n += 1
            if args.count == 0 or n < args.count:
                time.sleep(max(0.0, args.interval - (time.monotonic() - start)))
    except KeyboardInterrupt:
        pass
    finally:
        if out:
            out.close()
        itn.close()


if __name__ == "__main__":
    main()
