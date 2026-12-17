# How the Reliability Reserve would plug into a utility: OpenADR 3.0 and IEC 61968-5

**Status: a mapping on paper. No OpenADR code exists in this repository, no VTN has been tested, and nothing here
is certified or integrated with any DISCOM.** The mock ADMS (`/adms/ingest`, and the bench's signed MQTT calls) is
ours. This note answers one question a juror may ask: "Our control room speaks standard protocols. How does this
reach it?"

## Two standards, two jobs

| Standard | Where it fits | What GridSetu sends |
|---|---|---|
| IEC 61968-5 (DER group forecast, CIM) | Planning side: ADMS / DERMS, day ahead | The Reliability Reserve object (`reserve.py`, `cim_profile`) |
| OpenADR 3.0 (REST, JSON, optional MQTT notifications) | Operations side: events down, reports up, between a utility server and a flexible resource | The same numbers as an event response and reports |

OpenADR 3 organises everything as Program, Event, Report, Subscription, VEN and Resource objects. The utility runs the
server (VTN). The flexible party runs a client (VEN). In our case **GridSetu is the VEN and the DISCOM's
ADMS/DERMS is the VTN.**

## Message mapping

| GridSetu message (today) | OpenADR 3.0 object | Notes |
|---|---|---|
| Day-ahead Reliability Reserve: window, `reserve_kw`, `energy_kwh`, `confidence_pct`, `cost_inr_kwh` | **Report** from VEN to VTN: capacity the feeder can offer before the event window | OpenADR programs can require a report of predicted shed capacity before an event starts. Window maps to the interval period; `reserve_kw` is the report value; confidence and price have no standard payload and would be agreed in the program definition |
| DISCOM call (the bench's `call-1`: reduce N kW for one interval) | **Event** from VTN to VEN: program id, interval period (start, ISO 8601 duration), payload with a kW value | The payload type for a limit or setpoint must be taken from the 3.0 Definitions document. OpenADR's DER-management paper names DISPATCH_SETPOINT and powerReal as candidates; we have not checked them against the full schema |
| Our answer: accepted and declined kW (`call_capacity_kw`) | **Report** from VEN to VTN | Declined kW is reported, never hidden. The bench logs both numbers |
| Delivered kW after the event (`delivered_kw`) | **Report**, telemetry type | Feeds the post-event settlement view |
| The feeder as a participant | **Resource** (one per feeder) under one **VEN** | Households are never objects. This keeps the aggregate-only rule in `docs/PRIVACY.md`: the message carries no household field |

## What differs from what we run today

- **Security.** OpenADR 3 uses OAuth 2.0 bearer tokens and its own security model. The bench signs every command
  with HMAC, the same format as `security.py`. An adapter would keep our signing on the inside and use tokens on
  the OpenADR side.
- **Transport.** OpenADR 3 is a REST API with optional MQTT notifications. The bench already speaks MQTT, so
  subscriptions would map onto topics we already understand.
- **Timing.** The bench's 150 ms relief figure is a local actuation time. An OpenADR round trip adds network and polling
  or notification delay, so it must not be quoted as the end-to-end response time.

## If a DISCOM asked for it

A thin adapter: poll or subscribe for events, translate the event into the existing `adms` call, and publish the
reserve and the answer as reports. Open-source OpenADR 3 clients exist, for example OpenLEADR, which implements both
2.0b and 3.0. **Estimate, not measured: 3 to 5 working days for an adapter against a test VTN, before any
certification work.**

## What to say, and what not to say

- Say: "The reserve maps onto a CIM forecast for planning and onto OpenADR 3 reports and events for operations.
  GridSetu would be the VEN, the feeder one Resource, and no household appears in any message."
- Do not say: "OpenADR compliant", "certified", "integrated", or "works with" any named DISCOM system. None of that
  has been done.

## Sources

- OpenADR Alliance, OpenADR 3 introduction and certification program: https://www.openadr.org/openadr-3-0
- OpenADR Alliance, Deep dive on OpenADR 3.0 (objects, reporting before an event): https://www.openadr.org/assets/1_2_1_Deep%20Dive%20in%20OpenADR%203.0.pdf
- OpenADR Alliance, OpenADR 3 and DER management (event and report structure, candidate payload names): https://www.openadr.org/assets/OpenADR%203%20and%20DER%20Management_v1.0.pdf
- OpenLEADR project (2.0b and 3.0 implementations): https://live-lfprojects3.linuxfoundation.org/?p=6886
