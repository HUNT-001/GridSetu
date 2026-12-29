// =====================================================================================================
// GridSetu bench, ESP32-S3 firmware with a Raspberry Pi 5 dashboard (USB serial, no Wi-Fi)
// -----------------------------------------------------------------------------------------------------
// Runs the whole bench on one ESP32-S3: the evening load profile, the GridSetu controller (fair
// household rotation, virtual battery, escalation, two DISCOM calls), the emulated DISCOM breaker,
// household override buttons, the supply-loss interlock and a controller-stop fail-safe test.
//
// The Raspberry Pi only DISPLAYS and SENDS the same one-letter commands you can type. All control and
// all safety (breaker, watchdog, E-stop latch) stay on this ESP32: unplug the Pi and the bench keeps
// working exactly as before. The Pi sends 'j' to switch on one telemetry line a second:
//   J,{json}   live state for the dashboard (meters, relays, battery, groups, breaker, latch)
// The D, E and S lines are unchanged.
//
// Scale: 1 W on the bench = 1 kW on the feeder; 1 bench second = 1 simulated minute.
// The 15:00-24:00 evening runs in 540 s (9 minutes). One dispatch interval = 15 s (15 minutes).
//
// Labels for anything you report from this firmware:
//   power readings ......... MEASURED, BENCH SCALE 1:1000 (PZEM M1, M2, M3)
//   rooftop solar .......... EMULATED (simulator peak-day profile, zero after 18:00)
//   battery state of charge  VIRTUAL (L9 is its real, measured grid-side load)
//   DISCOM calls ........... MOCK (scheduled inside this firmware)
//
// Board: "ESP32S3 Dev Module". Library: PZEM-004T-v30 (Jakub Mandula). Serial Monitor 115200, "Newline".
// MAINS: supervisor present, dead checks done, cover on, before any run.
//
// Serial commands (type the letter, press Enter):
//   h  help                 s  status (meters, relays, calibration)
//   c  calibrate lamps (about 40 s; saved in flash)
//   g  GridSetu evening run (9 min)      b  baseline evening run, no coordination (9 min)
//   f  fail-safe test (1 min)            i  grid-loss (island) test (1 min)
//   x  stop the run                      r  re-arm after a supply loss (E-stop, MCB, RCCB)
//   d  DEMO for the video: baseline, GridSetu, fail-safe and grid loss back to back in about 80 s,
//      then a prompt to press the E-stop. Compressed clock (1 s = 4 simulated minutes), clearly labelled.
//      Measured results for the deck use the full runs (b, g, f, i).
//   1, 2, 3  household override for group G1, G2, G3 from the dashboard (same as pressing B1, B2, B3)
//   j  telemetry lines ON (the Pi sends this)   k  telemetry lines OFF
//   m  METER CHECK: asks the PZEMs in both wire orders and at 0xF8/0x01/0x02/0x03, prints a VERDICT and the fix
//   t  RELAY TEST: all off, then the feeder, then each relay alone for 2 s, so you can check every lamp
//   a1, a2, a3  give the ONE meter on the bus address 0x01 (M1), 0x02 (M2) or 0x03 (M3). Only with exactly
//      one meter's TX/RX connected. The address is stored in the meter.
//
// Wiring (as built): relays IN1..IN8 = GPIO 4, 5, 6, 7, 15, 16, 17, 18 (trigger level: see RELAY_ACTIVE_LOW)
//   R1 feeder L, R2 feeder N, R3 spare (nothing connected), R4 -> L5 (G1), R5 -> L6 (G2), R6 -> L7 (G3),
//   R7 -> L3 (40 W battery stand-in), R8 -> L4 (60 W evening load). L1 100 W, L2 60 W always on.
//   Lamps as built (28 Dec): L1 100, L2 60, L3 40 (stand-in), L4 60 (evening), L5 24, L6 24, L7 30, L8 30 W (UPS).
//   Safe start about 270 W, evening peak about 330 W against the 300 W limit.
//   L8 (30 W critical) is on the lab UPS socket and measured by M2. Buttons B1..B3 = GPIO 1, 2, 42.
//   PZEM bus: RX = GPIO 40, TX = GPIO 41; M1 0x01 feeder, M2 0x02 critical, M3 0x03 groups.
// =====================================================================================================

#include <Arduino.h>
#include <PZEM004Tv30.h>
#include <Preferences.h>
#include <math.h>
#include <stdarg.h>

// ---------------- pins ----------------
static const uint8_t RELAY_PIN[8] = {4, 5, 6, 7, 15, 16, 17, 18};
static const uint8_t BTN_PIN[3] = {1, 2, 42};
#ifdef RGB_BUILTIN
static const uint8_t LED_PIN = RGB_BUILTIN;
#else
static const uint8_t LED_PIN = 2;
#endif
static const uint8_t PZEM_RX = 40, PZEM_TX = 41;

// ---- RELAY BOARD TYPE: the one setting to change if relays work backwards ----
// true  = LOW-level trigger board (a relay closes when its IN pin is LOW)    <- this bench (relay test, 28 Dec)
// false = HIGH-level trigger board (a relay closes when its IN pin is HIGH)
// Check with the relay test (type t): each relay's LED must light AND its own lamp must come ON.
// If the relay LED lights but its lamp goes OFF, the lamp is wired on NC: rewire it to NO (do NOT change this).
static const bool RELAY_ACTIVE_LOW = true;
static const uint8_t RELAY_ON_LEVEL = RELAY_ACTIVE_LOW ? LOW : HIGH;
static const uint8_t RELAY_OFF_LEVEL = RELAY_ACTIVE_LOW ? HIGH : LOW;
enum { R1 = 0, R2, R3, R4, R5, R6, R7, R8 };
// Relay roles on this bench (as built 28 Dec): R7 switches the battery stand-in lamp (L3, 40 W),
// R8 the evening load (L4, 60 W). R3 is a spare (nothing connected).
static const int R_BATT = R7, R_EVE = R8, R_SPARE = R3;
// All types are declared here, before the first function, because the Arduino IDE inserts its own
// function prototypes just above the first function in the sketch.
enum Mode { IDLE, RUN_GRIDSETU, RUN_BASELINE, RUN_FAILSAFE, RUN_ISLAND, CALIBRATING };
static const int DEMO_SEQ[4] = {RUN_BASELINE, RUN_GRIDSETU, RUN_FAILSAFE, RUN_ISLAND};
static const uint8_t GROUP_RELAY[3] = {R4, R5, R6};

// ---------------- bench constants (same values as the laptop controller) ----------------
static const float LIMIT_W = 300.0f;          // feeder capacity 300 kW -> 300 W
static const float TARGET_MARGIN = 0.97f;     // controller aims for 97 % of the limit
static const float INTERVAL_H = 0.25f;        // one dispatch interval = 15 simulated minutes
static const float TOL_W = 3.0f;              // escalation dead band

static const float BATT_WH = 200.0f, SOC_MIN = 0.10f, SOC_MAX = 0.95f, SOC_START = 0.80f;
static const float ETA_CH = 0.95f, ETA_DIS = 0.95f, RESERVE_H = 2.0f, CHARGE_MAX_W = 100.0f;

// EMULATED solar, hourly from 15:00 (simulator peak day, kW on the feeder = W on the bench)
static const float SOLAR_HOURLY[10] = {67.3f, 42.4f, 22.9f, 1.3f, 0, 0, 0, 0, 0, 0};
// MOCK DISCOM calls: one inside the offer, one far above it
struct Call { float t; const char *id; float reduceW; float durS; };

