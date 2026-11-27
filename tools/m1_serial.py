#!/usr/bin/env python3
"""Line-based serial terminal for M1, like Arduino IDE's Serial Monitor.

Starts disconnected so the port stays free for uploads.
  Enter   connect, or reconnect after the board resets
  text    sent to the board with a newline after you press Enter
  Ctrl+C  release the port before uploading in Arduino IDE
  Ctrl+D  quit

Lines received from the board go to tools/m1-serial.log. Lines you type are not logged.

While connected, the tmux status bar says so, and a sound and message warn when Arduino IDE
starts compiling or uploading. Compiles run through tools/m1_compile.sh do not trigger the warning.
"""
import argparse
import codecs
import datetime
import pathlib
import subprocess
import sys
import threading

try:
    import readline  # noqa: F401  (arrow-up history for input())
except ImportError:
    pass

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print("pyserial not found: run .venv/bin/pip install pyserial, then start again")
    sys.exit(3)

LOG = pathlib.Path(__file__).with_name("m1-serial.log")
# Espressif native USB first, then common USB-UART bridges.
USB_VIDS = (0x303A, 0x1A86, 0x10C4, 0x0403)


def process_running(pattern):
    try:
        return subprocess.run(["pgrep", "-f", pattern], capture_output=True).returncode == 0
    except OSError:
        return False


def upload_watch(stop):
    """Warn once per build when Arduino IDE compiles or uploads while we hold the port."""
    warned = False
    while not stop.wait(1):
        building = process_running("xtensa-esp32s3-elf|esptool") and not process_running("arduino-cli compile")
        if building and not warned:
            print("\n[WARNING: Arduino IDE is compiling or uploading. Press Ctrl+C now to release the port]", flush=True)
            sys.stdout.write("\a")
            sys.stdout.flush()
            try:
                subprocess.Popen(["afplay", "/System/Library/Sounds/Sosumi.aiff"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                pass
        warned = building


def status_bar(connected):
    try:
        if connected:
            subprocess.run(["tmux", "set-option", "status-right-length", "60"], capture_output=True)
            subprocess.run(["tmux", "set-option", "status-right", "SERIAL connected: Ctrl+C before upload "], capture_output=True)
        else:
            subprocess.run(["tmux", "set-option", "-u", "status-right"], capture_output=True)
    except OSError:
        pass


def find_port():
    ports = list_ports.comports()
    for vid in USB_VIDS:
        for p in ports:
            if p.vid == vid:
                return p.device
    return None


def reader(ser, log, stop, lost):
    buf = b""
    # Keeps a UTF-8 character split across reads (slow UART at 9600 cuts Thai 3-byte chars) until it is complete.
    dec = codecs.getincrementaldecoder("utf-8")("replace")
    while not stop.is_set():
        try:
            chunk = ser.read(ser.in_waiting or 1)
        except (serial.SerialException, OSError, TypeError):
            lost.set()
            print("\n[board disconnected: press Enter to reconnect]", flush=True)
            return
        if not chunk:
            continue
        sys.stdout.write(dec.decode(chunk))
        sys.stdout.flush()
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            now = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
            log.write(f"{now} {line.decode('utf-8', 'replace').rstrip()}\n")
            log.flush()


def connect(url, baud):
    ser = serial.serial_for_url(url, baudrate=baud, timeout=0.2, do_not_open=True)
    # Keep both lines low on open so the ESP32-S3 is not pushed into reset or download mode.
    ser.dtr = False
    ser.rts = False
    # Without this a second program could open the port and both would lose data.
    ser.exclusive = True
    ser.open()
    return ser


def session(url, baud, log):
    """Run one connection. Return when the port is released or lost."""
    try:
        ser = connect(url, baud)
    except (serial.SerialException, OSError) as e:
        print(f"[cannot open {url}: {e}]\n[close Serial Monitor or Plotter in Arduino IDE, wait for any upload, then press Enter]")
        return
    print(f"[connected to {url} at {baud}: type a command and press Enter, Ctrl+C before upload]")
    stop, lost = threading.Event(), threading.Event()
    t = threading.Thread(target=reader, args=(ser, log, stop, lost), daemon=True)
    t.start()
    threading.Thread(target=upload_watch, args=(stop,), daemon=True).start()
    status_bar(True)
    try:
        while True:
            text = input()
            if lost.is_set():
                break
            ser.write(text.encode("utf-8") + b"\n")
    except KeyboardInterrupt:
        print("\n[port released: upload now, then press Enter here]")
    except (serial.SerialException, OSError):
        print("\n[board disconnected: press Enter to reconnect]")
    finally:
        status_bar(False)
        stop.set()
        t.join(1)
        ser.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", help="default: detect the board by USB vendor ID")
    ap.add_argument("--baud", type=int, default=115200)
    args = ap.parse_args()

    print("M1 serial: Enter to connect, Ctrl+D to quit")
    with LOG.open("w", encoding="utf-8") as log:
        while True:
            try:
                input()
            except KeyboardInterrupt:
                print("[not connected: the port is free]")
                continue
            except EOFError:
                return
            url = args.port or find_port()
            if not url:
                print("[board not found: check the USB cable, then press Enter]")
                continue
            try:
                session(url, args.baud, log)
            except EOFError:
                return


if __name__ == "__main__":
    main()
