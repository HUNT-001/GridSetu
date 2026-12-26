// GridSetu bench edge device - ESP32-S3 DevKitC-1 (Arduino board: "ESP32S3 Dev Module")
// MEASURED, BENCH SCALE 1:1000. 1 bench second = 1 simulated minute (60x time compression).
//
// What this firmware does
//   * Drives the 8-channel relay board (active low) and reads three PZEM-004T v3 meters.
//   * Executes ONLY signed commands (HMAC-SHA256, same format as src/gridsetu/security.py):
//     unsigned, unknown-key, altered, stale, future-dated and replayed commands are rejected and
//     change nothing.
//   * Emulates the DISCOM breaker: P1 above 300 W for 30 s opens R1+R2 for 60 s (a "trip").
//   * Watchdog: no valid controller heartbeat for 5 s -> safe state (all Tier-3 loads on,
//     critical load back on the grid). The controller cannot leave homes switched off.
//   * Supply-loss interlock: if M1 goes silent while R1+R2 are closed (E-stop, MCB or RCCB opened,
//     or G1 lost), every relay latches OFF and stays off until a signed harness "reset". Releasing
//     the E-stop therefore never restarts the loads by itself. LED steady off = latched.
//   * Household override buttons B1..B3 force that group on for 60 s, whatever the controller says.
//   * Stamps every command, relay change and relief with esp_timer microseconds.
//
// Wiring: hardware page, section 6 (steps A1-A5 low voltage, B1-B16 mains). Relay VCC = ESP32 VIN (5 V),
// JD-VCC = adapter G1 (jumper removed). PZEM TTL from 3.3 V, each TX via a Schottky diode, 4.7k pull-up on RX2.
//
// Libraries (Arduino Library Manager): PubSubClient 2.8 (Nick O'Leary), ArduinoJson 7.x
// (Benoit Blanchon), PZEM004Tv30 1.1.x (Jakub Mandula). Board: "ESP32S3 Dev Module", core 2.x or 3.x.
// Copy secrets.example.h to secrets.h and fill it in. secrets.h is never committed.

#include <Arduino.h>
#include <ArduinoJson.h>
#include <PZEM004Tv30.h>
#include <PubSubClient.h>
#include <WiFi.h>
#include <esp_timer.h>
#include <sys/time.h>
#include <time.h>

#include "mbedtls/md.h"
#include "gs_sign.h"
#include "secrets.h"  // WIFI_SSID, WIFI_PASS, MQTT_HOST, MQTT_PORT, KEY_EDGE_CTL_HEX, KEY_HARNESS_HEX

// ---------------- pins (match the wiring list on the hardware page) ----------------
static const uint8_t RELAY_PIN[8] = {4, 5, 6, 7, 15, 16, 17, 18};      // R1..R8 = IN1..IN8 (module 1, wires C02-C09)
static const uint8_t BTN_PIN[3] = {1, 2, 42};                          // B1..B3, internal pull-ups, press = GND
#ifdef RGB_BUILTIN
static const uint8_t LED_PIN = RGB_BUILTIN;   // the DevKitC-1's RGB LED (digitalWrite drives it white/off)
#else
static const uint8_t LED_PIN = 2;
#endif
static const uint8_t PZEM_RX = 40, PZEM_TX = 41;                        // UART2 (any GPIO on the S3)

enum { R1 = 0, R2, R3, R4, R5, R6, R7, R8 };

// ---------------- bench constants ----------------
static const float LIMIT_W = 300.0f;            // feeder limit (300 kW / 1000)
static const uint32_t TRIP_AFTER_MS = 30000;    // overload this long -> trip
static const uint32_t TRIP_HOLD_MS = 60000;     // breaker stays open this long
static const uint32_t HB_TIMEOUT_MS = 5000;     // watchdog
static const uint32_t OVERRIDE_MS = 60000;      // button override length
static const double MAX_AGE_S = 30.0, MAX_FUTURE_S = 5.0;

static const char *T_CMD = "gridsetu/bench/cmd";
static const char *T_TEL = "gridsetu/bench/telemetry";
static const char *T_EVT = "gridsetu/bench/event";