// ---------------- timing: FULL (measured results) and DEMO (video, compressed) ----------------
// FULL is the timing every measured result uses: 1 bench s = 1 simulated minute, 9-minute evening.
// DEMO runs every case in about 80 s for the video: 1 bench s = 4 simulated minutes, starting at 17:50.
// Same meters, relays, controller and protections; only the clock and the hold times are shorter.
struct Timing {
  const char *name;
  float scale;          // simulated seconds per bench second
  float startMin;       // simulated minutes after 15:00 at t = 0
  float intervalS;      // one 15-minute dispatch interval, in bench seconds
  uint32_t tripAfterMs; // emulated breaker: over the limit this long -> trip
  uint32_t tripHoldMs;  // breaker stays open this long
  uint32_t overrideMs;  // household override length
  uint32_t watchdogMs;  // controller silent this long -> safe state
  float l3On, l3Off, l4On, l4Off;   // evening loads L3 and L4 (bench seconds)
  float promptB1;       // GridSetu run: operator presses B1
  Call calls[2];
  float runBase, runGrid, runFs, runIsland;   // run lengths
  float fsStop, fsPrompt;                     // fail-safe: controller stops; B1 prompt
  float lossOn, lossOff;                      // grid-loss test: feeder dead between these
};
// Evening profile (FULL): the evening load L4 (60 W, R8) 18:00-20:00. Everything else on all evening.
static const Timing FULL = {"full", 60.0f, 0.0f, 15.0f, 30000, 60000, 60000, 5000,
                            180.0f, 300.0f, 180.0f, 300.0f, 455.0f,
                            {{60.0f, "call-1", 30.0f, 15.0f}, {450.0f, "call-2", 200.0f, 15.0f}},
                            540.0f, 540.0f, 60.0f, 60.0f, 20.0f, 40.0f, 20.0f, 40.0f};
// The B1 prompt comes during the big DISCOM call (call-2), when the groups are paused for the DISCOM:
// the resident's override must win even then. FULL: call-2 at 22:30, prompt at 22:35.
// DEMO evening (bench seconds): call-1 at 1 s (before the peak), L4 peak 4-13 s, call-2 at 19 s for 4 s, B1 prompt at 20 s,
// (the peak ends 2 s before the 15 s plan, so the meters' 1 s lag cannot carry it into the next interval)
// call-2 at 19 s (after the peak and one rest interval, far above what the feeder can give). Breaker: 6 s over the limit.
static const Timing DEMO = {"demo", 240.0f, 170.0f, 3.75f, 6000, 6000, 12000, 3000,
                            4.0f, 13.0f, 4.0f, 13.0f, 20.0f,
                            {{1.0f, "call-1", 30.0f, 2.0f}, {19.0f, "call-2", 200.0f, 4.0f}},
                            18.0f, 25.0f, 10.0f, 10.0f, 3.0f, 1e9f, 2.0f, 7.0f};
const Timing *TM = &FULL;

// ---------------- calibration (measured lamp watts, kept in flash) ----------------
struct Cal { float L1, L2, L3, L4, L5, L6, L7, L8, L9; bool measured; };
// Calibration values. L9 holds the BATTERY STAND-IN lamp (physically L3 on R7), L4 the evening lamp on R8,
// L3 the spare R3 (0 W).
Cal cal = {100, 60, 0, 60, 24, 24, 30, 30, 40, false};   // rated (as built 28 Dec) until `c` is run
Preferences prefs;

static float groupW(int g) { return g == 0 ? cal.L5 : (g == 1 ? cal.L6 : cal.L7); }

// ---------------- hardware state ----------------
PZEM004Tv30 m1(Serial2, PZEM_RX, PZEM_TX, 0x01);
PZEM004Tv30 m2(Serial2, PZEM_RX, PZEM_TX, 0x02);
PZEM004Tv30 m3(Serial2, PZEM_RX, PZEM_TX, 0x03);

bool relayOn[8] = {false};
float p1 = NAN, p2 = NAN, p3 = NAN, v1 = NAN;
uint32_t feedClosedMs = 0;
bool tripped = false; uint32_t overSinceMs = 0, tripUntilMs = 0, trips = 0;
bool supplyLatched = false, m1Seen = false; uint8_t m1Miss = 0;
uint32_t overrideUntil[3] = {0, 0, 0};

// ---------------- run state ----------------
Mode mode = IDLE;
uint32_t runStartMs = 0; float runDurS = 0;
bool controllerStopped = false, safeMode = false, promptedB1 = false;
uint32_t lastCtlBeatMs = 0;
float lastCtlT = -1;

// policy
bool paused[3] = {false, false, false};
bool batteryOn = false;
float socWh = SOC_START * BATT_WH;
float intervalStart = 0, nextInterval = 0;
// fairness ledger
float ledHours[3] = {0, 0, 0};
int lastStep[3] = {-10, -10, -10};
int stepId = -1; bool inEvent = false;
uint32_t violations = 0, escalations = 0, reserveBlocks = 0, requests = 0;
uint32_t rng = 7;   // fixed seed: tie-breaks are repeatable run to run

// DISCOM call state
int callIdx = -1; bool callActive = false; float callTargetW = 0, callUntilT = 0;
bool callDone[2] = {false, false};
float markTargetW = 0; uint32_t markStartMs = 0; bool markArmed = false;

// what the controller saw last (for the log) and the meter settle hold-off
float lastCharge = 0, lastNet = NAN;
uint32_t settleUntilMs = 0;   // after a relay change, wait for the meters before escalating again

// statistics
float maxP1 = 0, secsOver = 0, battSecs = 0, chargeWh = 0;
uint32_t overridesPressed = 0, pausesIssued = 0;
float pauseSecs[3] = {0, 0, 0};
float callReq[2] = {0, 0}, callOffer[2] = {0, 0}, callAcc[2] = {0, 0}, callReliefMs[2] = {-1, -1};

// Raspberry Pi dashboard telemetry (off until the Pi sends 'j')
bool telemetryOn = false;
bool waitAddrDigit = false;   // 'a' was typed: the next digit is a meter address

// DEMO chain: baseline -> GridSetu -> fail-safe -> grid loss, then the E-stop by hand
int demoStep = -1;            // -1 = no demo; 0..3 = the case running or about to start
uint32_t demoNextMs = 0;      // when the next case starts (a 2 s pause between cases)

// ---------------- helpers ----------------
static float runT() { return (millis() - runStartMs) / 1000.0f; }

static void simClock(float t, char *out) {
  int m = (int)lroundf(15 * 60 + TM->startMin + t * TM->scale / 60.0f);
  sprintf(out, "%02d:%02d", (m / 60) % 24, m % 60);
}

static uint32_t nextRand() { rng = rng * 1664525u + 1013904223u; return rng; }

static bool overridden(int g) { return millis() < overrideUntil[g]; }

static bool running() { return mode == RUN_GRIDSETU || mode == RUN_BASELINE || mode == RUN_FAILSAFE || mode == RUN_ISLAND; }

static bool controllerActs() { return (mode == RUN_GRIDSETU || mode == RUN_FAILSAFE || mode == RUN_ISLAND) && !controllerStopped && !safeMode; }

static void event(const char *fmt, ...) {
  char clk[6]; simClock(running() ? runT() : 0, clk);
  char msg[220];
  va_list ap; va_start(ap, fmt); vsnprintf(msg, sizeof msg, fmt, ap); va_end(ap);
  Serial.printf("E,%.1f,%s,%s\n", running() ? runT() : millis() / 1000.0f, clk, msg);
}

// The one place a relay changes. While latched, a relay may only open.
static void setRelay(int r, bool on) {
  if (supplyLatched && on) return;
  if (relayOn[r] == on) return;
  relayOn[r] = on;
  digitalWrite(RELAY_PIN[r], on ? RELAY_ON_LEVEL : RELAY_OFF_LEVEL);
  if ((r == R1 || r == R2) && on && relayOn[R1] && relayOn[R2]) feedClosedMs = millis();
}

static void allRelaysOff() { for (int r = R1; r <= R8; ++r) setRelay(r, false); }

// Safe idle: feeder closed (unless the breaker is open), all homes on, L9 on the grid, profile loads off.
static void safeIdle() {
  if (!tripped) { setRelay(R1, true); setRelay(R2, true); }
  for (int r = R4; r <= R6; ++r) setRelay(r, true);   // all homes on
  setRelay(R_BATT, true);                                // battery stand-in on the grid
  setRelay(R_EVE, false); setRelay(R_SPARE, false);
}

// ---------------- metering ----------------
static void latchSupplyLoss() {
  supplyLatched = true;
  allRelaysOff();
  event("supply_lost: E-stop, MCB, RCCB or coil supply opened. All relays latched OFF. Type r to re-arm.", NAN, NAN);
}

