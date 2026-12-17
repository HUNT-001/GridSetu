#pragma once
#define WIFI_STA 1
#define WL_CONNECTED 3
struct WiFiClass{void mode(int){} void begin(const char*,const char*){} int status(){return 3;}}; extern WiFiClass WiFi;
struct WiFiClient{};
inline void configTime(long,int,const char*,const char*){}
