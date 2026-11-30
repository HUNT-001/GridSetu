# Service blueprint: one stress evening on feeder F07

How GridSetu works for each person involved on a day when the city is short of power: what the
resident sees, what the local operator and the DISCOM do, and what runs behind the scenes. Times
follow the simulated stress week (Thursday). Figures are from the README and `outputs/`.

## The day, actor by actor

| Time | Resident (one of 1,090 homes) | Local operator (trained SHG member) | DISCOM control room (ADMS) | GridSetu platform (behind the scenes) |
|---|---|---|---|---|
| **Day before, 10:00** | – | Checks the daily battery and alarm report on a phone | Receives tomorrow's **Reliability Reserve**: how many kW the feeder can give at 17:30–19:30, and with what confidence | Forecasts the feeder's net load (calibrated range), plans the battery, publishes the reserve (IEC 61968-5) |
| **Day, 12:00–16:00** | Rooftop owners' surplus goes to neighbours; the sharing credit builds up | – | – | Battery charges from midday solar and cheap power; sharing ledger records who supplied whom |
| **17:00** | SMS / app: "Short supply this evening: your AC or water heater may be paused for a short time. Reply STOP to override." | Sees which homes are next in the fairness rotation | Shortage confirmed by the market; prepares to call the reserve | Ranks homes by fairness ledger (fewest pauses so far go first) |
| **17:30** | The water heater pauses; lights, fans, fridge and TV stay on | – | **Calls the reserve** (signed command) | Verifies the command's signature; battery discharges; Tier-3 appliances in rotation pause |
| **18:15** | Overrides once to finish cooking; the override is recorded, not refused | Answers one call: explains the pause and the lifeline | Sees the feeder holding its offered kW, live | Replaces the overriding home with the next in the rotation |
| **18:40, if the DISCOM needs more than the feeder offered** | Home drops to the **200 W lifeline** (lights, fan, phone) instead of going dark | Watches for homes whose meter trips; resets remotely | Gets the extra kW; no feeder is switched off | Smart meters cap each home at 200 W; workshops reduced first |
| **If the 11 kV line trips** | Home goes dark like everyone else (the street circuits are not islanded) | Phone alarm; confirms the clinic, school and pump are on the battery | Sees the static switch open and the island state with the reserve | Static switch opens in 4 ms; clinic, school, pump and street lights run from the battery; never backfeeds the dead line |
| **Grid returns** | Power is back | – | Restores the feeder | Island resynchronises; tie closes in phase (within 10°); battery returns to grid mode |
| **19:30** | Paused appliances resume; rebound spread over the next hour | Logs the evening in the help-desk book | Sees delivered vs offered kW for settlement | Releases curtailment in a staggered way; records delivery |
| **Monthly** | Sees own pauses, overrides and sharing credit on the bill or app | Presents the **fairness ledger** to the residents' committee | Pays the availability fee; checks delivered vs offered | Builds the fairness and sharing ledgers (pseudonymous home numbers) |

## Touchpoints and what can go wrong

| Touchpoint | Failure | What the design does |
|---|---|---|
| Pause SMS | Not read, or a family needs the appliance | One-reply override; recorded, never refused; others in the rotation cover it |
| Lifeline cap | Meter trips because the home exceeds 200 W | Operator resets remotely; home stays on the rotation |
| Reserve call | Command forged or replayed | Rejected: signed commands only (README, study 14) |
| Communication loss | 60% of control messages lost | Fail-safe at the edge; critical loads still never dark (README, study 10) |
| Complaint | A home feels paused too often | Residents' committee reviews the fairness ledger monthly; rules can change |

## Service flow

```mermaid
sequenceDiagram
    participant H as Resident
    participant O as Local operator
    participant G as GridSetu edge
    participant D as DISCOM ADMS
    G->>D: Day ahead: Reliability Reserve (kW, window, confidence)
    D->>G: 17:30 signed call: deliver the reserve
    G->>G: verify signature; dispatch battery
    G->>H: SMS: appliance paused (reply STOP to override)
    H-->>G: override (optional)
    G->>G: next home in the fairness rotation
    D->>G: request above the offer
    G->>H: 200 W lifeline instead of a blackout
    G->>O: alarm: meter trip / grid loss
    O-->>H: help desk call
    G->>D: delivered kW, island state (aggregate only)
```
