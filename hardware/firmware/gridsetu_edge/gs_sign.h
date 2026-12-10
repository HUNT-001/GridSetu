// gs_sign.h - canonical payload and MAC message, byte-identical to src/gridsetu/security.py
//
// Python side:  canonical(payload) = json.dumps(payload, sort_keys=True,
//                                              separators=(",", ":"), ensure_ascii=True)
//               msg = key_id | f"{ts:.3f}" | seq | nonce | canonical(payload)
//
// The edge device only accepts FLAT payloads whose values are strings or integers and whose
// keys and string values use the characters [A-Za-z0-9_.:-]. Anything else is rejected as
// "malformed" before the MAC is checked. That keeps the C rebuild of the canonical JSON exact
// (no float formatting, no escaping) and costs nothing: every bench command fits that shape.
//
// Plain C99, no Arduino headers, so the same file is compiled on the ESP32 and tested on a PC.
#ifndef GS_SIGN_H
#define GS_SIGN_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GS_MAX_FIELDS 8
#define GS_MAX_KEY 24
#define GS_MAX_STR 40

typedef struct {
  char key[GS_MAX_KEY + 1];
  int is_int;          // 1: integer value, 0: string value
  long long ival;
  char sval[GS_MAX_STR + 1];
} gs_field;

typedef struct {
  gs_field f[GS_MAX_FIELDS];
  int n;
} gs_payload;

// 1 if every character of s is allowed in a key or string value.
int gs_safe_token(const char *s);

// Add a field; returns 0 on success, -1 if full, too long or unsafe.
int gs_add_str(gs_payload *p, const char *key, const char *val);
int gs_add_int(gs_payload *p, const char *key, long long val);

// Write canonical JSON (keys sorted by byte value, no spaces) into out.
// Returns the length written, or -1 if out is too small.
int gs_canonical(const gs_payload *p, char *out, size_t cap);

// Build "key_id|ts|seq|nonce|canonical". ts is formatted with "%.3f" exactly as Python does.
int gs_mac_message(const char *key_id, double ts, long long seq, const char *nonce,
                   const gs_payload *p, char *out, size_t cap);

// Constant-time comparison of two lowercase hex strings of equal length.
int gs_hex_equal(const char *a, const char *b);

// Lowercase hex encoding of a binary digest.
void gs_to_hex(const uint8_t *bin, size_t n, char *out);

#ifdef __cplusplus
}
#endif
#endif
