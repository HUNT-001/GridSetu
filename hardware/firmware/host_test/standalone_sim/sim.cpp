// PC bench simulation for gridsetu_standalone.ino: relays, lamps, three PZEMs with ~0.8 s reading lag,
// buttons, E-stop, lab UPS socket, and timed serial commands.
#include "Arduino.h"
#include <string>
#include <deque>
#include <vector>
uint32_t sim_ms = 0; int pinLevel[64]; unsigned char simFlash[256]; size_t simFlashLen = 0;
HardwareSerial Serial, Serial2;
static const int RP[8] = {4, 5, 6, 7, 15, 16, 17, 18};
static bool rel(int r) { return pinLevel[RP[r]] == LOW; }   // active-LOW
bool supplyOn = true, labUps = true;
// actual lamp watts (not the rated ones, so calibration matters)
static const float W_L1 = 98.0f, W_L2 = 59.0f, W_L3 = 41.0f, W_L4 = 24.5f, W_L5 = 24.8f, W_L6 = 25.3f, W_L7 = 24.6f, W_L8 = 39.5f, W_L9 = 40.2f;
struct Snap { uint32_t t; float m1, m3; };
std::deque<Snap> hist;
static void physics() {
  bool live = supplyOn && rel(0) && rel(1);
  float m1 = NAN, m3 = NAN;
  if (live) {
    m3 = (rel(3) ? W_L5 : 0) + (rel(4) ? W_L6 : 0) + (rel(5) ? W_L7 : 0);
    m1 = W_L1 + W_L2 + m3 + (rel(2) ? W_L9 : 0) + (rel(6) ? W_L3 : 0) + (rel(7) ? W_L4 : 0);
  }
  if (hist.empty() || sim_ms - hist.back().t >= 10) hist.push_back({sim_ms, m1, m3});
  while (hist.size() > 2 && sim_ms - hist[1].t >= 800) hist.pop_front();   // keep ~0.8 s of history
}
float simPzem(uint8_t addr, bool volt) {
  physics();
  const Snap &s = hist.front();                                              // the reading ~0.8 s old
  float noise = ((sim_ms * 2654435761u) >> 24) / 255.0f * 0.6f - 0.3f;
  if (addr == 1) return isnan(s.m1) ? NAN : (volt ? 229.5f : s.m1 + noise);
  if (addr == 3) return isnan(s.m3) ? NAN : (volt ? 229.5f : s.m3 + noise);
  if (addr == 2) return labUps ? (volt ? 229.0f : W_L8 + noise) : NAN;
  return NAN;
}
// buttons: pressed between [start, end)
struct Press { int pin; uint32_t a, b; };
std::vector<Press> presses;
int simDigitalRead(uint8_t pin) { for (auto &p : presses) if (p.pin == pin && sim_ms >= p.a && sim_ms < p.b) return LOW; return HIGH; }
// serial input queue
std::deque<std::pair<uint32_t, char>> input;
int HardwareSerial::available() { return !input.empty() && input.front().first <= sim_ms; }
int HardwareSerial::read() { char c = input.front().second; input.pop_front(); return c; }
void simAdvance(uint32_t ms) { sim_ms += ms; physics(); }
uint32_t promptAt = 0;
void simSaw(const char *s) { if (strstr(s, "PRESS BUTTON B1")) promptAt = sim_ms; }
#include "../../gridsetu_standalone/gridsetu_standalone.ino"
int main(int argc, char **argv) {
  std::string plan = argc > 1 ? argv[1] : "cbg";
  setup();
  uint32_t t = sim_ms + 1000;
  for (char c : plan) {
    if (c == 'E') continue;
    input.push_back({t, c});
    t += (c == 'g' || c == 'b') ? 545000 : (c == 'c' ? 45000 : (c == 'f' || c == 'i') ? 65000 : 3000);
  }
  bool estopTest = plan.find('E') != std::string::npos;
  uint32_t end = t + 2000; uint32_t estopAt = estopTest ? end : 0;
  if (argc > 2) { estopTest = true; estopAt = (uint32_t)atol(argv[2]); }
  if (estopTest && argc <= 2) end += 20000;
  bool pressed = false;
  while (sim_ms < end) {
    if (promptAt && !pressed) { presses.push_back({1, promptAt + 2000, promptAt + 2300}); pressed = true; }
    if (pressed && promptAt == 0) pressed = false;
    if (promptAt && sim_ms > promptAt + 3000) { promptAt = 0; pressed = false; }
    if (estopTest && sim_ms == estopAt) { supplyOn = false; puts("SIM: E-stop pressed"); }
    if (estopTest && sim_ms == estopAt + 5000) { supplyOn = true; puts("SIM: E-stop released"); }
    if (estopTest && sim_ms == estopAt + 10000) { puts("SIM: status after release"); input.push_back({sim_ms, 's'}); }
    if (estopTest && sim_ms == estopAt + 12000) { input.push_back({sim_ms, 'r'}); input.push_back({sim_ms + 2000, 's'}); }
    loop();
    simAdvance(5);
  }
}