// A reading outside what this bench can draw is a corrupt meter reply: keep the last good value.
static const float MAX_BENCH_W = 1500.0f;
static uint32_t glitches = 0;
static float sane(float v, float last, float lo, float hi, const char *what) {
  if (isnan(v)) return v;
  if (v < 0 && v > -5) return 0;                     // meter noise around zero, not a corrupt reply
  if (v >= lo && v <= hi) return v;
  glitches++;
  if (glitches <= 5) event("meter_glitch: %s read %.0f ignored (corrupt reply); last good value kept", what, v);
  return last;
}

static void readMeters(bool all) {
  float p = sane(m1.power(), p1, 0, MAX_BENCH_W, "M1 W");
  p1 = p;
  if (!isnan(p)) {
    m1Seen = true; m1Miss = 0;
    if (running() && p > maxP1) maxP1 = p;
  } else if (m1Seen && !supplyLatched && !tripped && relayOn[R1] && relayOn[R2] && millis() - feedClosedMs > 3000) {
    if (++m1Miss >= 3) latchSupplyLoss();   // three misses in a row (about 0.75 s) with the feeder closed
  }
  if (all) {
    v1 = sane(m1.voltage(), v1, 80, 300, "M1 V");
    p2 = sane(m2.power(), p2, 0, MAX_BENCH_W, "M2 W");
    p3 = sane(m3.power(), p3, 0, MAX_BENCH_W, "M3 W");
  }
  if (markArmed && !isnan(p1) && p1 <= markTargetW) {
    float ms = (float)(millis() - markStartMs);
    if (callIdx >= 0) callReliefMs[callIdx] = ms;
    event("relief: M1 at %.1f W, reached %.0f ms after the DISCOM call", p1, ms);
    markArmed = false;
  } else if (markArmed && millis() - markStartMs > 10000) {
    event("relief_timeout: M1 did not reach the call target within 10 s", NAN, NAN);
    markArmed = false;
  }
}

// ---------------- protection (the plant side: works in every mode) ----------------
static void protection() {
  if (supplyLatched) return;
  uint32_t ms = millis();
  if (tripped) {
    if (ms >= tripUntilMs) {
      tripped = false;
      if (!(mode == RUN_ISLAND && runT() >= TM->lossOn && runT() < TM->lossOff)) { setRelay(R1, true); setRelay(R2, true); }
      event("breaker_reclose: R1 + R2 closed after %.0f s", TM->tripHoldMs / 1000.0f);
    }
    return;
  }
  if (!isnan(p1) && p1 > LIMIT_W) {
    if (!overSinceMs) overSinceMs = ms ? ms : 1;
    if (ms - overSinceMs >= TM->tripAfterMs) {
      tripped = true; trips++;
      tripUntilMs = ms + TM->tripHoldMs; overSinceMs = 0;
      setRelay(R1, false); setRelay(R2, false);
      event("TRIP: M1 %.1f W above the 300 W limit for %.0f s. R1 + R2 open for %.0f s. Trips so far: %lu",
            p1, TM->tripAfterMs / 1000.0f, TM->tripHoldMs / 1000.0f, (unsigned long)trips);
    }
  } else {
    overSinceMs = 0;
  }
}

// If the controller goes silent during a run, the edge restores every home and puts L9 back on the grid.
static void watchdog() {
  if (supplyLatched || !running() || safeMode) return;
  if ((mode == RUN_GRIDSETU || mode == RUN_FAILSAFE || mode == RUN_ISLAND) && millis() - lastCtlBeatMs > TM->watchdogMs) {
    safeMode = true;
    for (int r = R4; r <= R6; ++r) setRelay(r, true);
    setRelay(R_BATT, true);
    batteryOn = false;
    for (int g = 0; g < 3; ++g) paused[g] = false;
    event("watchdog_safe: controller silent for %.0f s. All homes on, the battery stand-in (L3) back on the grid.", TM->watchdogMs / 1000.0f);
  }
}

// A household override: the group comes back on at once and is never paused while it lasts.
// fromApp = true when it came from the dashboard (the resident's app) instead of the push button.
static void householdOverride(int b, bool fromApp) {
  if (supplyLatched) return;
  overrideUntil[b] = millis() + TM->overrideMs;
  paused[b] = false;
  setRelay(GROUP_RELAY[b], true);
  overridesPressed++;
  if (fromApp) event("app_override: G%d override from the dashboard. Group on for %.0f s; pause commands for it are refused.", b + 1, TM->overrideMs / 1000.0f);
  else event("button: B%d pressed. Group on for %.0f s; pause commands for it are refused.", b + 1, TM->overrideMs / 1000.0f);
}

static void buttons() {
  static uint32_t lastPress[3] = {0, 0, 0};
  if (supplyLatched) return;
  for (int b = 0; b < 3; ++b) {
    if (digitalRead(BTN_PIN[b]) == LOW && millis() - lastPress[b] > 500) {
      lastPress[b] = millis();
      householdOverride(b, false);
    }
  }
}

// ---------------- the evening load profile (the "harness") ----------------
static void harness(float t) {
  if (supplyLatched) return;
  if (mode == RUN_GRIDSETU || mode == RUN_BASELINE) {
    setRelay(R_EVE, t >= TM->l4On && t < TM->l4Off);     // the evening load (L4, 60 W)
  } else if (mode == RUN_FAILSAFE) {        // the fail-safe test starts at the peak
    setRelay(R_EVE, true);
  } else if (mode == RUN_ISLAND) {          // grid lost between lossOn and lossOff
    setRelay(R_EVE, false);
    bool lost = t >= TM->lossOn && t < TM->lossOff;
    static bool wasLost = false;
    if (lost && !wasLost) { setRelay(R1, false); setRelay(R2, false); event("grid_lost: R1 + R2 opened by the test (feeder dead). L8 stays on its own supply.", NAN, NAN); }
    if (!lost && wasLost && !tripped) { setRelay(R1, true); setRelay(R2, true); event("grid_back: R1 + R2 closed", NAN, NAN); }
    wasLost = lost;
  }
}

// ---------------- EMULATED solar ----------------
static float solarW(float t) {
  float h = (TM->startMin * 60.0f + t * TM->scale) / 3600.0f;
  if (h <= 0) return SOLAR_HOURLY[0];
  if (h >= 9) return SOLAR_HOURLY[9];
  int i = (int)h; float f = h - i;
  return SOLAR_HOURLY[i] + f * (SOLAR_HOURLY[i + 1] - SOLAR_HOURLY[i]);
}

// ---------------- the GridSetu policy ----------------
static float criticalW() { return (!isnan(p2) && p2 > 1) ? p2 : cal.L8; }
static float floorWh() { return SOC_MIN * BATT_WH + RESERVE_H * cal.L8 / ETA_DIS; }

static bool batteryAvailable() {
  bool ok = socWh - floorWh() >= cal.L8 * INTERVAL_H / 3 / ETA_DIS;   // at least 5 simulated minutes above the reserve
  if (!ok) reserveBlocks++;
  return ok;
}

// Integrate the VIRTUAL battery; returns the solar power used for charging (W).
static float updateSoc(float dtS) {
  float dtH = dtS * TM->scale / 3600.0f;
  if (dtH <= 0) return 0;
  if (batteryOn) {
    socWh -= criticalW() * dtH / ETA_DIS;
    if (socWh <= floorWh()) {                 // never dig into the 2-hour critical reserve
      socWh = floorWh();                      // hand L9 back to the grid at the reserve, not below it
      batteryOn = false; reserveBlocks++;
      event("reserve_reached: virtual battery at %.1f Wh. Battery stand-in (L3) back on the grid.", socWh, NAN);
    }
    return 0;
  }
  float room = fmaxf(SOC_MAX * BATT_WH - socWh, 0) / dtH / ETA_CH;
  float charge = fminf(fminf(fmaxf(solarW(lastCtlT), 0), room), CHARGE_MAX_W);
  socWh += charge * dtH * ETA_CH;
  chargeWh += charge * dtH;
  return charge;
}

static float reliefActiveW() {
  float w = batteryOn ? cal.L9 : 0;
  for (int g = 0; g < 3; ++g) if (paused[g]) w += groupW(g);
  return w;
}

