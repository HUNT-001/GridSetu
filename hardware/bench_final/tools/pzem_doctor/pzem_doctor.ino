// =====================================================================================
// PZEM DOCTOR for the GridSetu bench (ESP32-S3). Finds why the PZEM meters do not answer.
// No library needed. All relays stay OFF. Mains must be ON (the meters run off the mains).
//
// Every 5 s it tests the meter bus in BOTH wire orders (RX=40/TX=41 as wired, and swapped),
// asks addresses 0xF8 (any meter), 0x01, 0x02, 0x03, and prints a VERDICT with the fix.
//
// Commands (type the digit): 1, 2 or 3 = give the ONE meter on the bus address 0x01, 0x02 or 0x03.
//                            Only with exactly one meter's TX/RX connected.
// Read it on the Pi:  python3 -m serial.tools.miniterm /dev/ttyACM0 115200   (quit: Ctrl+])
// =====================================================================================
#include <Arduino.h>

static const uint8_t RELAY_PIN[8] = {4, 5, 6, 7, 15, 16, 17, 18};
static const uint8_t RELAY_OFF_LEVEL = HIGH;  // this bench's relay board closes on LOW, so HIGH = all relays off
struct Order { uint8_t rx, tx; const char *name; };
static const Order ORDERS[2] = {{40, 41, "AS WIRED (RX=GPIO40, TX=GPIO41)"},
                                {41, 40, "SWAPPED  (RX=GPIO41, TX=GPIO40)"}};
static const uint8_t ADDRS[4] = {0xF8, 0x01, 0x02, 0x03};

// results of the last scan: [order][address] 0 = no bytes, 1 = answers, 2 = garbled, 3 = own echo only
uint8_t echoSeen[2][4];   // 1 = the ESP32 heard (part of) its own request: TX and RX lines are connected
uint8_t result[2][4];
int goodOrder = 0;
bool lastEcho = false;

static uint16_t crc16(const uint8_t *d, int n) {
  uint16_t c = 0xFFFF;
  for (int i = 0; i < n; i++) {
    c ^= d[i];
    for (int b = 0; b < 8; b++) c = (c & 1) ? (c >> 1) ^ 0xA001 : c >> 1;
  }
  return c;
}

static void useOrder(int k) {
  Serial2.end();
  delay(20);
  Serial2.begin(9600, SERIAL_8N1, ORDERS[k].rx, ORDERS[k].tx);
  delay(60);
  while (Serial2.available()) Serial2.read();
}

// send a request, collect the reply (stops 40 ms after the last byte)
static int transact(const uint8_t *req, int n, uint8_t *resp, int maxLen, uint32_t waitMs) {
  while (Serial2.available()) Serial2.read();
  Serial2.write(req, n);
  Serial2.flush();
  uint32_t t0 = millis(), lastByte = millis();
  int got = 0;
  while (millis() - t0 < waitMs) {
    while (Serial2.available() && got < maxLen) { resp[got++] = Serial2.read(); lastByte = millis(); }
    if (got && millis() - lastByte > 40) break;
    delay(1);
  }
  return got;
}

