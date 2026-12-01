# Resident phone screens (design mock-ups)

What a resident sees on a stress evening. Each image shows the same screen in English and Tamil. The touchpoints follow [`../SERVICE_BLUEPRINT.md`](../SERVICE_BLUEPRINT.md).

| Screen | When | Image |
|---|---|---|
| Pause notice | 17:00, before the evening window: an AC or water heater may be paused; one tap or an SMS reply overrides it | [`pause_notice.png`](pause_notice.png) |
| Override | The resident overrides: the appliance comes back on, the override is recorded and never refused, and the next home in the rotation covers | [`override.png`](override.png) |
| Weekly summary | Sunday: how long the home was paused, how many homes shared the pauses, overrides honoured, critical loads | [`weekly_summary.png`](weekly_summary.png) |

These are design mock-ups, not a running app. Every figure on them comes from `outputs/results.json` (the simulated stress week) or `config/city.yaml`. Run `python scripts/make_mockups.py` to rebuild the HTML and the PNGs (rendered with a local Chrome or Edge) after the model changes.

The Tamil text has not yet been reviewed by a native speaker. Check it before it goes into the deck or the form.
