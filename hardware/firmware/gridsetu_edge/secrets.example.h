// Copy to secrets.h (git-ignored) and fill in. Generate keys with:
//   python -m hardware.bench.keys
#pragma once
#define WIFI_SSID "lab-network"
#define WIFI_PASS "change-me"
#define MQTT_HOST "192.168.1.10"   // the laptop running mosquitto
#define MQTT_PORT 1883
#define KEY_EDGE_CTL_HEX "0000000000000000000000000000000000000000000000000000000000000000"
#define KEY_HARNESS_HEX  "0000000000000000000000000000000000000000000000000000000000000000"
