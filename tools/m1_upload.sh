#!/usr/bin/env bash
# Compile and upload one M1 sketch with the same board settings as tools/m1_compile.sh.
# Releases the port held by the tmux serial page first, then reconnects it afterwards.
#   tools/m1_upload.sh learn/m1/examples/m1_lab6_mqtt
set -u

FQBN="esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=opi,FlashSize=16M"
# Serial pane to release before upload: the competition workspace first, then the practice one.
# Found by pane role "serial" (event workspace: right-top pane of page 0) or a window named serial.
SERIAL_PAGE=""
for s in topgun-event topgun-m1; do
  tmux has-session -t "$s" 2>/dev/null || continue
  SERIAL_PAGE="$(tmux list-panes -s -t "$s" -F '#{@role} #{pane_id}' | awk '$1=="serial"{print $2; exit}')"
  [ -z "$SERIAL_PAGE" ] && tmux list-windows -t "$s" -F "#W" | grep -qx serial && SERIAL_PAGE="$s:serial"
  [ -n "$SERIAL_PAGE" ] && break
done
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [ "$#" -ne 1 ] || [ ! -d "$1" ]; then
  echo "usage: $0 <sketch folder>" >&2
  exit 2
fi
SKETCH="$1"
# Board by folder name: *_wroom = classic ESP32 WROOM DevKit (USB-UART chip), otherwise ESP32-S3 (native USB)
PORTKIND=native
case "${SKETCH%/}" in
  *_wroom) FQBN="esp32:esp32:esp32"; PORTKIND=uart ;;
esac

echo "== compile: $SKETCH"
arduino-cli compile --fqbn "$FQBN" "$SKETCH" || { echo "compile failed: nothing uploaded, port not released"; exit 1; }

PORT="$("$ROOT/.vscode/esp_port.sh" "$PORTKIND")" || exit 1

has_page=0
if [ -n "$SERIAL_PAGE" ]; then
  has_page=1
  tmux send-keys -t "$SERIAL_PAGE" C-c
  sleep 1
fi

reconnect() {
  [ "$has_page" = 1 ] || return 0
  sleep 2
  tmux send-keys -t "$SERIAL_PAGE" Enter
}

if command -v lsof >/dev/null 2>&1 && holder="$(lsof "$PORT" 2>/dev/null)" && [ -n "$holder" ]; then
  echo "$holder"
  echo "another program holds $PORT: if it is serial-monitor, close Serial Monitor or Plotter in Arduino IDE and run again"
  reconnect
  exit 1
fi

echo "== upload: $PORT"
arduino-cli upload --fqbn "$FQBN" -p "$PORT" "$SKETCH"
code=$?
reconnect
[ "$code" = 0 ] && echo "== upload OK: see the serial pane" || echo "== upload FAILED (exit $code)"
exit "$code"
