#pragma once
#include <Arduino.h>
#include <WiFi.h>
class PubSubClient{public: PubSubClient(WiFiClient&){}
 boolean setBufferSize(uint16_t){return true;} boolean connect(const char*){return true;} boolean connected(){return true;}
 boolean publish(const char*, const uint8_t*, unsigned int, boolean){return true;} boolean subscribe(const char*, uint8_t){return true;}
 PubSubClient& setServer(const char*, uint16_t){return *this;} PubSubClient& setCallback(void(*)(char*,uint8_t*,unsigned int)){return *this;} boolean loop(){return true;}};