static uint8_t readMeter(uint8_t addr) {
  uint8_t req[8] = {addr, 0x04, 0x00, 0x00, 0x00, 0x0A, 0, 0};   // read 10 input registers
  uint16_t c = crc16(req, 6); req[6] = c & 0xFF; req[7] = c >> 8;
  uint8_t r[64];
  int n = transact(req, 8, r, sizeof r, 400);
  Serial.printf("    address 0x%02X : ", addr);
  if (n == 0) { Serial.println("no bytes back"); return 0; }
  // Echo: the ESP32's own request (or most of it) comes back on RX. Look for the parts of the request a real
  // reply cannot contain: its start (address, function, 00 00) or its end (00 0A + checksum).
  bool echo = false;
  static const int WIN[3] = {0, 1, 4};
  for (int off = 0; off + 4 <= n && !echo; off++)
    for (int w = 0; w < 3 && !echo; w++)
      if (memcmp(r + off, req + WIN[w], 4) == 0) echo = true;
  // A real reply anywhere in what came back (after an echo, for example): addr, 0x04, 20 data bytes, CRC.
  // A meter asked at 0xF8 ("anyone") replies with its own address.
  for (int off = 0; off + 25 <= n; off++) {
    uint8_t *f = r + off;
    if (!((addr == 0xF8 || f[0] == addr) && f[1] == 0x04 && f[2] == 20)) continue;
    if (crc16(f, 23) != (uint16_t)(f[23] | (f[24] << 8))) continue;
    float v = ((f[3] << 8) | f[4]) / 10.0f;
    uint32_t pw = (uint32_t)((f[9] << 8) | f[10]) | ((uint32_t)((f[11] << 8) | f[12]) << 16);
    Serial.printf("ANSWERS   %.1f V   %.1f W", v, pw / 10.0f);
    if (addr == 0xF8) Serial.printf("   (asked at the any-meter address)");
    Serial.println(echo ? "   [but the ESP32 also hears its own request]" : "");
    lastEcho = echo;
    return 1;
  }
  lastEcho = echo;
  if (echo) {
    Serial.printf("hears ITS OWN request back (%d bytes):", n);
    for (int i = 0; i < n && i < 10; i++) Serial.printf(" %02X", r[i]);
    Serial.println();
    return 3;
  }
  Serial.printf("%d bytes but garbled:", n);
  for (int i = 0; i < n && i < 10; i++) Serial.printf(" %02X", r[i]);
  Serial.println();
  return 2;
}

// Does a meter answer at this address? (quiet: prints nothing)
static bool answersAt(uint8_t addr) {
  uint8_t req[8] = {addr, 0x04, 0x00, 0x00, 0x00, 0x0A, 0, 0};
  uint16_t c = crc16(req, 6); req[6] = c & 0xFF; req[7] = c >> 8;
  uint8_t r[64];
  int n = transact(req, 8, r, sizeof r, 400);
  for (int off = 0; off + 25 <= n; off++) {
    uint8_t *f = r + off;
    if (f[0] == addr && f[1] == 0x04 && f[2] == 20 && crc16(f, 23) == (uint16_t)(f[23] | (f[24] << 8))) return true;
  }
  return false;
}

// Write the address register (0x0002) of the meter reached at `target`. Returns true if it echoed the write.
static bool writeAddress(uint8_t target, uint8_t a) {
  uint8_t req[8] = {target, 0x06, 0x00, 0x02, 0x00, a, 0, 0};
  uint16_t c = crc16(req, 6); req[6] = c & 0xFF; req[7] = c >> 8;
  uint8_t r[32];
  int n = transact(req, 8, r, sizeof r, 600);
  for (int off = 0; off + 6 <= n; off++)
    if (r[off + 1] == 0x06 && r[off + 2] == 0x00 && r[off + 3] == 0x02 && r[off + 5] == a) return true;
  return false;
}

static void setAddress(uint8_t a) {
  Serial.printf("\n>>> Key received: give the ONE connected meter address 0x%02X ...\n", a);
  useOrder(goodOrder);
  if (answersAt(a)) { Serial.printf(">>> It already answers at 0x%02X. Nothing to change.\n", a); return; }
  static const uint8_t VIA[4] = {0xF8, 0x01, 0x02, 0x03};   // the general address, then its possible old addresses
  for (int i = 0; i < 4; i++) {
    if (VIA[i] == a) continue;
    bool echoed = writeAddress(VIA[i], a);
    delay(300);
    if (answersAt(a)) {
      Serial.printf(">>> DONE: the meter now answers at 0x%02X (changed via 0x%02X%s). It keeps this after power-off.\n",
                    a, VIA[i], echoed ? "" : ", no echo but verified");
      return;
    }
  }
  Serial.printf(">>> FAILED: the meter does not answer at 0x%02X. Is exactly ONE meter connected, with its mains on?\n", a);
}