// Fill `needed` watts from the eligible groups: least cumulative pause first, random tie-break.
static float ledgerFill(float needed, const float avail[3], const bool eligible[3], bool mask[3]) {
  int order[3]; uint32_t key[3]; int n = 0;
  for (int i = 0; i < 3; ++i) if (eligible[i]) { order[n] = i; key[i] = nextRand(); n++; }
  for (int a = 0; a < n; ++a)                      // sort by (hours, random key)
    for (int b = a + 1; b < n; ++b) {
      int x = order[a], y = order[b];
      if (ledHours[y] < ledHours[x] - 1e-9f || (fabsf(ledHours[y] - ledHours[x]) <= 1e-9f && key[y] < key[x])) {
        order[a] = y; order[b] = x;
      }
    }
  float got = 0;
  for (int k = 0; k < n; ++k) {
    if (got >= needed) break;
    requests++;
    mask[order[k]] = true; got += avail[order[k]];
  }
  return got;
}

// Fairness rules: (1) a group paused in one interval rests the next; (2) least-paused first;
// (3) a refused group (override) is never forced. Rule 1 is relaxed only if the need cannot be met,
// and every relaxation is counted as a violation.
static void ledgerStep(float needed, const float avail[3], bool mask[3]) {
  for (int i = 0; i < 3; ++i) mask[i] = false;
  stepId++;
  if (needed <= 1e-6f) { inEvent = false; return; }
  inEvent = true;
  bool rested[3], eligible[3];
  for (int i = 0; i < 3; ++i) { rested[i] = lastStep[i] < stepId - 1; eligible[i] = avail[i] > 0.02f && rested[i]; }
  float got = ledgerFill(needed, avail, eligible, mask);
  if (got < needed - 1e-6f) {
    bool relaxed[3], any = false;
    for (int i = 0; i < 3; ++i) { relaxed[i] = avail[i] > 0.02f && !mask[i] && !rested[i]; any |= relaxed[i]; }
    if (any && ledgerFill(needed - got, avail, relaxed, mask) > 0) violations++;
  }
  for (int i = 0; i < 3; ++i) if (mask[i]) { ledHours[i] += INTERVAL_H; lastStep[i] = stepId; }
}

static void applyPolicy() {
  bool before[8]; for (int r = 0; r < 8; ++r) before[r] = relayOn[r];
  setRelay(R_BATT, !batteryOn);
  for (int g = 0; g < 3; ++g) setRelay(GROUP_RELAY[g], !paused[g] || overridden(g));
  for (int r = 0; r < 8; ++r) if (before[r] != relayOn[r]) { settleUntilMs = millis() + 2000; break; }
}

static void printPaused(char *out) {
  int n = 0; out[0] = 0;
  for (int g = 0; g < 3; ++g) if (paused[g]) n += sprintf(out + n, "%sG%d", n ? "|" : "", g + 1);
  if (!n) strcpy(out, "-");
}

// Start of each 15 s interval: rebuild the whole plan.
static void planInterval(float t, float net, float target) {
  intervalStart = t;
  float demand = net + reliefActiveW();
  float need = demand - target;
  float homesNeed = fmaxf(need, 0);
  bool battery = false;
  float biggest = fmaxf(fmaxf(groupW(0), groupW(1)), groupW(2));
  if (need > biggest && batteryAvailable()) { battery = true; homesNeed = fmaxf(need - cal.L9, 0); }
  float avail[3]; bool mask[3];
  for (int g = 0; g < 3; ++g) avail[g] = overridden(g) ? 0 : groupW(g);
  ledgerStep(homesNeed, avail, mask);
  for (int g = 0; g < 3; ++g) { if (mask[g] && !paused[g]) pausesIssued++; paused[g] = mask[g]; }
  batteryOn = battery;
  applyPolicy();
  char pz[16]; printPaused(pz);
  char ck[6]; simClock(t, ck);
  Serial.printf("E,%.1f,%s,interval,demand %.1f W,target %.1f W,need %.1f W,battery %s,paused %s,soc %.1f Wh\n",
                t, ck, demand, target, need, battery ? "ON" : "off", pz, socWh);
}

// Between intervals: only ADD relief when the measured power rises. Battery first, then rested groups.
static void escalate(float t, float net, float target) {
  float excess = net - target;
  if (excess <= TOL_W) return;
  if (millis() < settleUntilMs) return;          // the meters have not caught up with the last change yet
  bool added = false;
  if (!batteryOn && batteryAvailable()) { batteryOn = true; excess -= cal.L9; added = true; }
  float frac = fmaxf(0, 1.0f - (t - intervalStart) / TM->intervalS) * INTERVAL_H;
  while (excess > TOL_W) {
    int pick = -1; bool anyRested = false;
    for (int g = 0; g < 3; ++g) if (!paused[g] && !overridden(g) && lastStep[g] < stepId - 1) anyRested = true;
    for (int g = 0; g < 3; ++g) {
      if (paused[g] || overridden(g)) continue;
      if (anyRested && !(lastStep[g] < stepId - 1)) continue;
      if (pick < 0 || ledHours[g] < ledHours[pick]) pick = g;
    }
    if (pick < 0) break;
    if (!anyRested) violations++;
    paused[pick] = true; pausesIssued++;
    ledHours[pick] += frac; lastStep[pick] = stepId;
    excess -= groupW(pick); added = true;
  }
  if (!added) return;
  escalations++;
  applyPolicy();
  char pz[16]; printPaused(pz);
  char ck[6]; simClock(t, ck);
  Serial.printf("E,%.1f,%s,escalation,net %.1f W,target %.1f W,battery %s,paused %s\n", t, ck, net, target, batteryOn ? "ON" : "off", pz);
}

static float offerW() {
  float w = (batteryOn || !batteryAvailable()) ? 0 : cal.L9;
  for (int g = 0; g < 3; ++g) if (!paused[g] && !overridden(g)) w += groupW(g);
  return w;
}

static float targetW(float t) {
  float base = TARGET_MARGIN * LIMIT_W;
  if (callActive && t < callUntilT) return fminf(base, callTargetW);
  callActive = false;
  return base;
}

// MOCK DISCOM call: accept what the feeder can really give, decline the rest, then act on it now.
static bool discomCall(int k, float t, float net) {
  callDone[k] = true; callIdx = k;
  callReq[k] = TM->calls[k].reduceW;
  if (!(mode == RUN_GRIDSETU) || !controllerActs()) {
    event("discom_call: %.0f W requested; declined (no coordination in this mode)", TM->calls[k].reduceW);
    return false;
  }
  float offer = offerW();
  float acc = fminf(TM->calls[k].reduceW, offer);
  callOffer[k] = offer; callAcc[k] = acc;
  callActive = true; callTargetW = net - acc; callUntilT = t + TM->calls[k].durS;
  if (!isnan(p1)) { markTargetW = p1 - acc + 3; markStartMs = millis(); markArmed = true; }
  char ck[6]; simClock(t, ck);
  Serial.printf("E,%.1f,%s,discom_call,%s,requested %.0f W,offer %.1f W,accepted %.1f W,declined %.1f W\n",
                t, ck, TM->calls[k].id, TM->calls[k].reduceW, offer, acc, TM->calls[k].reduceW - acc);
  if (t >= nextInterval - 1.0f) {               // on an interval boundary: plan the interval whole
    nextInterval = (floorf(t / TM->intervalS + 0.5f) + 1) * TM->intervalS;
    planInterval(t, net, targetW(t));
  } else {
    settleUntilMs = 0;                           // a call is acted on at once
    escalate(t, net, targetW(t));
  }
  return true;
}

// One controller step, once a second during a run (the laptop controller does the same on telemetry).
static void controllerTick(float t) {
  float dt = lastCtlT < 0 ? 0 : t - lastCtlT;
  lastCtlT = t;
  lastCtlBeatMs = millis();
  float sol = solarW(t);
  float charge = updateSoc(dt);
  if (batteryOn) battSecs += dt;
  if (!relayOn[R_BATT] && !batteryOn) applyPolicy(); // reserve reached: stand-in back on the grid
  if (isnan(p1)) return;                             // no feeder reading (grid lost): hold the plan
  float net = p1 - (sol - charge);
  lastCharge = charge; lastNet = net;
  if (mode == RUN_GRIDSETU)                          // DISCOM calls belong to the evening runs only
    for (int k = 0; k < 2; ++k)
      if (!callDone[k] && t >= TM->calls[k].t && discomCall(k, t, net)) return;   // acted on this second
  float target = targetW(t);
  if (t >= nextInterval) {
    nextInterval = (floorf(t / TM->intervalS) + 1) * TM->intervalS;   // fixed interval grid
    planInterval(t, net, target);
  } else {
    escalate(t, net, target);
  }
}

