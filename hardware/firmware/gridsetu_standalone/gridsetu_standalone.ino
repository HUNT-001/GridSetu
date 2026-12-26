// =====================================================================================================
// GridSetu bench, STANDALONE ESP32-S3 firmware (no laptop, no Wi-Fi)
// -----------------------------------------------------------------------------------------------------
// Runs the whole bench on one ESP32-S3: the evening load profile, the GridSetu controller (fair
// household rotation, virtual battery, escalation, two DISCOM calls), the emulated DISCOM breaker,
// household override buttons, the supply-loss interlock and a controller-stop fail-safe test.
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
//
// Wiring (as built): relays IN1..IN8 = GPIO 4, 5, 6, 7, 15, 16, 17, 18 (active-LOW board)
//   R1 feeder L, R2 feeder N, R3 -> L9 (40 W battery stand-in), R4 -> L5 (G1), R5 -> L6 (G2),
//   R6 -> L7 (G3), R7 -> L3 (40 W evening), R8 -> L4 (25 W evening). L1 100 W, L2 60 W always on.
//   L8 (40 W critical) is on the lab UPS socket and measured by M2. Buttons B1..B3 = GPIO 1, 2, 42.
//   PZEM bus: RX = GPIO 40, TX = GPIO 41; M1 0x01 feeder, M2 0x02 critical, M3 0x03 groups.
// =====================================================================================================

#include <Arduino.h>
#include <PZEM004Tv30.h>
#include <Preferences.h>
#include <math.h>

// ---------------- pins ----------------
static const uint8_t RELAY_PIN[8] = {4, 5, 6, 7, 15, 16, 17, 18};
static const uint8_t BTN_PIN[3] = {1, 2, 42};
#ifdef RGB_BUILTIN
static const uint8_t LED_PIN = RGB_BUILTIN;
#else
static const uint8_t LED_PIN = 2;
#endif
static const uint8_t PZEM_RX = 40, PZEM_TX = 41;
enum { R1 = 0, R2, R3, R4, R5, R6, R7, R8 };
// All types are declared here, before the first function, because the Arduino IDE inserts its own
// function prototypes just above the first function in the sketch.
enum Mode { IDLE, RUN_GRIDSETU, RUN_BASELINE, RUN_FAILSAFE, RUN_ISLAND, CALIBRATING };
static const uint8_t GROUP_RELAY[3] = {R4, R5, R6};

// ---------------- bench constants (same values as the laptop controller) ----------------
static const float LIMIT_W = 300.0f;          // feeder capacity 300 kW -> 300 W
static const float TARGET_MARGIN = 0.97f;     // controller aims for 97 % of the limit
static const uint32_t TRIP_AFTER_MS = 30000;  // emulated breaker: over the limit this long -> trip
static const uint32_t TRIP_HOLD_MS = 60000;   // breaker stays open this long (1 simulated hour)
static const uint32_t OVERRIDE_MS = 60000;    // household override length
static const uint32_t WATCHDOG_MS = 5000;     // controller silent this long -> safe state
static const float INTERVAL_S = 15.0f;        // one 15-minute dispatch interval
static const float INTERVAL_H = 0.25f;        // the same interval in simulated hours
static const float RUN_S = 540.0f;            // 15:00 -> 24:00
static const float SCALE_TIME = 60.0f;        // 1 bench s = 1 simulated minute
static const float TOL_W = 3.0f;              // escalation dead band

static const float BATT_WH = 200.0f, SOC_MIN = 0.10f, SOC_MAX = 0.95f, SOC_START = 0.80f;
static const float ETA_CH = 0.95f, ETA_DIS = 0.95f, RESERVE_H = 2.0f, CHARGE_MAX_W = 100.0f;

