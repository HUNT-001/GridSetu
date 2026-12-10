"""Local control of the Wi-Fi smart plug on L7 (group G3). Nothing goes through a cloud.

Tasmota (preferred): HTTP on the lab network. A pause is sent as
    Backlog Power OFF; Delay 170; Power ON
so the plug switches itself back on after 17 s (one 15 s interval plus margin) if the controller
dies: the plug has its own fail-safe, like the relays' watchdog. Check this once during
calibration: some plug builds ignore Delay inside Backlog; if so, use relay R6 instead.

Tuya (fallback): tinytuya on the LAN with the device's local key (pip install tinytuya). It has
no self-restore, so the controller's restore on exit is the only fail-safe: prefer R6.
"""
from __future__ import annotations

import urllib.parse
import urllib.request


class TasmotaPlug:
    def __init__(self, host: str, timeout: float = 1.5):
        self.host, self.timeout = host, timeout

    def _cmd(self, cmnd: str) -> str:
        url = f"http://{self.host}/cm?cmnd=" + urllib.parse.quote(cmnd)
        with urllib.request.urlopen(url, timeout=self.timeout) as r:      # noqa: S310 (LAN device)
            return r.read().decode("utf-8", "replace")

    def set(self, on: bool) -> str:
        return self._cmd("Power ON" if on else "Backlog Power OFF; Delay 170; Power ON")


class TuyaPlug:
    def __init__(self, dev_id: str, address: str, local_key: str, version: float = 3.3):
        import tinytuya  # optional dependency

        self.d = tinytuya.OutletDevice(dev_id, address, local_key)
        self.d.set_version(version)

    def set(self, on: bool) -> str:
        return str(self.d.turn_on() if on else self.d.turn_off())


def from_spec(spec: str | None):
    """'tasmota:192.168.1.50' or 'tuya:<id>:<ip>:<key>' or None (use relay R6)."""
    if not spec:
        return None
    kind, _, rest = spec.partition(":")
    if kind == "tasmota":
        return TasmotaPlug(rest)
    if kind == "tuya":
        dev_id, ip, key = rest.split(":", 2)
        return TuyaPlug(dev_id, ip, key)
    raise ValueError(f"unknown plug spec {spec!r}")