// ---------------- state ----------------
WiFiClient net;
PubSubClient mqtt(net);
PZEM004Tv30 m1(Serial2, PZEM_RX, PZEM_TX, 0x01);  // transformer / feeder
PZEM004Tv30 m2(Serial2, PZEM_RX, PZEM_TX, 0x02);  // critical circuit (lab UPS socket, L8)
PZEM004Tv30 m3(Serial2, PZEM_RX, PZEM_TX, 0x03);  // Tier-3 sub-bus

uint8_t keyCtl[32], keyHar[32];
size_t keyCtlLen = 0, keyHarLen = 0;
long long lastSeqCtl = 0, lastSeqHar = 0;
char nonceRing[64][25];
int nonceHead = 0;

bool relayOn[8];
float p1 = NAN, p2 = NAN, p3 = NAN, v1 = NAN;
uint32_t overSinceMs = 0, tripUntilMs = 0, lastHbMs = 0, overrideUntil[3] = {0, 0, 0};
bool tripped = false, safeMode = true, everHeartbeat = false;
// Supply-loss interlock: once M1 has answered, losing it while R1+R2 are closed means the E-stop,
// MCB or RCCB opened (or G1 died). Every relay is then latched OFF until a signed harness "reset",
// so releasing the E-stop never restarts the loads by itself. Not armed until M1 has answered once
// (so the low-voltage-only Tier 1 build still works).
bool supplyLatched = false, m1Seen = false;
uint8_t m1Miss = 0;
uint32_t feedClosedMs = 0;   // a PZEM needs about a second to start after R1+R2 close
uint32_t trips = 0, rejected = 0, accepted = 0;
double hbEpoch = 0;   // epoch from heartbeat when SNTP is unavailable
int64_t hbUs = 0;

char markCall[GS_MAX_STR + 1] = "";
float markTarget = 0;
int64_t markUs = 0;

// ---------------- helpers ----------------
static int64_t nowUs() { return esp_timer_get_time(); }

static double nowEpoch() {
  time_t t = time(nullptr);
  if (t > 1700000000) {
    struct timeval tv;
    gettimeofday(&tv, nullptr);
    return tv.tv_sec + tv.tv_usec / 1e6;
  }
  if (hbEpoch > 0) return hbEpoch + (nowUs() - hbUs) / 1e6;
  return 0;  // unknown
}

static size_t hexToBytes(const char *hex, uint8_t *out, size_t cap) {
  size_t n = strlen(hex) / 2;
  if (n > cap) n = cap;
  for (size_t i = 0; i < n; ++i) {
    char b[3] = {hex[2 * i], hex[2 * i + 1], 0};
    out[i] = (uint8_t)strtoul(b, nullptr, 16);
  }
  return n;
}

static void publishEvent(JsonDocument &d) {
  d["t_us"] = nowUs();
  d["epoch"] = nowEpoch();
  char buf[384];
  size_t n = serializeJson(d, buf, sizeof buf);
  mqtt.publish(T_EVT, (const uint8_t *)buf, n, false);
}

static void setRelay(int r, bool on, int64_t cmdUs, const char *why) {
  if (relayOn[r] == on) return;
  digitalWrite(RELAY_PIN[r], on ? LOW : HIGH);  // active low: LOW energises the coil
  relayOn[r] = on;
  if (on && (r == R1 || r == R2)) feedClosedMs = millis();
  JsonDocument d;
  d["ev"] = "relay";
  char name[4];
  snprintf(name, sizeof name, "R%d", r + 1);
  d["r"] = name;
  d["on"] = on ? 1 : 0;
  d["why"] = why;
  d["cmd_us"] = cmdUs;      // when the command arrived (0 for local actions)
  d["act_us"] = nowUs();    // when the pin was written
  publishEvent(d);
}

static void rejectEvent(const char *reason, const char *kid) {
  rejected++;
  JsonDocument d;
  d["ev"] = "cmd_rejected";
  d["reason"] = reason;
  d["key_id"] = kid ? kid : "";
  publishEvent(d);
}

static bool nonceSeen(const char *n) {
  for (int i = 0; i < 64; ++i)
    if (strcmp(nonceRing[i], n) == 0) return true;
  return false;
}

static void rememberNonce(const char *n) {
  strncpy(nonceRing[nonceHead], n, 24);
  nonceRing[nonceHead][24] = 0;
  nonceHead = (nonceHead + 1) % 64;
}

static int relayIndex(const char *t) {
  if (t[0] == 'R' && t[1] >= '1' && t[1] <= '8' && t[2] == 0) return t[1] - '1';
  return -1;
}