// Evening profile (bench seconds): L3 18:00-20:00, L4 18:00-22:00. Everything else on all evening.
static const float L3_ON = 180.0f, L3_OFF = 300.0f, L4_ON = 180.0f, L4_OFF = 420.0f;
// EMULATED solar, hourly from 15:00 (simulator peak day, kW on the feeder = W on the bench)
static const float SOLAR_HOURLY[10] = {67.3f, 42.4f, 22.9f, 1.3f, 0, 0, 0, 0, 0, 0};
// MOCK DISCOM calls: one inside the offer, one far above it
struct Call { float t; const char *id; float reduceW; float durS; };
static const Call CALLS[2] = {{60.0f, "call-1", 30.0f, 15.0f}, {450.0f, "call-2", 200.0f, 15.0f}};
static const float PROMPT_B1_T = 240.0f;      // operator presses B1 at 19:00 in the GridSetu run

// ---------------- calibration (measured lamp watts, kept in flash) ----------------
struct Cal { float L1, L2, L3, L4, L5, L6, L7, L8, L9; bool measured; };
Cal cal = {100, 60, 40, 25, 25, 25, 25, 40, 40, false};   // rated until `c` is run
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

// ---------------- helpers ----------------
static float runT() { return (millis() - runStartMs) / 1000.0f; }

static void simClock(float t, char *out) {
  int m = (int)lroundf(15 * 60 + t * SCALE_TIME / 60.0f);
  sprintf(out, "%02d:%02d", (m / 60) % 24, m % 60);
}

static uint32_t nextRand() { rng = rng * 1664525u + 1013904223u; return rng; }

static bool overridden(int g) { return millis() < overrideUntil[g]; }

static bool running() { return mode == RUN_GRIDSETU || mode == RUN_BASELINE || mode == RUN_FAILSAFE || mode == RUN_ISLAND; }

static bool controllerActs() { return (mode == RUN_GRIDSETU || mode == RUN_FAILSAFE || mode == RUN_ISLAND) && !controllerStopped && !safeMode; }

static void event(const char *fmt, float a, float b) {
  char clk[6]; simClock(running() ? runT() : 0, clk);
  Serial.printf("E,%.1f,%s,", running() ? runT() : millis() / 1000.0f, clk);
  Serial.printf(fmt, a, b);
  Serial.printf("\n");
}

// The one place a relay changes. While latched, a relay may only open.
static void setRelay(int r, bool on) {
  if (supplyLatched && on) return;
  if (relayOn[r] == on) return;
  relayOn[r] = on;
  digitalWrite(RELAY_PIN[r], on ? LOW : HIGH);   // active-LOW board
  if ((r == R1 || r == R2) && on && relayOn[R1] && relayOn[R2]) feedClosedMs = millis();
}

static void allRelaysOff() { for (int r = R1; r <= R8; ++r) setRelay(r, false); }

// Safe idle: feeder closed (unless the breaker is open), all homes on, L9 on the grid, profile loads off.
static void safeIdle() {
  if (!tripped) { setRelay(R1, true); setRelay(R2, true); }
  for (int r = R3; r <= R6; ++r) setRelay(r, true);
  setRelay(R7, false); setRelay(R8, false);
}

// ---------------- metering ----------------
static void latchSupplyLoss() {
  supplyLatched = true;
  allRelaysOff();
  event("supply_lost: E-stop, MCB, RCCB or coil supply opened. All relays latched OFF. Type r to re-arm.", NAN, NAN);
}

static void readMeters(bool all) {
  float p = m1.power();
  p1 = p;
  if (!isnan(p)) {
    m1Seen = true; m1Miss = 0;
    if (running() && p > maxP1) maxP1 = p;
  } else if (m1Seen && !supplyLatched && !tripped && relayOn[R1] && relayOn[R2] && millis() - feedClosedMs > 3000) {
    if (++m1Miss >= 3) latchSupplyLoss();   // three misses in a row (about 0.75 s) with the feeder closed
  }
  if (all) { v1 = m1.voltage(); p2 = m2.power(); p3 = m3.power(); }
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
      if (!(mode == RUN_ISLAND && runT() >= 20 && runT() < 40)) { setRelay(R1, true); setRelay(R2, true); }
      event("breaker_reclose: R1 + R2 closed after 60 s", NAN, NAN);
    }
    return;
  }
  if (!isnan(p1) && p1 > LIMIT_W) {
    if (!overSinceMs) overSinceMs = ms ? ms : 1;
    if (ms - overSinceMs >= TRIP_AFTER_MS) {
      tripped = true; trips++;
      tripUntilMs = ms + TRIP_HOLD_MS; overSinceMs = 0;
      setRelay(R1, false); setRelay(R2, false);
      event("TRIP: M1 %.1f W above the 300 W limit for 30 s. R1 + R2 open for 60 s. Trips so far: %.0f", p1, (float)trips);
    }
  } else {
    overSinceMs = 0;
  }
}

