#!/bin/sh
# Print the ESP32-S3 serial port, picked by USB vendor ID (names are not reliable on macOS:
# a CH343 UART bridge shows up as /dev/cu.usbmodem<serial>, same prefix as the native USB port).
#   esp_port.sh native -> Espressif USB-Serial/JTAG (VID 303A), used for upload
#   esp_port.sh uart   -> USB-UART bridge: WCH CH34x (1A86), Silabs CP210x (10C4), FTDI (0403), used for the monitor
case "$1" in
  native) vids="0x303A" ;;
  uart)   vids="0x1A86 0x10C4 0x0403" ;;
  *) echo "usage: $0 native|uart" >&2; exit 2 ;;
esac
port=$(arduino-cli board list --format json | python3 -c '
import json, sys
vids = sys.argv[1].upper().split()
for p in json.load(sys.stdin).get("detected_ports", []):
    port = p["port"]
    if port.get("properties", {}).get("vid", "").upper() in vids and port["address"].startswith("/dev/cu."):
        print(port["address"]); break
' "$vids")
if [ -z "$port" ]; then
  echo "esp_port.sh: no $1 port found (check the cable; run task 'M1: list boards')" >&2
  exit 1
fi
echo "$port"