// ---------------- command handling ----------------
static void handleCommand(byte *raw, unsigned int len) {
  int64_t rxUs = nowUs();
  JsonDocument env;
  if (deserializeJson(env, raw, len)) return rejectEvent("malformed", nullptr);
  if (!env["sig"].is<const char *>() || !env["payload"].is<JsonObject>())
    return rejectEvent("unsigned", nullptr);

  const char *kid = env["key_id"] | "";
  const uint8_t *key = nullptr;
  size_t keyLen = 0;
  long long *lastSeq = nullptr;
  bool isCtl = strcmp(kid, "edge-ctl-01") == 0, isHar = strcmp(kid, "harness-01") == 0;
  if (isCtl) { key = keyCtl; keyLen = keyCtlLen; lastSeq = &lastSeqCtl; }
  else if (isHar) { key = keyHar; keyLen = keyHarLen; lastSeq = &lastSeqHar; }
  else return rejectEvent("unknown key", kid);

  if (!env["ts"].is<double>() || !env["seq"].is<long long>() || !env["nonce"].is<const char *>())
    return rejectEvent("malformed", kid);
  double ts = env["ts"].as<double>();
  long long seq = env["seq"].as<long long>();
  const char *nonce = env["nonce"];

  // Rebuild the canonical payload; only flat string/int fields are accepted.
  gs_payload p = {};
  for (JsonPair kv : env["payload"].as<JsonObject>()) {
    int r;
    if (kv.value().is<long long>()) r = gs_add_int(&p, kv.key().c_str(), kv.value().as<long long>());
    else if (kv.value().is<const char *>()) r = gs_add_str(&p, kv.key().c_str(), kv.value().as<const char *>());
    else r = -1;
    if (r) return rejectEvent("malformed", kid);
  }
  char msg[512];
  int ml = gs_mac_message(kid, ts, seq, nonce, &p, msg, sizeof msg);
  if (ml < 0) return rejectEvent("malformed", kid);
  uint8_t dig[32];
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), key, keyLen, (const uint8_t *)msg, ml, dig);
  char hex[65];
  gs_to_hex(dig, 32, hex);
  if (!gs_hex_equal(hex, env["sig"].as<const char *>())) return rejectEvent("bad signature", kid);

  JsonObject pl = env["payload"].as<JsonObject>();
  const char *cmd = pl["cmd"] | "";
  double now = nowEpoch();
  bool clockKnown = now > 0;
  // First heartbeat with no SNTP: trust its time once (documented limitation), then check freshness.
  if (!clockKnown && !(isCtl && strcmp(cmd, "heartbeat") == 0)) return rejectEvent("no clock", kid);
  if (clockKnown) {
    if (now - ts > MAX_AGE_S) return rejectEvent("stale", kid);
    if (ts - now > MAX_FUTURE_S) return rejectEvent("from the future", kid);
  }
  if (seq <= *lastSeq || nonceSeen(nonce)) return rejectEvent("replay", kid);
  *lastSeq = seq;
  rememberNonce(nonce);
  accepted++;

  const char *target = pl["target"] | "";
  long long value = pl["value"] | 0LL;

  JsonDocument ack;
  ack["ev"] = "cmd_accepted";
  ack["key_id"] = kid;
  ack["seq"] = seq;
  ack["cmd"] = cmd;
  ack["target"] = target;
  ack["rx_us"] = rxUs;
  publishEvent(ack);

  if (strcmp(cmd, "heartbeat") == 0 && isCtl) {
    if (!clockKnown || time(nullptr) < 1700000000) { hbEpoch = ts; hbUs = rxUs; }
    lastHbMs = millis();
    everHeartbeat = true;
    if (safeMode) {
      safeMode = false;
      JsonDocument d;
      d["ev"] = "watchdog_resume";
      publishEvent(d);
    }
    return;
  }
  if (strcmp(cmd, "mark") == 0 && isCtl) {  // start a relief timer for an ADMS call
    strncpy(markCall, target, GS_MAX_STR);
    markTarget = (float)value;
    markUs = rxUs;
    return;
  }
  if (supplyLatched && !(strcmp(cmd, "reset") == 0 && isHar))
    return rejectEvent("supply lost: harness reset needed", kid);
  if (strcmp(cmd, "set") == 0 && isHar && strcmp(target, "FEED") == 0) {  // grid-loss test (H3, H4)
    setRelay(R1, value != 0, rxUs, "harness grid loss");
    setRelay(R2, value != 0, rxUs, "harness grid loss");
    return;
  }
  if (strcmp(cmd, "set") == 0) {
    int r = relayIndex(target);
    // controller may switch R3..R6; harness may switch R7, R8 (the evening profile)
    bool allowed = (isCtl && r >= R3 && r <= R6) || (isHar && (r == R7 || r == R8));
    if (!allowed) return rejectEvent("target not allowed for key", kid);
    if (isCtl && safeMode) return rejectEvent("watchdog safe state", kid);
    if (isCtl && r >= R4 && r <= R6 && value == 0 && millis() < overrideUntil[r - R4])
      return rejectEvent("household override", kid);
    setRelay(r, value != 0, rxUs, isCtl ? "controller" : "harness");
    return;
  }
  if (strcmp(cmd, "reset") == 0 && isHar) {  // start of a run: clear counters, close the feeder
    trips = 0; rejected = 0; accepted = 0; tripped = false; overSinceMs = 0;
    supplyLatched = false; m1Miss = 0;   // deliberate re-arm after a supply loss
    for (int r = R1; r <= R6; ++r) setRelay(r, true, rxUs, "reset");
    setRelay(R7, false, rxUs, "reset");
    setRelay(R8, false, rxUs, "reset");
    return;
  }
  rejectEvent("unknown command", kid);
}

