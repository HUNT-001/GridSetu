// Set the address of ONE PZEM-004T v3 meter. Run it once per meter, before the bench is wired.
//
// All three meters leave the factory answering on the same default address, so on the shared bench bus
// they would talk over each other. The bench firmware expects M1 = 0x01, M2 = 0x02, M3 = 0x03.
//
// The meter's measuring side is powered from the mains (screws L and N), not from USB, so it only answers
// while its mains terminals are live. Do this at the lab bench with the supervisor present:
//   1. Everything unplugged: connect ONE meter only. TTL side: 5V -> ESP32 3V3, GND -> GND,
//      meter TX -> GPIO 16 with a 4.7k pull-up to 3V3, meter RX -> GPIO 17. Mains side: L and N screws only.
//   2. Close the terminal cover, connect USB, open the serial monitor at 115200 baud (line ending: Newline).
//   3. Switch the mains on. Wait for "found". Type 1, 2 or 3 and press Enter.
//   4. Mains off, unplug, put a label (M1, M2 or M3) on the meter, connect the next one.
//
// Library: PZEM004Tv30 (Jakub Mandula). Board: "ESP32 Dev Module".

#include <Arduino.h>
#include <PZEM004Tv30.h>

PZEM004Tv30 meter(Serial2, 16, 17);  // no address given: the general address, answered by any single meter

static void report() {
  float v = meter.voltage();
  if (isnan(v)) {
    Serial.println("no answer: mains off, a wire loose, or TX and RX swapped");
    return;
  }
  Serial.printf("found: address 0x%02X, %.1f V\n", meter.readAddress(), v);
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("PZEM address tool: connect ONE meter only, then type 1, 2 or 3");
}

void loop() {
  static uint32_t last = 0;
  if (Serial.available()) {
    int c = Serial.read();
    if (c >= '1' && c <= '3') {
      if (isnan(meter.voltage())) {
        Serial.println("no meter answering, address not changed");
      } else {
        bool ok = meter.setAddress(c - '0');
        Serial.printf("set to M%c: %s\n", c, ok ? "done, label this meter now" : "FAILED, try again");
        if (ok) {            // the library now only talks to the new address: restart so that the next
          delay(500);        // "found" line is a fresh check, and the next meter is found too
          ESP.restart();
        }
      }
    }
  }
  if (millis() - last > 3000) {
    last = millis();
    report();
  }
}