// If the controller goes silent during a run, the edge restores every home and puts L9 back on the grid.
static void watchdog() {
  if (supplyLatched || !running() || safeMode) return;
  if ((mode == RUN_GRIDSETU || mode == RUN_FAILSAFE || mode == RUN_ISLAND) && millis() - lastCtlBeatMs > WATCHDOG_MS) {
    safeMode = true;
    for (int r = R3; r <= R6; ++r) setRelay(r, true);
    batteryOn = false;
    for (int g = 0; g < 3; ++g) paused[g] = false;
    event("watchdog_safe: controller silent for 5 s. All homes on, L9 back on the grid.", NAN, NAN);
  }
}

static void buttons() {
  static uint32_t lastPress[3] = {0, 0, 0};
  if (supplyLatched) return;
  for (int b = 0; b < 3; ++b) {
    if (digitalRead(BTN_PIN[b]) == LOW && millis() - lastPress[b] > 500) {
      lastPress[b] = millis();
      overrideUntil[b] = millis() + OVERRIDE_MS;
      paused[b] = false;
      setRelay(GROUP_RELAY[b], true);
      overridesPressed++;
      event("button: B%.0f pressed. Group on for 60 s; pause commands for it are refused.", (float)(b + 1), NAN);
    }
  }
}

// ---------------- the evening load profile (the "harness") ----------------
static void harness(float t) {
  if (supplyLatched) return;
  if (mode == RUN_GRIDSETU || mode == RUN_BASELINE) {
    setRelay(R7, t >= L3_ON && t < L3_OFF);
    setRelay(R8, t >= L4_ON && t < L4_OFF);
  } else if (mode == RUN_FAILSAFE) {        // the fail-safe test starts at the peak
    setRelay(R7, true); setRelay(R8, true);
  } else if (mode == RUN_ISLAND) {          // grid lost from 20 s to 40 s (20 simulated minutes)
    setRelay(R7, false); setRelay(R8, false);
    bool lost = t >= 20 && t < 40;
    static bool wasLost = false;
    if (lost && !wasLost) { setRelay(R1, false); setRelay(R2, false); event("grid_lost: R1 + R2 opened by the test (feeder dead). L8 stays on its own supply.", NAN, NAN); }
    if (!lost && wasLost && !tripped) { setRelay(R1, true); setRelay(R2, true); event("grid_back: R1 + R2 closed", NAN, NAN); }
    wasLost = lost;
  }
}