static void onMessage(char *topic, byte *payload, unsigned int len) {
  if (strcmp(topic, T_CMD) == 0) handleCommand(payload, len);
}

// ---------------- protection, watchdog, buttons ----------------
static void protection() {
  uint32_t ms = millis();
  if (supplyLatched) return;
  if (tripped) {
    if (ms >= tripUntilMs) {
      tripped = false;
      setRelay(R1, true, 0, "breaker reclose");
      setRelay(R2, true, 0, "breaker reclose");
      JsonDocument d;
      d["ev"] = "restore";
      publishEvent(d);
    }
    return;
  }
  if (!isnan(p1) && p1 > LIMIT_W) {
    if (!overSinceMs) overSinceMs = ms ? ms : 1;
    if (ms - overSinceMs >= TRIP_AFTER_MS) {
      tripped = true;
      trips++;
      tripUntilMs = ms + TRIP_HOLD_MS;
      overSinceMs = 0;
      setRelay(R1, false, 0, "breaker trip");
      setRelay(R2, false, 0, "breaker trip");
      JsonDocument d;
      d["ev"] = "trip";
      d["p1"] = p1;
      d["trips"] = trips;
      publishEvent(d);
    }
  } else {
    overSinceMs = 0;
  }
}

static void watchdog() {
  if (supplyLatched) return;
  if (!safeMode && millis() - lastHbMs > HB_TIMEOUT_MS) {
    safeMode = true;
    for (int r = R3; r <= R6; ++r) setRelay(r, true, 0, "watchdog");
    JsonDocument d;
    d["ev"] = "watchdog_safe";
    publishEvent(d);
  }
}

static void buttons() {
  static uint32_t lastPress[3] = {0, 0, 0};
  if (supplyLatched) return;
  for (int b = 0; b < 3; ++b) {
    if (digitalRead(BTN_PIN[b]) == LOW && millis() - lastPress[b] > 500) {  // pressed, debounced
      lastPress[b] = millis();
      overrideUntil[b] = millis() + OVERRIDE_MS;
      setRelay(R4 + b, true, 0, "household override");
      JsonDocument d;
      d["ev"] = "button";
      d["group"] = b + 1;
      d["until_ms"] = OVERRIDE_MS;
      publishEvent(d);
    }
  }
}

// ---------------- metering and telemetry ----------------
static void latchSupplyLoss() {
  supplyLatched = true;
  for (int r = R1; r <= R8; ++r) setRelay(r, false, 0, "supply lost");
  JsonDocument d;
  d["ev"] = "supply_lost";
  d["note"] = "E-stop, MCB, RCCB or coil supply opened; all relays latched off until a harness reset";
  publishEvent(d);
}

