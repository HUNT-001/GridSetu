#pragma once
#include <Arduino.h>
float simPzem(uint8_t addr, bool volt);
class PZEM004Tv30 { uint8_t a; public: PZEM004Tv30(HardwareSerial&, uint8_t, uint8_t, uint8_t addr) : a(addr) {}
  float power() { return simPzem(a, false); } float voltage() { return simPzem(a, true); } };
