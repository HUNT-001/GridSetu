#pragma once
#include <Arduino.h>
extern unsigned char simFlash[256]; extern size_t simFlashLen;
class Preferences { public: bool begin(const char*, bool) { return true; } void end() {}
  size_t putBytes(const char*, const void *v, size_t n) { memcpy(simFlash, v, n); simFlashLen = n; return n; }
  size_t getBytes(const char*, void *v, size_t n) { if (simFlashLen != n) return 0; memcpy(v, simFlash, n); return n; } };