// ---------------- runs ----------------
static void resetRunState() {
  glitches = 0;
  for (int g = 0; g < 3; ++g) { paused[g] = false; ledHours[g] = 0; lastStep[g] = -10; pauseSecs[g] = 0; overrideUntil[g] = 0; }
  batteryOn = false; socWh = SOC_START * BATT_WH; intervalStart = 0; nextInterval = 0;
  stepId = -1; inEvent = false; violations = escalations = reserveBlocks = requests = 0; rng = 7;
  callIdx = -1; callActive = false; callDone[0] = callDone[1] = false; markArmed = false;
  for (int k = 0; k < 2; ++k) { callReq[k] = callOffer[k] = callAcc[k] = 0; callReliefMs[k] = -1; }
  maxP1 = secsOver = battSecs = chargeWh = 0; overridesPressed = pausesIssued = 0; trips = 0;
  controllerStopped = false; safeMode = false; promptedB1 = false; lastCtlT = -1; lastCtlBeatMs = millis();
  lastCharge = 0; lastNet = NAN; settleUntilMs = 0;
}

static const char *modeName(int m) {
  switch (m) {
    case RUN_GRIDSETU: return "gridsetu"; case RUN_BASELINE: return "baseline";
    case RUN_FAILSAFE: return "failsafe"; case RUN_ISLAND: return "island";
    case CALIBRATING: return "calibrating"; default: return "idle";
  }
}

static void rearm() {
  if (!supplyLatched) return;
  supplyLatched = false; m1Miss = 0; tripped = false; overSinceMs = 0;
  event("re-armed: deliberate restart after a supply loss", NAN, NAN);
}

static void startRun(int m) {
  if (running() || mode == CALIBRATING) { Serial.println("A run is already going. Type x to stop it first."); return; }
  rearm();
  resetRunState();
  mode = (Mode)m;
  runDurS = m == RUN_BASELINE ? TM->runBase : (m == RUN_GRIDSETU ? TM->runGrid : (m == RUN_FAILSAFE ? TM->runFs : TM->runIsland));
  tripped = false; overSinceMs = 0;
  safeIdle();
  runStartMs = millis();
  Serial.printf("\n# RUN %s, %.0f s. Calibration: %s. Labels: power MEASURED (bench 1:1000), solar EMULATED, battery VIRTUAL, DISCOM calls MOCK.\n",
                modeName(m), runDurS, cal.measured ? "MEASURED" : "RATED (run c first)");
  if (TM == &DEMO)
    Serial.printf("# TIMING DEMO: compressed for the video (1 s = %.0f min, breaker after %.0f s). Measured results use the full runs.\n",
                  TM->scale / 60.0f, TM->tripAfterMs / 1000.0f);
  Serial.println("# D,t_s,sim_time,p1_W,p2_W,p3_W,v_V,solar_W,charge_W,net_W,target_W,soc_Wh,battery,paused,relays_R1..R8,trip,trips,ovr,safe");
}

static void summary(const char *why) {
  Serial.printf("\n# SUMMARY %s (%s)\n", modeName(mode), why);
  Serial.printf("S,max_p1_W,%.1f\nS,seconds_over_300W,%.0f\nS,breaker_trips,%lu\n", maxP1, secsOver, (unsigned long)trips);
  Serial.printf("S,meter_glitches_ignored,%lu\n", (unsigned long)glitches);
  if (mode == RUN_GRIDSETU || mode == RUN_FAILSAFE) {
    Serial.printf("S,group_pause_sim_hours,G1 %.2f,G2 %.2f,G3 %.2f\n", ledHours[0], ledHours[1], ledHours[2]);
    Serial.printf("S,group_pause_bench_seconds,G1 %.0f,G2 %.0f,G3 %.0f\n", pauseSecs[0], pauseSecs[1], pauseSecs[2]);
    Serial.printf("S,fairness_violations,%lu\nS,escalations,%lu\nS,pauses_issued,%lu\n",
                  (unsigned long)violations, (unsigned long)escalations, (unsigned long)pausesIssued);
    Serial.printf("S,battery_seconds,%.0f\nS,soc_end_Wh (VIRTUAL),%.1f\nS,soc_floor_Wh,%.1f\nS,solar_charge_Wh (EMULATED),%.1f\n",
                  battSecs, socWh, floorWh(), chargeWh);
    for (int k = 0; k < 2; ++k)
      if (callReq[k] > 0)
        Serial.printf("S,discom_%s,requested %.0f W,offer %.1f W,accepted %.1f W,declined %.1f W,relief_ms %.0f\n",
                      TM->calls[k].id, callReq[k], callOffer[k], callAcc[k], callReq[k] - callAcc[k], callReliefMs[k]);
  }
  Serial.printf("S,overrides_pressed,%lu\nS,calibration,%s\nS,timing,%s\n# END\n", (unsigned long)overridesPressed,
                cal.measured ? "measured" : "rated", TM->name);
}

static void stopDemo(const char *why) {
  if (demoStep < 0) return;
  demoStep = -1; demoNextMs = 0; TM = &FULL;
  Serial.printf("# DEMO stopped (%s). Timing back to FULL.\n", why);
}

static void endRun(const char *why) {
  if (!running()) return;
  summary(why);
  mode = IDLE;
  if (!supplyLatched) safeIdle();
  if (demoStep < 0) return;
  if (strcmp(why, "complete") != 0) { stopDemo(why); return; }
  if (demoStep < 3) {
    demoStep++;
    demoNextMs = millis() + 2000;                 // 2 s pause between cases, for the narration
    return;
  }
  demoStep = -1; TM = &FULL;
  Serial.println("# DEMO: all four runs complete. Timing back to FULL.");
  Serial.println("\n>>> DEMO: PRESS THE E-STOP NOW. Release it, wait, then press Re-arm (r) <<<\n");
}

static const char *DEMO_NAMES[4] = {"baseline evening, no coordination", "GridSetu evening, same loads",
                                    "fail-safe: the controller stops itself", "grid loss: the feeder goes dead"};

static void demoService() {                      // start the next demo case when its pause is over
  if (demoStep < 0 || running() || !demoNextMs || millis() < demoNextMs) return;
  demoNextMs = 0;
  Serial.printf("# DEMO step %d/4: %s\n", demoStep + 1, DEMO_NAMES[demoStep]);
  startRun(DEMO_SEQ[demoStep]);
}

static void startDemo() {
  if (running() || mode == CALIBRATING || demoStep >= 0) { Serial.println("A run is already going. Type x to stop it first."); return; }
  if (!cal.measured) Serial.println("# Note: lamps not calibrated yet (type c first for measured watts).");
  TM = &DEMO; demoStep = 0; demoNextMs = millis();
  Serial.println("\n# DEMO: every case in about 80 s for the video. Same meters, relays and controller; the clock is compressed.");
  Serial.println("# Order: baseline -> GridSetu (press B1 at the prompt) -> fail-safe -> grid loss -> E-stop by hand.");
}

static void logRow(float t) {
  char clk[6], pz[16]; simClock(t, clk); printPaused(pz);
  float sol = solarW(t);
  bool ctl = mode != RUN_BASELINE;
  float charge = ctl ? lastCharge : 0;
  float net = isnan(p1) ? NAN : (ctl && !isnan(lastNet) ? lastNet : p1 - sol);
  uint8_t ovr = 0; for (int b = 0; b < 3; ++b) ovr |= overridden(b) << b;
  char rel[9]; for (int r = 0; r < 8; ++r) rel[r] = relayOn[r] ? '1' : '0'; rel[8] = 0;
  bool showPolicy = mode != RUN_BASELINE;
  Serial.printf("D,%.0f,%s,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%.1f,%d,%s,%s,%d,%lu,%u,%d\n",
                t, clk, isnan(p1) ? -1.0f : p1, isnan(p2) ? -1.0f : p2, isnan(p3) ? -1.0f : p3, isnan(v1) ? -1.0f : v1,
                sol, charge, isnan(net) ? -1.0f : net, targetW(t), showPolicy ? socWh : -1.0f,
                showPolicy && batteryOn ? 1 : 0, showPolicy ? pz : "-", rel, tripped ? 1 : 0, (unsigned long)trips, ovr, safeMode ? 1 : 0);
}

