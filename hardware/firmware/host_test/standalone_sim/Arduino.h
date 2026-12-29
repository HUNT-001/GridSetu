#pragma once
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <stdarg.h>
#include <math.h>
#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT 0
#define INPUT_PULLUP 5
extern uint32_t sim_ms;
extern int pinLevel[64];
int simDigitalRead(uint8_t pin);
inline void pinMode(uint8_t, uint8_t) {}
inline void digitalWrite(uint8_t p, uint8_t v) { pinLevel[p] = v; }
inline int digitalRead(uint8_t p) { return simDigitalRead(p); }
inline uint32_t millis() { return sim_ms; }
void simAdvance(uint32_t ms);
inline void delay(uint32_t ms) { simAdvance(ms); }
void simSaw(const char *s);
struct HardwareSerial {
  void begin(unsigned long) {}
  int printf(const char *f, ...) { char b[600]; va_list a; va_start(a, f); int n = vsnprintf(b, sizeof b, f, a); va_end(a); fputs(b, stdout); simSaw(b); return n; }
  void println(const char *s) { puts(s); simSaw(s); }
  int available();
  int read();
};
extern HardwareSerial Serial, Serial2;
