#!/bin/sh
# Compile one M1 sketch for ESP32-S3 N16R8 with the same Tools settings as Arduino IDE.
# Compile only: never uploads (the owner uploads from Arduino IDE after review).
# Usage: tools/m1_compile.sh <sketch-folder>
# Exit code = arduino-cli's exit code (2 = wrong usage).
FQBN="esp32:esp32:esp32s3:CDCOnBoot=cdc,PSRAM=opi,FlashSize=16M"

if [ "$#" -ne 1 ] || [ ! -d "$1" ]; then
  echo "usage: $0 <sketch-folder>" >&2
  exit 2
fi

case "${1%/}" in *_wroom) FQBN="esp32:esp32:esp32" ;; esac  # classic ESP32 WROOM DevKit
exec arduino-cli compile -b "$FQBN" "$1"