static void runStep() {
  float t = runT();
  if (supplyLatched) { endRun("aborted: supply lost"); return; }
  if (t >= runDurS) { endRun("complete"); return; }
  harness(t);
  if (mode == RUN_FAILSAFE && !controllerStopped && t >= TM->fsStop) {
    controllerStopped = true;
    event("controller_stopped: the decision logic stops on purpose (fail-safe test). Watch the edge restore the homes.", NAN, NAN);
  }
  bool promptRun = (mode == RUN_GRIDSETU && t >= TM->promptB1) || (mode == RUN_FAILSAFE && t >= TM->fsPrompt);
  if (promptRun && !promptedB1) { promptedB1 = true; Serial.println("\n>>> PRESS BUTTON B1 NOW (household override) <<<\n"); }
  static uint32_t lastSec = 0;
  if (millis() - lastSec >= 1000) {
    lastSec = millis();
    if (!isnan(p1) && p1 > LIMIT_W) secsOver += 1;
    for (int g = 0; g < 3; ++g) if (!relayOn[GROUP_RELAY[g]]) pauseSecs[g] += 1;
    if (controllerActs()) controllerTick(t);
    if (mode == RUN_BASELINE)
      for (int k = 0; k < 2; ++k) if (!callDone[k] && t >= TM->calls[k].t) discomCall(k, t, isnan(p1) ? 0 : p1);
    logRow(t);
  }
}

// ---------------- RELAY TEST (t): every relay against its own lamp ----------------
static void relayTest() {
  if (running() || mode == CALIBRATING || demoStep >= 0) { Serial.println("Stop the run first (x), then type t."); return; }
  if (supplyLatched) { Serial.println("Latched after a supply loss: type r first."); return; }
  static const char *WHAT[8] = {"R1 feeder L  -> L1 L2 and every feeder lamp can light", "R2 feeder N  -> (with R1) feeder live",
                                "R3 spare -> nothing should change", "R4 -> L5 group G1", "R5 -> L6 group G2", "R6 -> L7 group G3",
                                "R7 -> L3 battery stand-in", "R8 -> L4 evening load"};
  Serial.printf("\n# RELAY TEST (board set as %s-level trigger). Watch the relay LEDs and the lamps.\n", RELAY_ACTIVE_LOW ? "LOW" : "HIGH");
  allRelaysOff();
  Serial.println("#  1) ALL RELAYS OFF for 4 s: every relay LED off, every lamp on the bench dark except L8 (UPS).");
  settle(4000);
  setRelay(R1, true); setRelay(R2, true);
  Serial.println("#  2) R1 + R2 ON (feeder) for 4 s: L1 and L2 light. L3-L7 stay dark.");
  settle(4000);
  for (int r = R3; r <= R8; ++r) {
    setRelay(r, true);
    Serial.printf("#  3) %s : this lamp lights now (2 s)\n", WHAT[r]);
    settle(2000);
    setRelay(r, false);
  }
  Serial.println("#  Done. If any lamp did the opposite, tell me which. Back to the safe start.");
  safeIdle();
}

// ---------------- METER CHECK (m) and address setting (a1/a2/a3) ----------------
// Talks to the PZEMs directly (Modbus RTU, 9600 baud) so it can also see meters whose address is not set,
// replies garbled by several meters at once, a TX/RX swap, or the ESP32 hearing its own request.
struct BusOrder { uint8_t rx, tx; const char *name; };
static const BusOrder MC_ORDER[2] = {{PZEM_RX, PZEM_TX, "AS WIRED (RX=GPIO40, TX=GPIO41)"},
                                     {PZEM_TX, PZEM_RX, "SWAPPED  (RX=GPIO41, TX=GPIO40)"}};
static const uint8_t MC_ADDR[4] = {0xF8, 0x01, 0x02, 0x03};

static uint16_t mcCrc(const uint8_t *d, int n) {
  uint16_t c = 0xFFFF;
  for (int i = 0; i < n; i++) { c ^= d[i]; for (int b = 0; b < 8; b++) c = (c & 1) ? (c >> 1) ^ 0xA001 : c >> 1; }
  return c;
}

static void mcBus(int k) {
  Serial2.end(); delay(20);
  Serial2.begin(9600, SERIAL_8N1, MC_ORDER[k].rx, MC_ORDER[k].tx); delay(60);
  while (Serial2.available()) Serial2.read();
}

static void mcBusNormal() { Serial2.end(); delay(20); Serial2.begin(9600, SERIAL_8N1, PZEM_RX, PZEM_TX); delay(30); }

static int mcTransact(const uint8_t *req, int n, uint8_t *resp, int maxLen, uint32_t waitMs) {
  while (Serial2.available()) Serial2.read();
  Serial2.write(req, n); Serial2.flush();
  uint32_t t0 = millis(), lastByte = millis(); int got = 0;
  while (millis() - t0 < waitMs) {
    while (Serial2.available() && got < maxLen) { resp[got++] = Serial2.read(); lastByte = millis(); }
    if (got && millis() - lastByte > 40) break;
    delay(1);
  }
  return got;
}

// returns 0 no bytes, 1 answers, 2 garbled, 3 own echo only; *echo = heard (part of) its own request
static int mcAsk(uint8_t addr, bool *echo) {
  uint8_t req[8] = {addr, 0x04, 0x00, 0x00, 0x00, 0x0A, 0, 0};
  uint16_t c = mcCrc(req, 6); req[6] = c & 0xFF; req[7] = c >> 8;
  uint8_t r[64]; int n = mcTransact(req, 8, r, sizeof r, 400);
  *echo = false;
  Serial.printf("#     address 0x%02X : ", addr);
  if (n == 0) { Serial.println("no bytes back"); return 0; }
  static const int WIN[3] = {0, 1, 4};        // parts of a request that a real reply cannot contain
  for (int off = 0; off + 4 <= n && !*echo; off++)
    for (int w = 0; w < 3 && !*echo; w++) if (memcmp(r + off, req + WIN[w], 4) == 0) *echo = true;
  for (int off = 0; off + 25 <= n; off++) {
    uint8_t *f = r + off;
    if (!((addr == 0xF8 || f[0] == addr) && f[1] == 0x04 && f[2] == 20)) continue;
    if (mcCrc(f, 23) != (uint16_t)(f[23] | (f[24] << 8))) continue;
    float v = ((f[3] << 8) | f[4]) / 10.0f;
    uint32_t pw = (uint32_t)((f[9] << 8) | f[10]) | ((uint32_t)((f[11] << 8) | f[12]) << 16);
    Serial.printf("ANSWERS   %.1f V   %.1f W", v, pw / 10.0f);
    if (addr == 0xF8) Serial.printf("   (asked at the any-meter address)");
    Serial.println(*echo ? "   [but the ESP32 also hears its own request]" : "");
    return 1;
  }
  if (*echo) { Serial.printf("hears ITS OWN request back (%d bytes)\n", n); return 3; }
  Serial.printf("%d bytes but garbled:", n);
  for (int i = 0; i < n && i < 10; i++) Serial.printf(" %02X", r[i]);
  Serial.println();
  return 2;
}

