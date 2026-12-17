#!/usr/bin/env bash
# Compile-checks gridsetu_edge.ino on a PC (no ESP32 toolchain needed) against the REAL ArduinoJson
# and thin stubs for the ESP32 core, PubSubClient and PZEM004Tv30 (same signatures as those libraries).
# It proves the sketch parses and type-checks; it does not replace building it in the Arduino IDE.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; tmp="$(mktemp -d)"
git -c advice.detachedHead=false clone -q --depth 1 --branch v7.2.1 https://github.com/bblanchon/ArduinoJson.git "$tmp/ArduinoJson"
cp "$here/../gridsetu_edge/secrets.example.h" "$tmp/secrets.h"
cp "$here/../gridsetu_edge/gridsetu_edge.ino" "$tmp/edge.cpp"
g++ -std=gnu++17 -Wall -Wextra -Werror -fsyntax-only -I"$tmp" -I"$here/stubs" -I"$tmp/ArduinoJson/src" \
    -I"$here/../gridsetu_edge" "$tmp/edge.cpp"
echo "gridsetu_edge.ino: syntax and types OK"