static void readMeters(bool all) {
  p1 = m1.power();
  if (!isnan(p1)) {
    m1Seen = true;
    m1Miss = 0;
  } else if (m1Seen && !supplyLatched && !tripped && relayOn[R1] && relayOn[R2] && millis() - feedClosedMs > 3000) {
    if (++m1Miss >= 3) latchSupplyLoss();   // three misses in a row, about 0.75 s
  }
  if (all) {
    v1 = m1.voltage();
    p2 = m2.power();
    p3 = m3.power();
  }
  if (markUs && !isnan(p1) && p1 <= markTarget) {
    JsonDocument d;
    d["ev"] = "relief";
    d["call"] = markCall;
    d["ms"] = (nowUs() - markUs) / 1000.0;
    d["p1"] = p1;
    publishEvent(d);
    markUs = 0;
  } else if (markUs && nowUs() - markUs > 10000000LL) {
    JsonDocument d;
    d["ev"] = "relief_timeout";
    d["call"] = markCall;
    publishEvent(d);
    markUs = 0;
  }
}

static void telemetry() {
  JsonDocument d;
  d["t_us"] = nowUs();
  d["epoch"] = nowEpoch();
  d["p1"] = isnan(p1) ? -1 : p1;
  d["p2"] = isnan(p2) ? -1 : p2;
  d["p3"] = isnan(p3) ? -1 : p3;
  d["v"] = isnan(v1) ? -1 : v1;
  uint8_t mask = 0, ovr = 0;
  for (int r = 0; r < 8; ++r) mask |= relayOn[r] << r;
  for (int b = 0; b < 3; ++b) ovr |= (millis() < overrideUntil[b]) << b;
  d["relays"] = mask;
  d["trip"] = tripped ? 1 : 0;
  d["trips"] = trips;
  d["safe"] = safeMode ? 1 : 0;
  d["latched"] = supplyLatched ? 1 : 0;
  d["ovr"] = ovr;
  d["acc"] = accepted;
  d["rej"] = rejected;
  char buf[320];
  size_t n = serializeJson(d, buf, sizeof buf);
  mqtt.publish(T_TEL, (const uint8_t *)buf, n, false);
}

// ---------------- connectivity ----------------
static void ensureMqtt() {
  static uint32_t lastTry = 0;
  if (mqtt.connected() || millis() - lastTry < 2000) return;
  lastTry = millis();
  if (WiFi.status() != WL_CONNECTED) return;
  if (mqtt.connect("gridsetu-edge-01")) mqtt.subscribe(T_CMD, 1);
}

void setup() {
  // Relays first, before anything else: write HIGH (coil off) and only then make the pin an output,
  // so no relay clicks during boot.
  for (int r = 0; r < 8; ++r) {
    digitalWrite(RELAY_PIN[r], HIGH);
    pinMode(RELAY_PIN[r], OUTPUT);
    relayOn[r] = false;
  }
  for (int b = 0; b < 3; ++b) pinMode(BTN_PIN[b], INPUT_PULLUP);
  pinMode(LED_PIN, OUTPUT);
  Serial.begin(115200);
  memset(nonceRing, 0, sizeof nonceRing);
  keyCtlLen = hexToBytes(KEY_EDGE_CTL_HEX, keyCtl, sizeof keyCtl);
  keyHarLen = hexToBytes(KEY_HARNESS_HEX, keyHar, sizeof keyHar);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  configTime(0, 0, "pool.ntp.org", "time.google.com");  // falls back to heartbeat time if blocked
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(1024);
  mqtt.setCallback(onMessage);

  // Safe start: feeder closed, all homes on, critical load on the grid, profile loads off.
  for (int r = R1; r <= R6; ++r) setRelay(r, true, 0, "boot");
  Serial.println("GridSetu edge ready");
}

void loop() {
  static uint32_t lastFast = 0, lastSlow = 0;
  ensureMqtt();
  mqtt.loop();
  uint32_t ms = millis();
  if (ms - lastFast >= 250) {          // M1 four times a second for relief timing
    lastFast = ms;
    bool all = ms - lastSlow >= 1000;
    readMeters(all);
    if (all) {
      lastSlow = ms;
      if (mqtt.connected()) telemetry();
      digitalWrite(LED_PIN, supplyLatched ? LOW : (safeMode ? (ms / 250) % 2 : HIGH));  // off = latched, blinking = safe state
    }
  }
  protection();
  watchdog();
  buttons();
}