static void verdict(int lineLevel) {
  bool any[2] = {false, false}, garbledF8 = false, echo = false, bytesAtAll = false;
  for (int k = 0; k < 2; k++)
    for (int i = 0; i < 4; i++) {
      if (result[k][i] == 1) any[k] = true;
      if (result[k][i] == 3 || echoSeen[k][i]) echo = true;
      if (result[k][i] != 0) bytesAtAll = true;
      if (i == 0 && result[k][i] == 2) garbledF8 = true;
    }
  bool addrOk = result[goodOrder][1] == 1 && result[goodOrder][2] == 1 && result[goodOrder][3] == 1;
  Serial.println("\n  VERDICT:");
  if (echo)
    Serial.println("  The ESP32 HEARS ITS OWN MESSAGE: something connects the TX line (GPIO41) to the RX line (GPIO40).\n"
                   "  Mains OFF. Usually the 4.7k resistor or a diode sits ACROSS the two bus rails. Fix: the 4.7k goes from the\n"
                   "  GPIO40 rail to 3V3; each diode goes from the GPIO40 rail to ONE meter's TX pin (band at the meter's TX);\n"
                   "  nothing may join the GPIO40 rail to the GPIO41 rail.");
  else if (addrOk && goodOrder == 0)
    Serial.println("  ALL GOOD. M1, M2 and M3 answer. Upload gridsetu_pi_bench.ino again and plug back into the Pi.");
  else if (any[1] && !any[0])
    Serial.println("  TX and RX ARE SWAPPED. Mains OFF, swap the two jumpers on GPIO 40 and GPIO 41, then test again.");
  else if (any[0] && !addrOk)
    Serial.println("  Wiring works. Some addresses are missing: with ONE meter connected, type 1, 2 or 3 (see the lines above).");
  else if (echo)
    Serial.println("  The ESP32 hears its own message: the RX and TX rails touch. Mains OFF, check the two rails/jumpers.");
  else if (garbledF8)
    Serial.println("  Several meters reply together at 0xF8: ADDRESSES NOT SET. Mains OFF, leave only ONE meter's TX/RX, mains ON, type 1.");
  else if (bytesAtAll)
    Serial.println("  Something replies but garbled: check GND shared between the ESP32 and every meter, and the 4.7k pull-up to 3V3.");
  else if (lineLevel == LOW)
    Serial.println("  RX line stuck LOW: a diode is the wrong way round, or the line touches GND. The band must face the meter's TX.");
  else
    Serial.println("  NOTHING COMES BACK. Mains OFF, then try ONE change at a time with ONE meter connected:\n"
                   "    1) diode: band leg to the meter's TX, plain leg in the GPIO40 rail\n"
                   "    2) TX/RX wires swapped at the METER's header (read the labels on the PZEM board)\n"
                   "    3) meters' \"5V\" pins to the ESP32's 5V pin (keep the 4.7k on 3V3)\n"
                   "    4) 230 V on the meter's L and N screw terminals");
}

void setup() {
  for (int r = 0; r < 8; ++r) { digitalWrite(RELAY_PIN[r], RELAY_OFF_LEVEL); pinMode(RELAY_PIN[r], OUTPUT); }
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== PZEM DOCTOR === relays off; mains must be ON. Type 1/2/3 to set an address (one meter only).");
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c >= '1' && c <= '3') setAddress(c - '0');
  }
  static uint32_t last = 0;
  if (millis() - last < 5000 && last != 0) return;
  last = millis();

  Serial2.end();
  pinMode(40, INPUT);
  delay(5);
  int lineLevel = digitalRead(40);
  Serial.printf("\n--- scan ---  GPIO40 (RX line) at rest: %s %s\n", lineLevel ? "HIGH" : "LOW",
                lineLevel ? "(correct)" : "(should be HIGH: pull-up missing, diode reversed, or short to GND)");
  for (int k = 0; k < 2; k++) {
    useOrder(k);
    Serial.printf("  %s\n", ORDERS[k].name);
    for (int i = 0; i < 4; i++) { result[k][i] = readMeter(ADDRS[i]); echoSeen[k][i] = lastEcho; }
  }
  goodOrder = 0;
  for (int i = 0; i < 4; i++) if (result[1][i] == 1 && result[0][i] != 1) goodOrder = 1;
  verdict(lineLevel);
}
