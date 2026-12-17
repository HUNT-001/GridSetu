#pragma once
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <math.h>
typedef uint8_t byte; typedef bool boolean;
#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT 0
#define INPUT_PULLUP 5
inline void pinMode(uint8_t,uint8_t){} inline void digitalWrite(uint8_t,uint8_t){} inline int digitalRead(uint8_t){return 1;}
inline uint32_t millis(){return 0;}
struct HardwareSerial{void begin(unsigned long){} void println(const char*){} };
extern HardwareSerial Serial, Serial2;