// ---------------- EMULATED solar ----------------
static float solarW(float t) {
  float h = t * SCALE_TIME / 3600.0f;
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
  float dtH = dtS * SCALE_TIME / 3600.0f;
  if (dtH <= 0) return 0;
  if (batteryOn) {
    socWh -= criticalW() * dtH / ETA_DIS;
    if (socWh <= floorWh()) {                 // never dig into the 2-hour critical reserve
      socWh = floorWh();                      // hand L9 back to the grid at the reserve, not below it
      batteryOn = false; reserveBlocks++;
      event("reserve_reached: virtual battery at %.1f Wh. L9 back on the grid.", socWh, NAN);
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
  setRelay(R3, !batteryOn);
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
  float frac = fmaxf(0, 1.0f - (t - intervalStart) / INTERVAL_S) * INTERVAL_H;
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
  callReq[k] = CALLS[k].reduceW;
  if (!(mode == RUN_GRIDSETU) || !controllerActs()) {
    event("discom_call: %.0f W requested; declined (no coordination in this mode)", CALLS[k].reduceW, NAN);
    return false;
  }
  float offer = offerW();
  float acc = fminf(CALLS[k].reduceW, offer);
  callOffer[k] = offer; callAcc[k] = acc;
  callActive = true; callTargetW = net - acc; callUntilT = t + CALLS[k].durS;
  if (!isnan(p1)) { markTargetW = p1 - acc + 3; markStartMs = millis(); markArmed = true; }
  char ck[6]; simClock(t, ck);
  Serial.printf("E,%.1f,%s,discom_call,%s,requested %.0f W,offer %.1f W,accepted %.1f W,declined %.1f W\n",
                t, ck, CALLS[k].id, CALLS[k].reduceW, offer, acc, CALLS[k].reduceW - acc);
  if (t >= nextInterval - 1.0f) {               // on an interval boundary: plan the interval whole
    nextInterval = (floorf(t / INTERVAL_S + 0.5f) + 1) * INTERVAL_S;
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
  if (!relayOn[R3] && !batteryOn) applyPolicy();     // reserve reached: L9 back on the grid
  if (isnan(p1)) return;                             // no feeder reading (grid lost): hold the plan
  float net = p1 - (sol - charge);
  lastCharge = charge; lastNet = net;
  for (int k = 0; k < 2; ++k)
    if (!callDone[k] && t >= CALLS[k].t && discomCall(k, t, net)) return;   // acted on this second
  float target = targetW(t);
  if (t >= nextInterval) {
    nextInterval = (floorf(t / INTERVAL_S) + 1) * INTERVAL_S;   // fixed 15 s grid
    planInterval(t, net, target);
  } else {
    escalate(t, net, target);
  }
}

// ---------------- runs ----------------
static void resetRunState() {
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
  runDurS = (m == RUN_GRIDSETU || m == RUN_BASELINE) ? RUN_S : 60.0f;
  tripped = false; overSinceMs = 0;
  safeIdle();
  runStartMs = millis();
  Serial.printf("\n# RUN %s, %.0f s. Calibration: %s. Labels: power MEASURED (bench 1:1000), solar EMULATED, battery VIRTUAL, DISCOM calls MOCK.\n",
                modeName(m), runDurS, cal.measured ? "MEASURED" : "RATED (run c first)");
  Serial.println("# D,t_s,sim_time,p1_W,p2_W,p3_W,v_V,solar_W,charge_W,net_W,target_W,soc_Wh,battery,paused,relays_R1..R8,trip,trips,ovr,safe");
}

static void summary(const char *why) {
  Serial.printf("\n# SUMMARY %s (%s)\n", modeName(mode), why);
  Serial.printf("S,max_p1_W,%.1f\nS,seconds_over_300W,%.0f\nS,breaker_trips,%lu\n", maxP1, secsOver, (unsigned long)trips);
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
                      CALLS[k].id, callReq[k], callOffer[k], callAcc[k], callReq[k] - callAcc[k], callReliefMs[k]);
  }
  Serial.printf("S,overrides_pressed,%lu\nS,calibration,%s\n# END\n", (unsigned long)overridesPressed, cal.measured ? "measured" : "rated");
}

static void endRun(const char *why) {
  if (!running()) return;
  summary(why);
  mode = IDLE;
  if (!supplyLatched) safeIdle();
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
  if (mode == RUN_FAILSAFE && !controllerStopped && t >= 20) {
    controllerStopped = true;
    event("controller_stopped: the decision logic stops on purpose (fail-safe test). Watch the edge restore the homes.", NAN, NAN);
  }
  bool promptRun = (mode == RUN_GRIDSETU && t >= PROMPT_B1_T) || (mode == RUN_FAILSAFE && t >= 40);
  if (promptRun && !promptedB1) { promptedB1 = true; Serial.println("\n>>> PRESS BUTTON B1 NOW (household override) <<<\n"); }
  static uint32_t lastSec = 0;
  if (millis() - lastSec >= 1000) {
    lastSec = millis();
    if (!isnan(p1) && p1 > LIMIT_W) secsOver += 1;
    for (int g = 0; g < 3; ++g) if (!relayOn[GROUP_RELAY[g]]) pauseSecs[g] += 1;
    if (controllerActs()) controllerTick(t);
    if (mode == RUN_BASELINE)
      for (int k = 0; k < 2; ++k) if (!callDone[k] && t >= CALLS[k].t) discomCall(k, t, isnan(p1) ? 0 : p1);
    logRow(t);
  }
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
  Step steps[6] = {{R3, &cal.L9, "L9 (R3, battery stand-in)"}, {R4, &cal.L5, "L5 (R4)"}, {R5, &cal.L6, "L6 (R5)"},
                   {R6, &cal.L7, "L7 (R6)"}, {R7, &cal.L3, "L3 (R7)"}, {R8, &cal.L4, "L4 (R8)"}};
  Cal old = cal; bool ok = true;
  for (int k = 0; k < 6; ++k) {
    setRelay(steps[k].relay, true);
    float p = settle(4000);
    if (supplyLatched || isnan(p)) { ok = false; break; }
    *steps[k].w = p - base;
    Serial.printf("#  %-26s %6.1f W\n", steps[k].name, p - base);
    base = p;
  }
  float pl8 = m2.power();
  if (!ok) { cal = old; Serial.println("# Calibration stopped: meter lost or supply lost. Old values kept."); mode = IDLE; if (!supplyLatched) safeIdle(); return; }
  float l12 = base - (cal.L9 + cal.L5 + cal.L6 + cal.L7 + cal.L3 + cal.L4);
  cal.L1 = l12 * 100.0f / 160.0f; cal.L2 = l12 * 60.0f / 160.0f;   // always on together: split by nameplate
  cal.L8 = isnan(pl8) ? cal.L8 : pl8;
  cal.measured = true;
  Serial.printf("#  L1 + L2 (always on)          %6.1f W (split by nameplate)\n#  L8 on M2 (lab UPS socket)     %6.1f W%s\n",
                l12, cal.L8, isnan(pl8) ? " (M2 not answering, rated value kept)" : "");
  if (cal.L9 < 15) Serial.println("# WARNING: the R3 step added under 15 W. Lamp L9 (40 W) is missing or dead: fix it and calibrate again.");
  for (int k = 0; k < 6; ++k)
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
  Serial.printf("# lamps (%s): L1 %.1f L2 %.1f L3 %.1f L4 %.1f L5 %.1f L6 %.1f L7 %.1f L8 %.1f L9 %.1f W\n",
                cal.measured ? "MEASURED" : "RATED", cal.L1, cal.L2, cal.L3, cal.L4, cal.L5, cal.L6, cal.L7, cal.L8, cal.L9);
}

static void help() {
  Serial.println("\n# GridSetu standalone. Commands: h help | s status | c calibrate | g GridSetu run | b baseline run");
  Serial.println("#   f fail-safe test | i grid-loss test | x stop | r re-arm after a supply loss");
  Serial.println("# Order for results: c, then b, then g, then f, then i. Copy the D, E and S lines into a .csv.");
}

static void commands() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    switch (c) {
      case 'h': help(); break;
      case 's': status(); break;
      case 'c': calibrate(); break;
      case 'g': startRun(RUN_GRIDSETU); break;
      case 'b': startRun(RUN_BASELINE); break;
      case 'f': startRun(RUN_FAILSAFE); break;
      case 'i': startRun(RUN_ISLAND); break;
      case 'x': endRun("stopped by the operator"); break;
      case 'r': rearm(); if (!supplyLatched && !running()) safeIdle(); break;
      default: break;
    }
  }
}

void setup() {
  // relays off before they become outputs, so nothing clicks at boot
  for (int r = 0; r < 8; ++r) { digitalWrite(RELAY_PIN[r], HIGH); pinMode(RELAY_PIN[r], OUTPUT); relayOn[r] = false; }
  for (int b = 0; b < 3; ++b) pinMode(BTN_PIN[b], INPUT_PULLUP);
  pinMode(LED_PIN, OUTPUT);
  Serial.begin(115200);
  delay(1500);
  prefs.begin("gridsetu", true);
  Cal saved;
  if (prefs.getBytes("cal", &saved, sizeof saved) == sizeof saved && saved.measured) cal = saved;
  prefs.end();
  safeIdle();     // safe start: feeder closed, all homes on, L9 on the grid, profile loads off
  Serial.println("\nGridSetu standalone ready.");
  help();
  status();
}

void loop() {
  commands();
  service();
  if (running()) runStep();
}
