# Household data: what GridSetu collects, where it goes, and why

Smart-meter readings show when a family wakes, cooks, sleeps or is away. Under India's Digital
Personal Data Protection Act, 2023, and the DPDP Rules, 2025 (notified November 2025, phased in
over 18 months), that is personal data. GridSetu is designed to use as little of it as the job
needs, keep it on the feeder, and send onward only what others need.

All household data in this repository is **synthetic** (homes fitted to the public, anonymised
Prayas eMARC dataset). No real person's data is used.

## What flows where

| Data | Where it is used | Who sees it | Leaves the feeder? |
|---|---|---|---|
| 15-minute meter reading per home | Edge controller: forecast, curtailment, lifeline, fairness ledger | The edge controller only | **No** |
| Smart-plug state (Tier-3 appliance paused or not) | Edge controller | The home (app or SMS); the local operator for faults | No |
| Feeder totals: forecast, Reliability Reserve, delivered kW | DISCOM ADMS (IEC 61968-5 message) | DISCOM control room | **Yes, aggregate only** (the `/adms/ingest` message carries no household field) |
| Fairness ledger: pauses and overrides per home | Monthly report | Residents' committee, with **pseudonymous home numbers**; each home sees its own entry | No |
| Sharing ledger (peer-to-peer) | Monthly credit per solar home | The DISCOM's billing system, as a credit line on the bill | Only the credit, not the readings |
| Fault location from meter voltages | During a fault | DISCOM outage management: the faulted bus, not the readings | Bus number only |

## Rules the design follows

- **Purpose limitation.** Readings are used only to run the feeder (forecast, protection of the
  transformer, fairness, sharing credits, fault location). Not for marketing, profiling or credit
  scoring, and not sold.
- **Data minimisation.** Only feeder totals leave the edge. The operator dashboard's per-home view is
  for the local operator role, for faults and complaints.
- **Notice and consent.** Each home gets a plain-language notice (Tamil and English) of what is
  collected and why before its smart plug is fitted, and can withdraw consent for the Tier-3 plug.
  Withdrawing does not cut supply; the home stays on the lifeline rules like any other.
- **Retention.** Raw 15-minute readings at the edge are kept 90 days (enough for a monthly
  fairness review and complaints) and then reduced to daily totals (ASSUMPTION for the period).
- **Security.** Readings are encrypted in transit and at rest; control commands are signed (see
  the README's signed-commands section); access to the per-home view is logged.
- **Rights.** A home can see its own data and ledger entries, ask for corrections, and complain to
  the residents' committee or the operator's grievance officer.

## Open questions

- Whether the DISCOM or the local operator is the data fiduciary for the edge controller's data
  (likely the DISCOM, with the operator as its processor); needs legal review.
- How the DPDP Rules' phased timelines apply to a pilot started in 2027.

Sources: Ministry of Electronics and IT, DPDP Rules 2025 (PIB, November 2025); EY alert on the
notified rules (November 2025).
