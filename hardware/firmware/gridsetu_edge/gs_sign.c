// gs_sign.c - see gs_sign.h
#include "gs_sign.h"

#include <stdio.h>
#include <string.h>

int gs_safe_token(const char *s) {
  if (!s) return 0;
  for (; *s; ++s) {
    char c = *s;
    int ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
             c == '_' || c == '.' || c == ':' || c == '-';
    if (!ok) return 0;
  }
  return 1;
}

static gs_field *next_field(gs_payload *p, const char *key) {
  if (p->n >= GS_MAX_FIELDS || strlen(key) > GS_MAX_KEY || !gs_safe_token(key)) return NULL;
  for (int i = 0; i < p->n; ++i)
    if (strcmp(p->f[i].key, key) == 0) return NULL;  // duplicate key
  gs_field *f = &p->f[p->n];
  memset(f, 0, sizeof(*f));
  strcpy(f->key, key);
  return f;
}

int gs_add_str(gs_payload *p, const char *key, const char *val) {
  if (!val || strlen(val) > GS_MAX_STR || !gs_safe_token(val)) return -1;
  gs_field *f = next_field(p, key);
  if (!f) return -1;
  f->is_int = 0;
  strcpy(f->sval, val);
  p->n++;
  return 0;
}

int gs_add_int(gs_payload *p, const char *key, long long val) {
  gs_field *f = next_field(p, key);
  if (!f) return -1;
  f->is_int = 1;
  f->ival = val;
  p->n++;
  return 0;
}

int gs_canonical(const gs_payload *p, char *out, size_t cap) {
  int idx[GS_MAX_FIELDS];
  for (int i = 0; i < p->n; ++i) idx[i] = i;
  // insertion sort by key, byte order (same as Python's sort of str for ASCII keys)
  for (int i = 1; i < p->n; ++i) {
    int k = idx[i], j = i - 1;
    while (j >= 0 && strcmp(p->f[idx[j]].key, p->f[k].key) > 0) {
      idx[j + 1] = idx[j];
      --j;
    }
    idx[j + 1] = k;
  }
  size_t len = 0;
  int w;
#define PUT(...)                                                        \
  do {                                                                  \
    w = snprintf(out + len, cap > len ? cap - len : 0, __VA_ARGS__);    \
    if (w < 0 || (size_t)w >= (cap > len ? cap - len : 0)) return -1;   \
    len += (size_t)w;                                                   \
  } while (0)
  PUT("{");
  for (int i = 0; i < p->n; ++i) {
    const gs_field *f = &p->f[idx[i]];
    if (f->is_int)
      PUT("%s\"%s\":%lld", i ? "," : "", f->key, f->ival);
    else
      PUT("%s\"%s\":\"%s\"", i ? "," : "", f->key, f->sval);
  }
  PUT("}");
#undef PUT
  return (int)len;
}

int gs_mac_message(const char *key_id, double ts, long long seq, const char *nonce,
                   const gs_payload *p, char *out, size_t cap) {
  if (!gs_safe_token(key_id) || !gs_safe_token(nonce)) return -1;
  int n = snprintf(out, cap, "%s|%.3f|%lld|%s|", key_id, ts, seq, nonce);
  if (n < 0 || (size_t)n >= cap) return -1;
  int c = gs_canonical(p, out + n, cap - (size_t)n);
  if (c < 0) return -1;
  return n + c;
}

int gs_hex_equal(const char *a, const char *b) {
  size_t la = strlen(a), lb = strlen(b);
  unsigned char diff = (unsigned char)(la != lb);
  size_t n = la < lb ? la : lb;
  for (size_t i = 0; i < n; ++i) diff |= (unsigned char)(a[i] ^ b[i]);
  return diff == 0;
}

void gs_to_hex(const uint8_t *bin, size_t n, char *out) {
  static const char *hx = "0123456789abcdef";
  for (size_t i = 0; i < n; ++i) {
    out[2 * i] = hx[bin[i] >> 4];
    out[2 * i + 1] = hx[bin[i] & 15];
  }
  out[2 * n] = 0;
}