static void meterCheck() {
  if (running() || mode == CALIBRATING || demoStep >= 0) { Serial.println("Stop the run first (x), then type m."); return; }
  Serial.println("\n# METER CHECK (mains must be ON: the PZEMs run off the mains)");
  Serial2.end(); pinMode(PZEM_RX, INPUT); delay(5);
  int level = digitalRead(PZEM_RX);
  Serial.printf("#   GPIO40 (RX line) at rest: %s\n", level ? "HIGH (correct)" : "LOW (should be HIGH: 4.7k pull-up to 3V3 missing, diode reversed, or short to GND)");
  int res[2][4]; bool echo = false, any[2] = {false, false}, garbledF8 = false, bytes = false;
  for (int k = 0; k < 2; k++) {
    mcBus(k);
    Serial.printf("#   %s\n", MC_ORDER[k].name);
    for (int i = 0; i < 4; i++) {
      bool e; res[k][i] = mcAsk(MC_ADDR[i], &e);
      echo |= e || res[k][i] == 3; any[k] |= res[k][i] == 1; bytes |= res[k][i] != 0;
      if (i == 0 && res[k][i] == 2) garbledF8 = true;
    }
  }
  mcBusNormal();
  bool allSet = res[0][1] == 1 && res[0][2] == 1 && res[0][3] == 1;
  Serial.println("#   VERDICT:");
  if (echo)
    Serial.println("#   The ESP32 HEARS ITS OWN MESSAGE: something joins the GPIO41 rail to the GPIO40 rail. Mains OFF.\n"
                   "#   The 4.7k goes from the GPIO40 rail to 3V3; each diode from the GPIO40 rail to ONE meter's TX;\n"
                   "#   nothing may join the two bus rails.");
  else if (allSet)
    Serial.println("#   ALL GOOD: M1, M2 and M3 answer. Type s to see the watts, then c to calibrate.");
  else if (any[1] && !any[0])
    Serial.println("#   TX and RX ARE SWAPPED at the ESP32. Mains OFF, swap the jumpers on GPIO 40 and GPIO 41.");
  else if (any[0])
    Serial.println("#   Wiring works. Missing addresses: with ONE meter's TX/RX connected, type a1, a2 or a3 (M1, M2, M3).");
  else if (garbledF8)
    Serial.println("#   Several meters reply at once at 0xF8: ADDRESSES NOT SET. Mains OFF, leave ONE meter's TX/RX, mains ON, type a1.");
  else if (bytes)
    Serial.println("#   Garbled replies: check that every meter's GND and the ESP32's GND share the GND rail.");
  else if (level == LOW)
    Serial.println("#   RX line stuck LOW: a diode is reversed (band must face the meter's TX) or the line touches GND.");
  else
    Serial.println("#   NOTHING COMES BACK. Mains OFF, then try ONE change at a time with one meter connected:\n"
                   "#     1) diode: band leg to the meter's TX, plain leg in the GPIO40 rail\n"
                   "#     2) TX/RX wires swapped at the METER's header (read the labels on the PZEM board)\n"
                   "#     3) meters' \"5V\" pins to the ESP32's 5V pin (keep the 4.7k on 3V3)\n"
                   "#     4) 230 V on the meter's L and N screw terminals");
}

static bool mcAnswersAt(uint8_t addr) {             // quiet: does a meter answer at this address?
  uint8_t req[8] = {addr, 0x04, 0x00, 0x00, 0x00, 0x0A, 0, 0};
  uint16_t c = mcCrc(req, 6); req[6] = c & 0xFF; req[7] = c >> 8;
  uint8_t r[64]; int n = mcTransact(req, 8, r, sizeof r, 400);
  for (int off = 0; off + 25 <= n; off++) {
    uint8_t *f = r + off;
    if (f[0] == addr && f[1] == 0x04 && f[2] == 20 && mcCrc(f, 23) == (uint16_t)(f[23] | (f[24] << 8))) return true;
  }
  return false;
}

static void mcWriteAddress(uint8_t target, uint8_t a) {  // write register 0x0002 of the meter reached at target
  uint8_t req[8] = {target, 0x06, 0x00, 0x02, 0x00, a, 0, 0};
  uint16_t c = mcCrc(req, 6); req[6] = c & 0xFF; req[7] = c >> 8;
  uint8_t r[32]; mcTransact(req, 8, r, sizeof r, 600);
}

// Give the ONE connected meter address a: tries the general address 0xF8, then its possible old addresses,
// and only reports DONE once the meter really answers at the new address.
static void setMeterAddress(uint8_t a) {
  if (running() || mode == CALIBRATING || demoStep >= 0) { Serial.println("Stop the run first (x)."); return; }
  Serial.printf("# Key received: give the ONE connected meter address 0x%02X ...\n", a);
  mcBusNormal();
  if (mcAnswersAt(a)) { Serial.printf("# It already answers at 0x%02X. Nothing to change.\n", a); return; }
  static const uint8_t VIA[4] = {0xF8, 0x01, 0x02, 0x03};
  for (int i = 0; i < 4; i++) {
    if (VIA[i] == a) continue;
    mcWriteAddress(VIA[i], a);
    delay(300);
    if (mcAnswersAt(a)) {
      Serial.printf("# DONE: the meter now answers at 0x%02X (changed via 0x%02X). It keeps this after power-off. Type m to check.\n", a, VIA[i]);
      return;
    }
  }
  Serial.printf("# FAILED: no meter answers at 0x%02X. Exactly ONE meter connected, with its mains on?\n", a);
}

// ---------------- Raspberry Pi telemetry: one J line a second ----------------
static const char *jnum(char *out, float v, int decimals) {   // a JSON number, or null when NaN
  if (isnan(v) || isinf(v)) strcpy(out, "null");
  else sprintf(out, "%.*f", decimals, v);
  return out;
}

static void telemetry() {
  bool run = running();
  float t = run ? runT() : 0;
  char clk[6]; if (run) simClock(t, clk); else strcpy(clk, "--:--");
  bool ctl = run && mode != RUN_BASELINE;
  char a[16], b[16], c[16], d[16], e[16], f[16], g[16], h[16], k[16];
  char rel[9]; for (int r = 0; r < 8; ++r) rel[r] = relayOn[r] ? '1' : '0'; rel[8] = 0;
  float ovrS[3];
  for (int i = 0; i < 3; ++i) ovrS[i] = overridden(i) ? (overrideUntil[i] - millis()) / 1000.0f : 0;
  Serial.printf("J,{\"t\":%.1f,\"clk\":\"%s\",\"mode\":\"%s\",\"dur\":%.0f,\"p1\":%s,\"p2\":%s,\"p3\":%s,\"v\":%s,",
                t, clk, modeName(mode), run ? runDurS : 0.0f, jnum(a, p1, 1), jnum(b, p2, 1), jnum(c, p3, 1), jnum(d, v1, 1));
  Serial.printf("\"lim\":%.0f,\"tgt\":%.1f,\"sol\":%s,\"net\":%s,\"soc\":%s,\"socmin\":%s,\"socmax\":%.1f,\"bat\":%d,",
                LIMIT_W, run ? targetW(t) : TARGET_MARGIN * LIMIT_W, jnum(e, run ? solarW(t) : NAN, 1),
                jnum(f, ctl ? lastNet : NAN, 1), jnum(g, ctl ? socWh : NAN, 1), jnum(h, floorWh(), 1), BATT_WH,
                ctl && batteryOn ? 1 : 0);
  Serial.printf("\"paused\":[%d,%d,%d],\"ovr\":[%.0f,%.0f,%.0f],\"led\":[%.2f,%.2f,%.2f],\"rel\":\"%s\",",
                ctl && paused[0], ctl && paused[1], ctl && paused[2], ovrS[0], ovrS[1], ovrS[2],
                ledHours[0], ledHours[1], ledHours[2], rel);
  Serial.printf("\"trip\":%d,\"trips\":%lu,\"over\":%.0f,\"maxp1\":%s,\"latched\":%d,\"safe\":%d,\"cal\":%d,\"viol\":%lu,\"timing\":\"%s\",\"demo\":%d}\n",
                tripped ? 1 : 0, (unsigned long)trips, secsOver, jnum(k, maxP1 > 0 ? maxP1 : NAN, 1), supplyLatched ? 1 : 0,
                safeMode ? 1 : 0, cal.measured ? 1 : 0, (unsigned long)violations, TM->name, demoStep >= 0 ? demoStep + 1 : 0);
}

// ---------------- calibration (about 40 s) ----------------
static void service() {
  static uint32_t lastFast = 0, lastSlow = 0;
  uint32_t ms = millis();
  if (ms - lastFast >= 250) {
    lastFast = ms;
    bool all = ms - lastSlow >= 1000;
    readMeters(all);
    if (all) {
      lastSlow = ms;
      digitalWrite(LED_PIN, supplyLatched ? LOW : (safeMode ? (ms / 250) % 2 : HIGH));
      if (telemetryOn) telemetry();
    }
  }
  protection();
  watchdog();
  buttons();
}

