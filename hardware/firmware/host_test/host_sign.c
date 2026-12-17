// host_sign.c - PC test harness for gs_sign.c (compiled by tests/test_bench.py with gcc + OpenSSL).
// Reads tab-separated vectors on stdin:
//   key_id  ts_json_text  seq  nonce  key_hex  field...
// where each field is  s:name=value  or  i:name=value.
// Prints one line per vector:  <hex signature>  <canonical payload>
// The Python test compares both with security.Signer, so the edge device and the controller
// provably agree byte for byte.
#include <openssl/hmac.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../gridsetu_edge/gs_sign.h"

static int unhex(const char *h, unsigned char *out) {
  size_t n = strlen(h) / 2;
  for (size_t i = 0; i < n; ++i) {
    unsigned v;
    if (sscanf(h + 2 * i, "%2x", &v) != 1) return -1;
    out[i] = (unsigned char)v;
  }
  return (int)n;
}

int main(void) {
  char line[2048];
  while (fgets(line, sizeof line, stdin)) {
    line[strcspn(line, "\r\n")] = 0;
    char *tok[32];
    int nt = 0;
    for (char *t = strtok(line, "\t"); t && nt < 32; t = strtok(NULL, "\t")) tok[nt++] = t;
    if (nt < 5) continue;
    gs_payload p = {0};
    int bad = 0;
    for (int i = 5; i < nt; ++i) {
      char *eq = strchr(tok[i], '=');
      if (!eq || tok[i][1] != ':') { bad = 1; break; }
      *eq = 0;
      const char *name = tok[i] + 2, *val = eq + 1;
      int r = tok[i][0] == 'i' ? gs_add_int(&p, name, atoll(val)) : gs_add_str(&p, name, val);
      if (r) { bad = 1; break; }
    }
    if (bad) { puts("REJECTED"); continue; }
    double ts = strtod(tok[1], NULL);  // what ArduinoJson hands the firmware
    char msg[1024];
    int ml = gs_mac_message(tok[0], ts, atoll(tok[2]), tok[3], &p, msg, sizeof msg);
    if (ml < 0) { puts("REJECTED"); continue; }
    unsigned char key[64], dig[32];
    unsigned dl = 0;
    int kl = unhex(tok[4], key);
    HMAC(EVP_sha256(), key, kl, (unsigned char *)msg, (size_t)ml, dig, &dl);
    char hex[65];
    gs_to_hex(dig, 32, hex);
    char canon[512];
    gs_canonical(&p, canon, sizeof canon);
    printf("%s %s\n", hex, canon);
  }
  return 0;
}