static float settle(uint32_t ms) {          // wait, keep everything serviced, return the average M1 of the last second
  uint32_t t0 = millis(); float sum = 0; int n = 0;
  while (millis() - t0 < ms) {
    service();
    if (millis() - t0 >= ms - 1000 && !isnan(p1)) { sum += p1; n++; }
    delay(20);
  }
  return n ? sum / n : NAN;
}

static void calibrate() {
  if (running()) { Serial.println("Stop the run first (x)."); return; }
  rearm();
  mode = CALIBRATING;
  Serial.println("\n# CALIBRATION: lamps one at a time, M1 measures each step (about 40 s).");
  for (int r = R3; r <= R8; ++r) setRelay(r, false);
  setRelay(R1, true); setRelay(R2, true);
  float base = settle(5000);
  if (isnan(base)) { Serial.println("# M1 is not answering. Check its wiring, diode and address 0x01. Calibration stopped."); mode = IDLE; safeIdle(); return; }
  struct Step { int relay; float *w; const char *name; };
  static const int NSTEP = 5;
  Step steps[NSTEP] = {{R_BATT, &cal.L9, "L3 (R7, battery stand-in)"}, {R4, &cal.L5, "L5 (R4)"}, {R5, &cal.L6, "L6 (R5)"},
                       {R6, &cal.L7, "L7 (R6)"}, {R_EVE, &cal.L4, "L4 (R8, evening)"}};
  Cal old = cal; bool ok = true;
  for (int k = 0; k < NSTEP; ++k) {
    setRelay(steps[k].relay, true);
    float p = settle(4000);
    if (supplyLatched || isnan(p)) { ok = false; break; }
    *steps[k].w = p - base;
    Serial.printf("#  %-26s %6.1f W\n", steps[k].name, p - base);
    base = p;
  }
  float pl8 = m2.power();
  if (!ok) { cal = old; Serial.println("# Calibration stopped: meter lost or supply lost. Old values kept."); mode = IDLE; if (!supplyLatched) safeIdle(); return; }
  cal.L3 = 0;                                        // R3 is a spare
  float l12 = base - (cal.L9 + cal.L5 + cal.L6 + cal.L7 + cal.L4);
  cal.L1 = l12 * 100.0f / 140.0f; cal.L2 = l12 * 40.0f / 140.0f;   // always on together: split by nameplate
  cal.L8 = isnan(pl8) ? cal.L8 : pl8;
  cal.measured = true;
  Serial.printf("#  L1 + L2 (always on)          %6.1f W (split by nameplate)\n#  L8 on M2 (lab UPS socket)     %6.1f W%s\n",
                l12, cal.L8, isnan(pl8) ? " (M2 not answering, rated value kept)" : "");
  if (cal.L9 < 15) Serial.println("# WARNING: the R7 step added under 15 W. The battery stand-in lamp L3 (40 W) is missing or dead.");
  if (l12 > 190) Serial.printf("# WARNING: the always-on load is %.0f W, expected about 160 W (L1 + L2). Something else is on the feeder\n"
                               "#   (a charger, the Pi or a monitor on the bench socket?) or a lamp bypasses its relay.\n", l12);
  for (int k = 0; k < NSTEP; ++k)
    if (*steps[k].w < 5) Serial.printf("# WARNING: %s added under 5 W. Check that lamp and its relay.\n", steps[k].name);
  prefs.begin("gridsetu", false);
  prefs.putBytes("cal", &cal, sizeof cal);
  prefs.end();
  Serial.println("# Saved in flash. Runs now use these measured watts.");
  mode = IDLE;
  safeIdle();
}

// ---------------- status and commands ----------------
static void status() {
  Serial.printf("\n# STATUS mode %s | latched %s | tripped %s | trips %lu\n", modeName(mode), supplyLatched ? "YES (type r)" : "no",
                tripped ? "yes" : "no", (unsigned long)trips);
  Serial.printf("# M1 %.1f W %.1f V | M2 %.1f W | M3 %.1f W   (-1 = not answering)\n",
                isnan(p1) ? -1.0f : p1, isnan(v1) ? -1.0f : v1, isnan(p2) ? -1.0f : p2, isnan(p3) ? -1.0f : p3);
  Serial.printf("# relays R1..R8: %d %d %d %d %d %d %d %d\n", relayOn[0], relayOn[1], relayOn[2], relayOn[3], relayOn[4], relayOn[5], relayOn[6], relayOn[7]);
  Serial.printf("# lamps (%s): L1 %.1f L2 %.1f | groups L5 %.1f L6 %.1f L7 %.1f | battery stand-in L3 %.1f | evening L4 %.1f | critical L8 %.1f W\n",
                cal.measured ? "MEASURED" : "RATED", cal.L1, cal.L2, cal.L5, cal.L6, cal.L7, cal.L9, cal.L4, cal.L8);
}

static void help() {
  Serial.println("\n# GridSetu standalone. Commands: h help | s status | c calibrate | g GridSetu run | b baseline run");
  Serial.println("#   f fail-safe test | i grid-loss test | x stop | r re-arm after a supply loss");
  Serial.println("#   d DEMO: every case in about 80 s for the video (compressed clock)");
  Serial.println("#   1 2 3 override G1 G2 G3 from the dashboard | j telemetry on | k telemetry off");
  Serial.println("#   m METER CHECK (finds why a PZEM does not answer) | a1 a2 a3 set the address of the ONE meter on the bus");
  Serial.println("#   t RELAY TEST: every relay in turn against its own lamp");
  Serial.println("# Order for results: c, then b, then g, then f, then i. Copy the D, E and S lines into a .csv.");
}

static void commands() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (waitAddrDigit && c >= '1' && c <= '3') { waitAddrDigit = false; setMeterAddress(c - '0'); continue; }
    if (waitAddrDigit && c != '\n' && c != '\r') { waitAddrDigit = false; Serial.println("Type a1, a2 or a3."); }
    switch (c) {
      case 'h': help(); break;
      case 's': status(); break;
      case 'g': case 'b': case 'f': case 'i': case 'c':
        if (demoStep >= 0) { Serial.println("The demo is running. Type x to stop it first."); break; }
        if (c == 'c') calibrate();
        else startRun(c == 'g' ? RUN_GRIDSETU : (c == 'b' ? RUN_BASELINE : (c == 'f' ? RUN_FAILSAFE : RUN_ISLAND)));
        break;
      case 'd': startDemo(); break;
      case 'm': meterCheck(); break;
      case 't': relayTest(); break;
      case 'a': waitAddrDigit = true; break;
      case 'x': if (running()) endRun("stopped by the operator"); else stopDemo("stopped by the operator"); break;
      case 'r': rearm(); if (!supplyLatched && !running()) safeIdle(); break;
      case '1': case '2': case '3': householdOverride(c - '1', true); break;
      case 'j': if (!telemetryOn) { telemetryOn = true; Serial.println("# telemetry ON (J lines, one a second)"); } break;
      case 'k': telemetryOn = false; Serial.println("# telemetry OFF"); break;
      default: break;
    }
  }
}

void setup() {
  // relays off before they become outputs, so nothing clicks at boot
  for (int r = 0; r < 8; ++r) { digitalWrite(RELAY_PIN[r], RELAY_OFF_LEVEL); pinMode(RELAY_PIN[r], OUTPUT); relayOn[r] = false; }
  for (int b = 0; b < 3; ++b) pinMode(BTN_PIN[b], INPUT_PULLUP);
  pinMode(LED_PIN, OUTPUT);
  Serial.begin(115200);
  delay(1500);
  prefs.begin("gridsetu", true);
  Cal saved;
  if (prefs.getBytes("cal", &saved, sizeof saved) == sizeof saved && saved.measured) cal = saved;
  prefs.end();
  safeIdle();     // safe start: feeder closed, all homes on, battery stand-in on the grid, evening load off
  Serial.println("\nGridSetu bench ready (Pi dashboard version).");
  help();
  for (int i = 0; i < 4; ++i) { readMeters(true); delay(250); }
  status();
  if (isnan(p1) && isnan(p2) && isnan(p3))
    Serial.println("# No meter answers. Mains ON? Then type m for the METER CHECK.");
}

void loop() {
  commands();
  service();
  demoService();
  if (running()) runStep();
}
