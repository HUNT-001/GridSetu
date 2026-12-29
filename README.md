<div align="center">

# GridSetu

**A neighbourhood reliability reserve for India's low-income feeders, built to plug into Schneider Electric's grid, not replace it.**

| Clinic, school and pump without power | Hours without supply per home (SAIDI) | Cost per home |
|:-:|:-:|:-:|
| **16.7 h → 0.0 h** a month | **16.7 h → 2.3 h** a month | **₹52.5 per home per month** |

<sub>Simulation of one 1,090-home feeder on synthetic data, baseline → GridSetu. Every figure in this README comes from <a href="outputs/numbers.json"><code>outputs/numbers.json</code></a>; the ones for the deck and form are in <a href="docs/FIGURES_FOR_DECK.md"><code>docs/FIGURES_FOR_DECK.md</code></a>.</sub>

Schneider Electric Yuva Yodha Energy Tech Hackathon · Challenge 03: Grid reliability and renewable intermittency

[Live demo](https://gridsetu-live.netlify.app/) · [Run it locally](#run-it-locally) · [How it works](#how-it-works) · [Results](#results) · [City-wide fleet](#city-map-and-fleet)

![Python](https://img.shields.io/badge/python-3.13-3776AB)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![React](https://img.shields.io/badge/UI-React%2019-61DAFB)
![Tests](https://img.shields.io/badge/tests-116%20passing-2DD4BF)
![Data](https://img.shields.io/badge/data-synthetic%20simulation-F5A623)

![Power flowing through the simulated city from 13:00 to midnight on the stress day](docs/images/power-flow.gif)

<sub>Thursday of the stress week, 13:00 to midnight. Power flows from the plants along the 220 kV ring into three districts. At 18:00 coal unit G1B trips, prices hit the ₹10 ceiling, and the DISCOM starts shedding load (amber wash, dark windows). Railways and municipal water stay on.</sub>

</div>

> **Everything here is simulation on synthetic data, not field measurement.** Every input is an engineering assumption in [`config/city.yaml`](config/city.yaml) and can be changed there.

---

## Contents

- [The problem](#the-problem)
- [What GridSetu does](#what-gridsetu-does)
- [The dashboard](#the-dashboard)
- [How it works](#how-it-works)
- [Power-system studies](#power-system-studies)
- [Results](#results)
  - [Who owns it, who runs it, who pays](#who-owns-it-who-runs-it-who-pays)
- [Run it locally](#run-it-locally)
- [Project structure](#project-structure)
- [Modelling assumptions](#modelling-assumptions)
- [Limitations](#limitations)
- [Roadmap](#roadmap)

---

## The problem

On a peri-urban feeder, rooftop solar fades just as the evening demand peak arrives (17:30 to 19:30). The distribution transformer overloads and trips. On a stressed grid day the DISCOM also sheds whole feeders in rotation. When that happens every home goes dark, including the health sub-centre, the school and the water pump.

![Pilot feeder over one day: demand, solar and what the feeder draws from the grid, which peaks in the evening reliability gap](docs/images/evening-ramp-gap.png)

Schneider's EcoStruxure ADMS/DERMS already dispatches DERs it has a metered, contracted relationship with. A cooperatively shared community battery serving 1,090 unrelated low-income households has no single customer of record, so it never becomes dispatchable. GridSetu is the missing origination layer: it turns that feeder's shared assets into one forecasted, confidence-scored **Reliability Reserve** and publishes it to the ADMS through its own interfaces.

## What GridSetu does

| | Baseline feeder | Feeder with GridSetu |
|---|---|---|
| Evening peak | Transformer overloads and trips | Battery shaves the peak under the rating |
| DISCOM asks for relief | Whole feeder tripped in rotation | Relief delivered from battery, then Tier-3, then consented Tier-2 loads |
| Request larger than that | Feeder dark | **Lifeline:** every home's smart meter is capped at 200 W (lights, a fan, phone charging) so the request is met and nobody goes dark |
| Relief still not possible | Feeder dark | Feeder tripped, **critical loads islanded on the battery** |
| Who carries curtailment | Everyone, all at once | Rotated by a fairness ledger; no home twice in a row unless relief would otherwise fall short (10 logged intervals in the stress week) |
| What the control room sees | Nothing until it fails | A reserve with kW, duration, confidence and cost, plus a firm **call capacity** with its own confidence, updated at T−24h, T−1h, T−15min, real time and post-event |

**Load tiers on the pilot feeder**
- **Tier 1, critical:** health sub-centre, school, water pumping, street lighting. Never curtailed; islanded on the battery if the feeder trips.
- **Tier 2, important:** micro-enterprise motors. Shifted only with prior opt-in (26 of 35 workshops).
- **Tier 3, flexible:** AC boost, water heating, two-wheeler charging. Paused in 15-minute slots by the fairness ledger, and any household can override.

**Lifeline mode.** When the DISCOM's request is larger than the battery and flexible loads can give, a normal feeder is switched off and every home goes dark. GridSetu instead sets a common load limit on every home's smart meter, as low as 200 W, just low enough to meet the request. Indian prepaid smart-meter specifications already include a utility-programmable load limit with automatic disconnect and reconnect ([MSEDCL specification, following IS 16444](https://www.mahadiscom.in/supplier/wp-content/uploads/2020/05/Approved-10-60-Amp_1Ph_Prepaid_Meter_13.05.2020.pdf)). We assume 5% of limited homes exceed it and are disconnected by their meter.

![Baseline and GridSetu feeders side by side through the Thursday evening](docs/images/feeder-rotation.gif)

<sub>All 1,090 homes on the pilot feeder, Thursday 16:00 to midnight. Left: the baseline feeder is tripped in rotation and every home goes dark. Right: GridSetu pauses Tier-3 appliances (teal), rotating which homes carry it. When the DISCOM's request exceeds what the feeder can give, homes drop to a dim 200 W lifeline (lights and fans) instead of a blackout, and the clinic, school, pump and street lights stay on the battery.</sub>

---

## The dashboard

A React control room over a FastAPI service. Every page is driven by one shared playhead, so scrubbing the week moves the city animation, the feeder, every chart cursor and the live readouts together.

### Control room

![Control room at 18:00 on the stress day](docs/images/control-room.png)

- **City scene (canvas):** plants, the 220 kV ring with moving dots whose speed and direction follow the MW, and districts whose windows go dark in proportion to the load shed in that class. The sky follows the simulated hour and cloud cover.
- **Pilot feeder inset:** all 1,090 homes side by side, baseline against GridSetu.
- **Month KPIs:** tween to their new values when a different run is selected.
- **Playback:** Space plays or pauses. Arrow keys step 15 minutes, and Shift+arrow steps an hour. Clicking any chart seeks there.

<details>
<summary><b>Light theme and phone layout</b></summary>

<br>

<img src="docs/images/control-room-light.png" alt="Control room in light theme" width="72%"> <img src="docs/images/mobile.png" alt="Control room at phone width" width="22%">

</details>

### City and market

![City dispatch, market prices, intertie loading, shedding by class and planning factors](docs/images/city-market.png)

Dispatch by source against net demand, day-ahead market clearing price per bid area, intertie loading, energy not served by consumer class, and the planning tables:
- **Load classes:** load, demand and diversity factors.
- **Plants:** capacity and plant use factors.
- **Isolated microgrid:** legacy against GridSetu dispatch for the off-grid hamlet.
- **Unit commitment:** which plants run, not just how hard (below).

![Unit commitment: on/off schedule per plant, week cost and R3 price against the linear market](docs/images/unit-commitment.png)

The unit-commitment card solves the day-ahead schedule as a mixed-integer problem with PyPSA and HiGHS. Plants can be switched off, but a start costs money and a started plant must stay on for its minimum time. The card compares that schedule with the linear market used everywhere else.

### City map and fleet

![Thursday evening on the city map with GridSetu on half of the R3 feeders](docs/images/fleet-map.gif)

<sub>Thursday of the stress week from 16:00, with GridSetu on 10 of the 20 R3 feeders (teal rings). When coal unit G1B trips at 18:00 the DISCOM starts rotating feeders off. Feeders without GridSetu go dark with their clinic or school (red cross); GridSetu feeders either meet the request or island their critical loads (teal cross).</sub>

The pilot is one of 20 domestic feeders in R3. This page runs GridSetu on none of them, some, or all:
- **Adoption level:** 0, 25, 50, 75 or 100%. The rollout starts with overloaded transformers, then feeders with a clinic or school.
- **Map:** plants, the 220 kV lines with power flowing, R1 and R2 load zones that dim with shedding, and each R3 feeder's village. Every village shows its state at the playhead. Hover for details; click to open the feeder's week.
- **Day-ahead advice:** which feeders to act on each day, why, and what to do, written from the forecast alone. On six unseen simulated weeks it warned about 91% of the days with a transformer trip ([how it is scored](docs/ADVICE.md)).
- **What each step buys:** critical-site hours, dark home-hours, unserved energy and overload trips at every adoption level.
- **All 20 feeders:** homes, transformer loading, critical sites, and outcomes under both controllers.

<img src="docs/images/fleet-map.png" alt="City map page with KPIs, map and feeder detail" width="62%"> <img src="docs/images/fleet-curves.png" alt="Adoption curves" width="36%">

Streets are generated by default. `python -m gridsetu fetch-osm` downloads the real streets of Coimbatore's south-eastern periphery from OpenStreetMap on a machine with internet access, and the next server start draws them instead.

### Pilot feeder and the Reliability Reserve

![Feeder import, unserved load, battery, forecast bands and the five-stage Reliability Reserve](docs/images/pilot-feeder.png)

The Reliability Reserve card shows what GridSetu tells the control room about each evening window at five stages. **Publish to ADMS** posts it to a mock EcoStruxure ADMS/DERMS ingest endpoint, shaped as an IEC 61968-5 DER group forecast, and shows the acknowledgement.

### Households and fairness

![Virtualised household table with per-home curtailment hours](docs/images/households.png)

All 1,090 homes and the complete curtailment log in virtualised, sortable, searchable tables. Clicking a home opens its week as a strip: supplied, Tier-3 paused, or dark, under both scenarios.

### Protection (WAMS)

![Frequency after the generator trip at PMU resolution](docs/images/protection-wams.png)

The first minute after the forced outage at 50 frames per second:
- **Case A, generator trip:** the national tie picks up the loss and the special protection scheme sheds load.
- **Case B, islanding:** the city is cut off from the national grid and under-frequency relays shed load in stages.

### Architecture and scenario lab

<img src="docs/images/architecture.png" alt="Five grid layers with live values at the playhead" width="49%"> <img src="docs/images/scenario-lab.png" alt="Scenario lab sliders and comparison table" width="49%">

- **Architecture:** the five grid layers, each showing what it is doing at the playhead.
- **Scenario lab:** change the battery, transformer rating, critical-load reserve, control-message loss, industrial DR, the forced outage or solar-hour irrigation. The simulator reruns in about 30 seconds with live progress, and the result can be opened on every page. Lab runs use one seed, so they are compared against a one-seed reference with the same weather and loads.

### Operator copilot

![Copilot answering a what-if about a larger battery](docs/images/copilot.png)

Press **Ctrl K** (or **/**) to open a chat panel docked beside the dashboard. It answers from the simulation through tools and moves the dashboard to what it is describing. Ask it:
- **What happened at a time:** "What happened at Fri 18:30?"
- **Why a price moved:** marginal unit, scarcity at the ceiling, or congestion between regions.
- **About one household:** "How was HH-042 treated?"
- **To test a change:** "What if the battery were 400 kWh?" runs the simulator and compares the result against the reference.
- **For a written note:** "Draft a note for the DISCOM about Thursday evening."

It works with three interchangeable backends, tried in this order:

| Backend | When it is used | What you need |
|---|---|---|
| **OpenAI-compatible** (any chat API with tool calling) | `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` or `OPENAI_API_KEY` is set, or `GRIDSETU_LLM_BASE_URL` points at a server such as vLLM or LM Studio | A key; Groq, Gemini and OpenRouter have free tiers. Model via `GRIDSETU_LLM_MODEL` |
| **Ollama** (local model with tool calling) | No key, and Ollama is running | `ollama pull qwen2.5:7b-instruct`. Model via `GRIDSETU_OLLAMA_MODEL` |
| **Offline** (rule-based, no model) | None of the above | Nothing. It understands a fixed set of questions |

Put keys in a `.env` file in the project folder; [`.env.example`](.env.example) lists every setting. Force a backend with `GRIDSETU_COPILOT=openai|ollama|offline`. Whichever backend runs, every figure in an answer comes from a tool call. The model never computes or estimates numbers itself.

### Live telemetry replay

![Live replay ticker](docs/images/live-ticker.png)

**Live** in the playback bar makes the server replay the run as the messages a control room would receive, and the server drives the playhead. Each 15-minute interval carries:
- F07 SCADA: state, import, battery power and state of charge.
- Smart-meter reads, after mMTC packet loss.
- City state: demand, shedding, prices.
- Reliability Reserve publications.

Set `GRIDSETU_MQTT=host:1883` and the same messages are also published to an MQTT broker. Or publish without the dashboard:

```bash
python -m gridsetu replay --broker 127.0.0.1:1883 --start "Thu 17:00" --speed 4
# topics: gridsetu/<run>/city/state, gridsetu/<run>/feeder/F07/{scada,ami,reserve}
```

---

## How it works

### Grid architecture

```mermaid
flowchart TB
    ADMS["Schneider EcoStruxure ADMS / DERMS"]

    subgraph SLICE["Slice layer: communication slices"]
        direction LR
        U["URLLC<br/>protection, PMUs"] ~~~ M["mMTC<br/>1,090 smart meters"] ~~~ C2["2G/4G<br/>control, 3 retries"] ~~~ E["eMBB<br/>dashboards"]
    end

    subgraph MGMT["Management and monitoring layer"]
        direction LR
        FC["Quantile forecasts<br/>q10 · q50 · q90"] --> RES["Uncertainty engine<br/>+ Reliability Reserve"] ~~~ KPI["Planning factors<br/>and KPIs"]
    end

    subgraph CTRL["Control layer"]
        direction LR
        MKT["Day-ahead market<br/>+ real-time redispatch"] --> SHED["Priority load<br/>shedding"] --> EDGE["Feeder edge controller<br/>Tier 1 / 2 / 3"] ~~~ PROT["SPS · UFLS"]
    end

    subgraph INFRA["Infrastructure layer"]
        direction LR
        AMI["AMI meters"] ~~~ BAT["200 kWh / 100 kW<br/>battery"] ~~~ PV["Rooftop +<br/>community PV"] ~~~ PMU["PMUs, 50 fps"]
    end

    subgraph POWER["Power layer"]
        direction LR
        GEN["Plants +<br/>national import"] --> TX["220 kV ring"] --> DIST["33 / 11 kV<br/>substations"] --> LOAD["6 consumer<br/>classes"]
    end

    ADMS <-- "Reliability Reserve up · requests and prices down" --> SLICE
    SLICE <--> MGMT
    MGMT <--> CTRL
    CTRL <--> INFRA
    INFRA <--> POWER
```

### How power reaches a home

```mermaid
flowchart LR
    subgraph Generation
        G1["Coal G1A + G1B<br/>250 MW"]
        G2["Gas G2<br/>80 MW"]
        H1["Hydro H1<br/>30 MW"]
        S1["Solar park S1<br/>100 MW"]
        W1["Wind W1<br/>60 MW"]
        NAT["National grid tie<br/>≤ 90 MW"]
    end

    subgraph Transmission["220 kV ring"]
        R1(("R1<br/>North Industrial"))
        R2(("R2<br/>Central Urban"))
        R3(("R3<br/>South Peri-urban & Agri"))
    end

    G1 --> R1
    NAT --> R1
    G2 --> R2
    H1 --> R3
    S1 --> R3
    W1 --> R3
    R1 <-- "120 MW ATC" --> R2
    R2 <-- "50 MW ATC" --> R3
    R1 <-- "30 MW ATC" --> R3

    R1 --> C1["Industrial · traction · worker housing"]
    R2 --> C2["Commercial · domestic · traction · municipal"]
    R3 --> SUB["33/11 kV substation"]
    R3 --> C3["Irrigation · domestic · municipal"]
    SUB --> F07["Pilot feeder F07<br/>300 kW transformer"]
    F07 --> HH["1,090 households<br/>35 micro-enterprises"]
    F07 --> T1["Clinic · school · pump · street lights"]
    BAT["Community battery<br/>+ 60 kWp PV"] --> F07

    ISL["Kallar hamlet<br/>isolated: PV + battery + diesel"]
```

### One simulated week

```mermaid
flowchart TD
    CFG["config/city.yaml"] --> WX["Weather<br/>solar geometry · monsoon clouds · wind"]
    WX --> LD["Loads<br/>6 classes × 3 regions · 1,090 households"]
    LD --> HIST["8 synthetic history weeks"]
    HIST --> QR["LightGBM quantile regression<br/>+ conformal calibration"]

    LD --> DA["Day-ahead market<br/>96 blocks/day · Pyomo + HiGHS<br/>regional price = dual of power balance"]
    DA --> RT["Real-time redispatch<br/>forced outage the DA market did not see"]
    RT --> SHED["Priority load shedding<br/>irrigation → domestic → commercial → industrial<br/>traction and municipal never"]

    SHED --> SIG["Feeder signals<br/>price · curtailment request · rotation trip · SPS"]
    QR --> PLAN["Feeder day-ahead LP<br/>battery schedule on q50"]
    QR --> UNC["Uncertainty engine<br/>Monte Carlo shortfall risk → reserve buffer"]
    UNC --> PLAN

    SIG --> BASE["Baseline feeder<br/>no battery, tripped on request"]
    SIG --> EDGE["GridSetu edge controller<br/>every 15 minutes"]
    PLAN --> EDGE

    RT --> PF["AC power flow<br/>pandapower"]
    RT --> WAMS["Frequency event<br/>two-area model at PMU rate"]
    WX --> ISL["Isolated microgrid"]

    BASE --> OUT["Metrics · charts · API payloads"]
    EDGE --> OUT
    PF --> OUT
    WAMS --> OUT
    ISL --> OUT
```

### The edge controller, every 15 minutes

```mermaid
flowchart TD
    START(["New 15-minute interval"]) --> SPS{"SPS signal?"}
    SPS -- "yes, delivered on URLLC" --> RELIEF["Give fast relief:<br/>import cap = 0"]
    SPS -- "yes, message lost" --> TRIP
    SPS -- "no" --> REQ{"DISCOM curtailment<br/>request?"}

    REQ -- "no" --> PEAK["Follow day-ahead battery plan<br/>keep import under 97% of rating"]
    REQ -- "yes, lost after 3 retries" --> ROT{"Feeder in this<br/>rotation group?"}
    ROT -- "yes" --> TRIP
    ROT -- "no" --> PEAK
    REQ -- "yes, delivered" --> CAN{"Battery + Tier 3 + Tier 2<br/>≥ 95% of request?"}
    CAN -- "yes" --> CAP["Meet the cap"]
    CAN -- "no" --> ROT2{"Feeder in this<br/>rotation group?"}
    ROT2 -- "yes" --> TRIP["Feeder tripped"]
    ROT2 -- "no" --> CAP

    RELIEF --> ORDER
    CAP --> ORDER
    PEAK --> ORDER["Dispatch in order:<br/>1. battery above the Tier-1 island reserve<br/>2. Tier 3 via fairness ledger<br/>3. consented Tier 2"]
    ORDER --> LEDGER["Fairness ledger:<br/>least-curtailed homes first,<br/>never two intervals running,<br/>overrides honoured"]

    TRIP --> ISLAND["Island Tier 1 on the battery<br/>clinic · school · pump · lights"]
    LEDGER --> LOG(["Log state, update reserve, next interval"])
    ISLAND --> LOG
```

### Reliability Reserve lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant F as Forecast engine
    participant U as Uncertainty engine
    participant O as Feeder planner
    participant C as Edge controller
    participant A as ADMS / DERMS

    F->>U: q10 / q50 / q90 of net load and PV
    U->>O: reserve buffer + shortfall risk
    O->>A: T−24h reserve (kW, duration, confidence, cost)
    C->>A: T−1h update from a persistence nowcast
    C->>A: T−15min dispatch-ready reserve
    A->>C: curtailment request during 17:30 to 19:30
    C->>C: battery → Tier 3 (ledger) → Tier 2
    C->>A: real-time delivered kW
    C->>A: post-event verified outcome + ledger update
```

### A copilot turn

```mermaid
sequenceDiagram
    autonumber
    participant O as Operator
    participant P as Copilot panel
    participant A as FastAPI /copilot/chat
    participant M as LLM / Ollama / offline
    participant T as Tools
    participant S as Run cache + simulator

    O->>P: "Why is the price so high at Thu 19:00?"
    P->>A: question + context (run, week, playhead, page)
    A->>M: system prompt, context, tool schemas
    M->>A: tool call explain_price(time="Thu 19:00")
    A->>T: run tool
    T->>S: read city payload at step 364
    S-->>T: prices, units, interties, shedding
    T-->>A: result + dashboard action (seek to Thu 19:00)
    A-->>P: tool_start, ui:seek, tool_end (SSE)
    P->>P: store action moves the playhead
    A->>M: tool result
    M-->>A: answer text, streamed
    A-->>P: text deltas (SSE), then done
```

### The fleet study

```mermaid
flowchart LR
    CITY["City week<br/>market, shedding, SPS"] --> SIG["Per-feeder signals<br/>curtailment share · rotation group · SPS block"]
    CFG["20 R3 feeders<br/>homes · transformer · solar<br/>clinic / school / pump"] --> SIM
    SIG --> SIM["Each feeder simulated twice<br/>baseline and GridSetu"]
    SIM --> RANK["Rollout order<br/>overloaded transformers first,<br/>then clinics and schools"]
    RANK --> CURVE["Adoption 0 / 25 / 50 / 75 / 100 %<br/>top-k feeders use their GridSetu run"]
    CURVE --> OUT["Critical-site hours · dark home-hours<br/>unserved energy · overload trips · battery kWh"]
    SIM --> MAP["City map<br/>state of every feeder at every step"]
```

A DISCOM request is always a share of a feeder's own load, and a GridSetu feeder that cannot meet it is tripped like any other. No feeder can push its burden onto a neighbour, so each feeder's two runs can be combined freely into any adoption level.

### Front-end data flow

```mermaid
flowchart LR
    SIM["Simulator run"] --> PACK["Columnar payloads<br/>orjson + gzip, once"]
    PACK --> API["FastAPI<br/>immutable URLs · ETag · SSE progress"]
    API --> RQ["TanStack Query cache<br/>idle prefetch of every payload"]
    RQ --> SEL["Selectors"]
    ZS["Zustand UI store<br/>week · run · variant · playhead"] --> SEL
    SEL --> VIEW["Pages · charts · tables"]
    CLOCK["Single rAF clock"] --> ZS
    CLOCK -. "reads playhead, no re-render" .-> CANVAS["City + feeder canvases<br/>chart playheads"]
    VIEW -- "actions" --> ZS
```

Data flows one way. The server payloads are immutable, so each is fetched once and every week or page switch after that is served from the cache. The canvases and chart playheads read the clock outside React; React re-renders only when the playhead crosses a 15-minute step. Measured playback in headless Chromium held a steady 16.7 ms per frame.

---

## Power-system studies

Every study behind the results, with its method, tool and standard. Each row links to its detailed section; every figure is in `outputs/numbers.json` or in the output file named. Settings we chose ourselves are marked ASSUMPTION in the parameter files.

| # | Study | Question | Method | Tool | Standard or reference | Key result |
|---|---|---|---|---|---|---|
| 1 | [City AC power flow](#results) | Does the 220 kV ring stay within limits through the coal outage? | Newton–Raphson AC load flow at every dispatch step | pandapower | Thermal ratings of the 220 kV lines | Most-loaded line peaked at 110% of rating in 8 samples; 33 kV substation buses 0.99 to 1.03 pu |
| 2 | [Market and unit commitment](#unit-commitment-study) | Which plants run, and what does the shortage cost? | Linear economic dispatch; day-ahead mixed-integer unit commitment with start costs and minimum loads | Pyomo + HiGHS; PyPSA + HiGHS | Regional prices capped at the IEX ₹10/kWh ceiling | Gas started 7 times; the mixed-integer schedule (0.01% optimality gap) sheds 356 MWh against 337 MWh in the linear market |
| 3 | [LV feeder load flow, voltage and losses](#losses-voltage-and-transformer-ageing-matlab-low-voltage-model) | Where on the 415 V feeder is voltage lost, and what are the technical losses? | Backward/forward sweep load flow, 21 buses, every 15 minutes; Python twin as a cross-check; bare-conductor layout as a sensitivity | MATLAB (Octave-compatible); Python | ±6% LT voltage limit (ASSUMPTION pending the TN supply code); IS 1180 Level-2 transformer; LT aerial bunched cable to IS 14255 (MSEDCL specification), as the CEA guidelines recommend for congested lanes | MATLAB and Python agree to 5 parts in a billion. Losses about 6% of energy. Storage split across the circuits cuts losses about 4% and voltage violations 42%; worst voltage 0.906 → 0.914 pu |
| 4 | [Line model](#line-model-short-line) | Is a series R + jX (short-line) model enough? | Upper bound on shunt capacitance from cable geometry; charging current and Ferranti rise | Hand calculation | Short-line criterion (lines well under 80 km) | Charging current at most 24 mA per phase against about 160 A of load; Ferranti rise about 2.5 × 10⁻⁶ pu. Shunt capacitance is negligible, so π and T models give the same answer |
| 5 | [Transformer heating and ageing](#losses-voltage-and-transformer-ageing-matlab-low-voltage-model) | Does GridSetu keep the transformer cool? | Top-oil and hot-spot difference equations, 1-minute sub-steps; relative ageing rate | MATLAB; Python | IEC 60076-7 (loading guide for oil-immersed transformers) | Stress-week peak loading 1.26 → 1.10 pu; hot-spot peak 82.7 → 78.0 °C; ageing 4.2 → 4.1 equivalent hours over the 168-hour week |
| 6 | [Frequency dynamics (WAMS)](#protection-wams) | How deep does frequency fall after a generator trip or islanding? | Two-area swing equation (city and national grid) with inertia, governor and load damping; special protection scheme and under-frequency load shedding | Python | PMU reporting at 50 frames/s (IEEE C37.118) | Case A nadir 49.70 Hz, protection shedding cut from 62 to 57 MW by GridSetu's fast response; Case B (islanding) nadir 49.16 Hz with two shedding stages |
| 7 | [Islanding of the critical bus](#the-critical-bus-at-millisecond-resolution-simulink) | Does the clinic ride through a feeder trip, and does the island reconnect safely? | Average-value inverter, switch and load model at 0.1 ms; droop and secondary control; synchronism check | Simulink (MATLAB R2025a), verified against a plain-MATLAB loop | IEEE 1547-2018-style island detection; ITIC (CBEMA) curve; ABB static-switch data sheet | Grid-forming inverter + static switch: island in 4 ms, within ITIC. Island 49.84 to 50.30 Hz, voltage ≥ 0.965 pu; tie closed within 10° and 0.1 Hz |
| 8 | [Isolated microgrid](#results) | What does a community battery do for a hamlet with no grid tie? | Dispatch of PV, battery and diesel | Python | – | Unserved energy 613 → 114 kWh a week; diesel hours 139 → 116 |
| 9 | [Forecasting and the Reliability Reserve](#does-the-reliability-reserve-keep-its-word) | Can the feeder promise relief a day ahead and keep the promise? | Quantile gradient boosting with cross-conformal, self-adjusting bands; reserve confidence checked on 1,260 forecasts | LightGBM; Python | IEC 61968-5 (DER group forecast to ADMS/DERMS) | Band covers 78% of outcomes (target 80%); calls bounded by the offer met on 53 of 60 evenings |
| 10 | Communication loss | What if 60% of control messages are lost? | Stress week rerun with message loss on the control slice | Python | – | Critical-load outage still 0.0 h |
| 11 | [Faults: grid mode against island mode](#faults-grid-mode-against-island-mode) | Is every fault seen and cleared, with the grid and in the island? Can GridSetu say where it is? | Short-circuit calculation with an equivalent voltage source (c max, c min, hot cable); phase-to-neutral loop on the ABC messenger; breaker pickups against fault and motor-start currents; fault location from meter voltages with 1% noise | Python (`python -m gridsetu fault-study`) | IEC 60909-0; Schneider ComPacT NSX MicroLogic 2.2 setting ranges | Grid: 9.4 kA at the transformer, 365 A at the far end; a 300 A short-time pickup clears every street fault in 80 ms. Island: only 153 A from the inverter; clinic and school legs still clear, the pump leg clears only with a soft starter. Faulted bus found in 99.1% of trials |
| 12 | [Lineworker safety and reconnection](#safety-lineworkers-earthing-and-the-battery) | Can the battery ever energise a line a crew is working on? What happens when the grid returns? | Time the battery stays tied to the dead feeder; dead-line closing check; voltage step and current at the moment the tie recloses | MATLAB/Octave islanding model (`run_islanding.m`) | IEEE 1547 / 1547.1 (cease to energise an unintentional island within 2 s) | Tied to the dead feeder 4 ms (grid-forming) or 100 ms (grid-following); never closes onto a dead feeder. Reclosing at 5.4° drives up to 6.6 × inverter current (upper bound): switch surge rating, or a tighter window |
| 13 | [Earthing](#safety-lineworkers-earthing-and-the-battery) | How is the island earthed so faults are still detected? | Design review against neutral-switching guidance; fault-current result from study 11 | [`docs/SAFETY.md`](docs/SAFETY.md) | TN-C-S; Eaton 3-/4-pole switching guidance | Neutral never switched (3-pole static switch); battery-yard earth electrode; 300 mA RCDs on critical legs because the island gives only 153 A |
| 14 | [Signed control commands](#signed-control-commands) | Can a forged or replayed command move the battery or pause homes? | HMAC-SHA256 envelopes with timestamp, sequence number and nonce; 5,000 commands with 1,250 attacks mixed in | Python (`python -m gridsetu security-check`); API `POST /api/v1/edge/command` | IEC 62351-style (not certified) | 5,000 of 5,000 legitimate accepted; 0 of 1,250 attacks accepted (unsigned, altered, replayed, stale, wrong key); about 6 µs to verify |
| 15 | [Battery fire safety](#safety-lineworkers-earthing-and-the-battery) | What must the battery container meet? | Requirements checklist (not simulated) | [`docs/SAFETY.md`](docs/SAFETY.md) | CEA safety regulations, 2026 BESS amendment; IEC 62619, IEC 62933-5-2, UL 9540A, NFPA 855 | Two-fault-tolerant design, BMS shutdown, detection and suppression in the container, spacing, audit; LFP chemistry |
| 16 | [Battery ageing](#looking-ahead-2047-rooftop-solar-an-ageing-battery-second-life-batteries) | How much benefit is lost as the battery fades? | Feeder rerun at 100%, 87.5% and 75% of battery energy (years 0, 5, 10); one seed | Python (`python -m gridsetu futures`) | LFP fade 20 to 30% in the first decade (Energy-Storage.news) | Keeps 98.7% of the benefit at year 5, 96.1% at year 10, 98.4% on average; evening shortfall 651 → 735 kWh a month by year 10 |
| 17 | [Second-life batteries](#looking-ahead-2047-rooftop-solar-an-ageing-battery-second-life-batteries) | Would retired EV packs be cheaper? | Cost of 200 kWh usable from packs at 75% capacity; price and life ASSUMED | Python | WRI (retired packs keep 70 to 80%) | At half the new price and a 5-year life they cost 1.33× new; they pay off only below 37.5% of the new price, or with at least 6.7 years of life |
| 18 | [Rooftop solar 2× to 10×](#looking-ahead-2047-rooftop-solar-an-ageing-battery-second-life-batteries) | Does GridSetu absorb a midday surplus, and does the feeder stay within limits? | Feeder rerun at 90, 180, 270 and 900 kWp; LV model checks reverse flow and overvoltage | Python + LV model | ±6% voltage limit; transformer export limit | Up to 270 kWp the 1,090 homes use every unit, no reverse flow. At 900 kWp (300 homes × 3 kWp) reverse flow reaches 378 kW on a 315 kVA transformer and voltage 1.14 pu; the battery cuts overvoltage 14% and uses a little more solar. Needs volt-watt control on rooftop inverters or more storage |
| 19 | [Peer-to-peer sharing](#peer-to-peer-sharing) | Can rooftop owners be paid for what neighbours use? | Sharing ledger on 15-minute meter readings: surplus matched to neighbours, then to the battery, then exported | Python (`python -m gridsetu p2p`) | DISCOM-mediated settlement on the bill | Today (30 solar homes, 90 kWp): 22% used at home, 78% shared with neighbours, about ₹1,150 a month per solar home at ₹4/kWh (ASSUMED). At 900 kWp: 55% shared, 15% stored in the community battery for the evening, 10% beyond the export limit |
| 20 | [Phase unbalance](#losses-voltage-and-transformer-ageing-matlab-low-voltage-model) | What if one phase carries 40% of the load? | Worst-phase drop ≈ (1.2 + 0.3 R_N/R_ph) × balanced drop, applied to every step; no invented phase assignment | Python LV model | ±6% voltage limit | Worst phase down to 0.84 pu and below the limit in 73% of steps (balanced: 0.91 pu, 33%). Rebalancing homes across phases is the cheapest fix, and GridSetu's meter data shows which to move |
| 21 | [Household data privacy](#privacy-theft-and-the-service-design) | What household data leaves the feeder? | Data-flow review of the code: the ADMS message carries feeder totals only | [`docs/PRIVACY.md`](docs/PRIVACY.md) | DPDP Act 2023 and Rules 2025 | Readings stay at the edge; DISCOM gets aggregates; pseudonymous fairness ledger; 90-day raw retention (ASSUMED) |
| 22 | [Theft and tamper detection](#privacy-theft-and-the-service-design) | Can GridSetu flag theft? | Energy balance: transformer meter against the sum of home meters, less the LV model's technical loss | LV model | – | Technical loss is about 6% of energy on this feeder; a larger, persistent gap flags unmetered load to the street and the hour |

### Line model (short line)

LT lines here are 600 m long, so we model them as series R + jX. To check that, we bounded the shunt capacitance of the aerial bunched cable from its geometry, taking only one 1.5 mm layer of XLPE (relative permittivity 2.3) between conductors, which overstates it: at most 0.53 µF/km. At 240 V and 50 Hz, 600 m of cable then draws at most 24 mA of charging current against about 160 A of evening load, and the Ferranti voltage rise at the open end is about 2.5 × 10⁻⁶ pu. A nominal-π or T model would change no result, so we use the short-line model, as is standard for lines well under 80 km.

### Design artefacts

- [Service blueprint](docs/SERVICE_BLUEPRINT.md): one stress evening, hour by hour, for the resident, the local operator, the DISCOM control room and the platform, with failure points and a service-flow diagram.
- [Ownership, operations and funding](docs/OWNERSHIP.md), [safety design basis](docs/SAFETY.md), [household data](docs/PRIVACY.md).

## Results

Monthly composite of three normal weeks and one stress week (a forced 125 MW coal outage and two overcast monsoon days), averaged over three weather and load seeds.

![Baseline against GridSetu on four metrics](outputs/charts/slide8_baseline_vs_proposed.png)

| Metric, per month | Baseline | GridSetu | Change | + city DR |
|---|--:|--:|--:|--:|
| Unserved energy, 17:30 to 19:30 | 2,223 kWh | 574 kWh | −74% | 461 kWh |
| Unserved energy, all hours (net of rebound) | 4,913 kWh | 907 kWh | −82% | 599 kWh |
| Critical-load outage | 16.7 h | 0.0 h | −100% | 0.0 h |
| Whole-feeder outage | 16.7 h | 2.3 h | −87% | 1.2 h |
| Homes fully without supply | 18,167 home-hours | 2,483 home-hours | −86% | 1,298 home-hours |
| Homes on the 200 W lifeline instead | – | 1,002 home-hours | | 1,204 home-hours |
| Transformer overload trips | 13 | 0 | −100% | 0 |
| Peak drawn from the grid | 340 kW | 291 kW | −14% | 291 kW |
| Battery cycles | – | 23.0 | | 22.8 |

The feeder has 1,090 homes whose load is fitted to measured Indian smart-meter data (see "Our homes against real Indian homes"). *+ city DR* adds city-level solar-hour irrigation and 15 MW of industrial demand response. Seed ranges: baseline evening unserved energy 1,124 to 3,062 kWh; GridSetu 445 to 651 kWh.

**Reliability in the DISCOM's terms** (per household, per month). The baseline is today's rotational load-shedding by the DISCOM, with no storage and no demand response on the feeder.

| Index, per household per month | Baseline | GridSetu |
|---|--:|--:|
| SAIDI: hours without supply | 16.7 h | 2.3 h |
| SAIFI: interruptions | 23.7 | 7.6 |
| Evening supply availability, 17:00 to 23:00 | 91.1% | 98.6% |

A home counts as interrupted only when it has no supply at all; a home on the 200 W lifeline or with one appliance paused is still supplied. Every interruption lasts at least one 15-minute step, so each rotation block counts as one, which is why SAIFI is high ([`reliability.py`](src/gridsetu/reliability.py)).

**What the software adds.** The same battery on a simple local rule, with no software: it charges from surplus solar or off-peak, and discharges when the feeder draws more than the transformer target. It has no forecast, reserve, fairness ledger, lifeline or appliance control. While the feeder is off, it powers the clinic, school and pump exactly as GridSetu does.

| Per month | Baseline | Battery only | GridSetu |
|---|--:|--:|--:|
| Unserved energy, all hours (net of rebound) | 4,913 kWh | 1,032 kWh | 907 kWh |
| Critical-load outage | 16.7 h | 0.0 h | 0.0 h |
| SAIDI: hours without supply, per household | 16.7 h | 3.8 h | 2.3 h |
| SAIFI: interruptions, per household | 23.7 | 11.7 | 7.6 |
| Evening supply availability, 17:00 to 23:00 | 91.1% | 97.8% | 98.6% |
| Transformer overload trips | 13 | 0 | 0 |

The battery-only feeder has no communications, so the DISCOM's rotation switches it off like the baseline and it cannot answer the DISCOM's calls: that is the difference the software makes. Most of the gain over the baseline comes from the battery itself, which takes the evening peak off the overloaded transformer and so ends the overload trips. The software takes SAIDI from 3.8 h to 2.3 h by answering the DISCOM's calls instead of being switched off.

**Sustainability.** Raising the shared solar from 60 to about 105 kWp makes GridSetu carbon-neutral, battery manufacture included. As designed today it draws 2.8% more grid energy, because homes that were dark now have power: 0.77 kg of CO₂ per kWh of outage avoided, against 0.89 for a small diesel set. It also keeps the village pump running, about 280 m³ of water a month. Method, limits and the less flattering cases: [docs/SUSTAINABILITY.md](docs/SUSTAINABILITY.md).

**Over a full year.** The month above is September. On 52 weeks of real 2025 weather with coal units breaking down at a published rate, hours without supply per home fall by 68% (84% at a lower breakdown rate, and almost entirely when only the transformer is the problem). The clinic, school and pump are not perfectly safe over a year: they lose 32 h against 490 h today, nearly all of it in one run where both coal units were out together. The yearly baseline is a chronically overloaded transformer and sits well above measured Tamil Nadu outage hours, so it is a stress case: [docs/FULL_YEAR.md](docs/FULL_YEAR.md).

**Battery size.** The same year with 100, 150, 200 and 300 kWh: 100 kWh nearly doubles appliance pauses, 300 kWh adds little for 40% more money. 200 kWh stays the design. 150 kWh is a sound lower-cost option: 20% cheaper, with 66% fewer hours without supply instead of 68%, and 30% more appliance pauses: [docs/BATTERY_SIZE.md](docs/BATTERY_SIZE.md).

**Other studies (stress week)**
- **Fairness:** 842 of the 1,090 homes had a Tier-3 appliance running while curtailment was needed, and 830 of them shared it, at most 5.5 hours each. Gini of paused hours among those homes 0.22, with 1,486 user overrides honoured. The other homes had nothing to pause, so they were never asked.
- **Forecast:** the q10 to q90 band covered the actual net load 78% of the time (nominal 80%), with a median error of 4.4%. The band is calibrated on all eight history weeks (cross-conformal) and then adjusts itself each day to the misses of the day before (adaptive conformal inference); before this change it covered 72%. The published reserve still uses its own, more cautious bound and held every evening (see below).
- **City:** energy not served fell from 723 MWh to 494 MWh with solar-hour irrigation and industrial DR. Traction, municipal, commercial and industrial loads were never shed.
- **Protection:** in Case A the frequency nadir was 49.70 Hz and GridSetu's fast response cut special-protection shedding from 62 to 57 MW. In Case B (islanding) the nadir was 49.16 Hz, with two under-frequency stages operating.
- **Isolated microgrid:** unserved energy fell from 613 to 114 kWh per week, diesel run hours from 139 to 116, and wasted solar from 441 to 22 kWh.
- **AC power flow:** the most-loaded 220 kV line peaked at 110% of its thermal rating in 8 samples during the outage. Voltages at the 33 kV substation buses stayed within 0.99 to 1.03 pu (the low-voltage network is covered by the MATLAB model below).
- **Planning factors:** city peak 474 MW, load factor 0.70, reserve margin at peak 1.9%.

### City-wide fleet (Phase 2)

All 20 R3 domestic feeders (about 22,000 homes; 18 of 20 transformers overloaded at the evening peak), totals for the stress week, seed 42:

| GridSetu on | Critical-site hours dark | Home-hours dark | Unserved energy | Overload trips | Batteries |
|---|--:|--:|--:|--:|--:|
| 0 of 20 feeders | 310 h | 116,088 | 26,861 kWh | 22 | – |
| 5 (25%) | 194 h | 98,940 | 23,346 kWh | 12 | 1,040 kWh |
| 10 (50%) | 104 h | 83,976 | 20,259 kWh | 3 | 2,020 kWh |
| 15 (75%) | 46 h | 75,243 | 18,836 kWh | 1 | 3,020 kWh |
| 20 (100%) | 0 h | 65,554 | 17,170 kWh | 0 | 4,080 kWh |

- **Critical loads:** the first quarter of the rollout removes over a third of the critical-site outage hours, because it targets the most overloaded feeders with clinics first. Full adoption removes all of them.
- **Homes dark:** −44% at full adoption in the stress week. The 30-hour generation shortfall is larger than feeder batteries can cover. Lifeline caps homes at 200 W instead of rotating them off, but real homes already draw little in the evening, so capping frees less than our first, heavier homes suggested.
- **Normal week:** at 75% adoption no home is dark at all (45,424 home-hours at 0%), because transformer overload trips, the main cause of outages in a normal week, disappear.

### Faults: grid mode against island mode

When the feeder is islanded, the battery inverter is the only source, and an inverter cannot push the large current that makes fuses and breakers trip: it limits itself to just above its rating. [`src/gridsetu/faults.py`](src/gridsetu/faults.py) computes the fault current at every bus with the IEC 60909-0 method, on the same network as the low-voltage study, and checks it against the protection.

<img src="outputs/faults/fault_currents.png" alt="Fault current along a street circuit: grid mode largest and smallest, island mode inverter limit, breaker pickup" width="100%">

- **Grid mode.** Fault current falls from 9.4 kA at the transformer to 365 A for the smallest fault at the far end (phase to neutral, minimum voltage, hot cable). A breaker whose instantaneous trip is fixed at about 10 times its rating (2,000 A) would miss phase-to-neutral faults beyond the first 100 m or so and leave them to the slow thermal element. An electronic trip unit with its short-time pickup at 1.5 × 200 A clears every street fault within 80 ms, even at the +15% tolerance.
- **Island mode.** The inverter gives 153 A wherever the fault is, less than half the smallest grid-mode fault. The street breakers never see it, which is acceptable because the street circuits are disconnected in the island. The island therefore runs on a **dedicated critical-load circuit** from the battery yard, one leg per site, each with its own trip unit set at 36 A.
  - Clinic and school legs: a 54 A pickup clears a fault on the inverter's 153 A.
  - **Water pump leg:** a direct-on-line start draws 123 A, so the pickup must be set at 162 A, above what the inverter can give. A fault on the pump leg in the island would not be cleared. **With a soft starter** (start current 2.5 × full load) the pickup drops to 90 A and the fault clears. GridSetu's design therefore specifies a soft starter on the pump.
  - Backup: if the island voltage stays below 0.5 pu for 0.5 s with no breaker open, the inverter stops (ASSUMPTION for the setting), so a fault is never fed indefinitely.
- **Fault location.** During a phase-to-neutral fault the meters on the faulted circuit read lower voltage toward the fault and the same voltage beyond it. With 1% meter noise, GridSetu placed the fault on the right bus in 99.1% of 1,400 trials, which it can pass to the DISCOM's outage management. This assumes the meters capture voltage during the fault; slower meter event logs would locate the circuit, not the bus.
- **Limits.** The network, source fault level (250 MVA at 11 kV; 100 to 500 MVA changes the far-end current by under 1 A) and breaker settings are assumptions, marked in the code. This is a screening study, not a protection design; earth faults in the island are covered with the earthing study.

### Safety: lineworkers, earthing and the battery

Full design basis: [`docs/SAFETY.md`](docs/SAFETY.md). Figures from the islanding model (`outputs/islanding/islanding_summary.json`).

- **The battery never energises a dead line.** It feeds only the dedicated critical-load circuit, through a static switch that opens when the grid is lost. The battery stays tied to the dead feeder for 4 ms with the grid-forming design (100 ms with grid-following), well inside the 2 s within which an inverter must stop energising an unintentional island. The tie closes only when grid voltage is present, so it never closes onto a dead feeder; the switch state goes to the DISCOM with the reserve so a crew's permit can lock it open.
- **Reconnection.** The tie closes at 5.4° and a 0.094 pu voltage difference. Across the transformer impedance alone that drives up to 6.6 times the inverter's rated current for the first cycles (an upper bound). The static switch must be rated for it, or the closing window tightened; at 3° it would roughly halve.
- **Earthing.** The neutral is never switched: a 3-pole static switch keeps the critical circuit's neutral connected to the transformer's earthed star point, because switching it would cut the earth-fault path when an inverter, which gives only 153 A into a fault, is the source. Each critical leg has a 300 mA RCD, and the battery yard has its own earth electrode.
- **Battery fire safety.** The container is specified to the CEA's 2026 battery-storage safety amendment (two-fault-tolerant design, battery management shutdown, detection and automatic suppression, spacing, independent audit) and to IEC 62619, IEC 62933-5-2, UL 9540A and NFPA 855; the chemistry is lithium iron phosphate.

### Signed control commands

A command that moves the battery, pauses homes or closes the tie must be signed. [`src/gridsetu/security.py`](src/gridsetu/security.py) wraps every command in an envelope with an HMAC-SHA256 signature over the command, the sender's key, a timestamp, a sequence number and a random nonce. The edge controller rejects any command that is unsigned, signed with an unknown key, altered, more than 30 s old or replayed, and a rejected command changes nothing: the device keeps its last safe state, as when a command is lost. The API takes such commands at `POST /api/v1/edge/command`, and is off unless a key is configured.

`python -m gridsetu security-check` sends 5,000 legitimate commands with 1,250 attacks mixed in (250 each: unsigned, altered value, replayed, two minutes old, wrong key). All 5,000 legitimate commands were accepted and none of the 1,250 attacks; checking a signature takes about 6 µs. This follows the approach of IEC 62351 but is not a certified implementation; in the field it would run inside an encrypted, authenticated channel (TLS, IEC 62351-3) with keys in the device's secure element.

### Looking ahead: 2047 rooftop solar, an ageing battery, second-life batteries

`python -m gridsetu futures` (`outputs/futures/futures.json`; one seed, monthly composite; the LV checks cover the stress and representative weeks).

<img src="outputs/futures/rooftop_solar.png" alt="Solar energy used and highest LV voltage at 90, 180, 270 and 900 kWp of rooftop solar, with and without GridSetu" width="100%">

- **More rooftop solar.** Up to three times today's 90 kWp, this feeder's 1,090 homes and workshops use every unit the rooftops make: no reverse flow, highest voltage 1.04 pu. The evening problem is unchanged, because the sun has set by 17:30. At PM Surya Ghar scale, 900 kWp (300 homes with 3 kWp each), the midday surplus pushes up to 378 kW back through a 315 kVA transformer and lifts voltage to 1.14 pu. GridSetu's 100 kW battery soaks up part of it (overvoltage bus-hours down 14%, a little more solar used, a slightly smaller evening shortfall), but one community battery is not enough: at that scale the feeder also needs volt-watt control on the rooftop inverters, more storage, or a bigger transformer.
- **An ageing battery.** Lithium iron phosphate batteries lose 20 to 30% of capacity in their first decade. Rerunning the feeder with 25% less energy, GridSetu keeps 96.1% of its reliability benefit at year 10, 98.4% on average over ten years, because the battery's power, not its energy, is usually the limit. The money effect is in the ownership section.
- **Second-life batteries.** Retired EV packs keep 70 to 80% of their capacity, so 200 kWh usable needs about 267 kWh of packs. At half the new price but a 5-year life (both ASSUMED) they cost 1.33 times a new battery over ten years. They pay off only below 37.5% of the new price, or with at least 6.7 years of life: worth a tender option, not a default.

### Peer-to-peer sharing

The rooftops' surplus already flows to the neighbours on the same street; what is missing is a record of it. [`src/gridsetu/p2p.py`](src/gridsetu/p2p.py) keeps that record from the 15-minute meter readings: each step, a solar home's surplus is matched to its neighbours' demand, then offered to the community battery (credited to its owners and returned in the evening), and only the rest is exported. Solar homes are credited at one local price and buyers pay it instead of the DISCOM tariff; the DISCOM settles it on the bill, so no money moves between households directly (`outputs/p2p/p2p.json`; representative week, one seed).

| | Today: 30 solar homes, 90 kWp | PM Surya Ghar scale: 300 homes, 900 kWp |
|---|--:|--:|
| Used in the solar home | 21.8% | 17.2% |
| Shared with neighbours | 78.2% | 55.2% |
| Stored in the community battery for the evening | 0% | 14.9% |
| Exported within the transformer's limit | 0% | 2.6% |
| Beyond the export limit (reverse flow, overvoltage) | 0% | 10.2% |
| Credit per solar home, at ₹4/kWh (ASSUMED) | ₹1,152 a month | ₹1,032 a month |

Today, almost all rooftop surplus is used next door, so sharing is a matter of paying the owners for it. At 900 kWp the community battery starts to matter: it moves 15% of the solar to the evening peak, the hours this project is about.

### Privacy, theft and the service design

- **Household data.** A smart meter's 15-minute readings are personal data under the DPDP Act, 2023 and Rules, 2025. GridSetu keeps them on the feeder's edge controller; only feeder totals go to the DISCOM (the ADMS message has no household field), the fairness ledger uses pseudonymous home numbers, and raw readings are cut to daily totals after 90 days. Details and open questions: [`docs/PRIVACY.md`](docs/PRIVACY.md). The demo uses synthetic homes only.
- **Theft and tampering.** GridSetu reads both the transformer's meter and every home's meter, and the LV model gives the expected technical loss at each step (about 6% of energy on this feeder). A persistent gap above that, beyond meter accuracy, points to unmetered load, and the bus-level voltage map narrows down where. Aerial bunched cable, which the CEA recommends for theft-prone lanes, also makes hooking harder. We have not simulated theft; this is a detection method, not a result.
- **Phase unbalance.** A full three-phase model would need a phase for every home, which we would have to invent. Instead we bound it: if one phase carries 40% of the load, its far-end voltage falls to 0.84 pu and is below the limit in 73% of steps (0.91 pu and 33% balanced; `outputs/lv/sensitivity_unbalance.json`). Rebalancing homes across phases is the cheapest fix, and GridSetu's meter data shows which homes to move.
- **Service design.** [`docs/SERVICE_BLUEPRINT.md`](docs/SERVICE_BLUEPRINT.md) follows one stress evening hour by hour for a resident, the local operator, the DISCOM control room and the platform, with what can go wrong at each touchpoint.

### Unit commitment study

A day-ahead mixed-integer schedule (PyPSA with HiGHS) against the linear market, stress week:
- **Coal stays on all week.** Stopping a coal unit overnight saves less than its ₹9 lakh restart.
- **Gas is started 7 times** for evening peaks and runs 50 hours, against 57 in the linear market.
- **Peaks cost more than the linear market assumes.** A ₹60,000 start and a 20 MW minimum load make the gas unit too expensive for short spikes, so the schedule sheds more (356 MWh against 337 MWh) and costs ₹10 lakh (0.5%) more. Flexible demand, such as a GridSetu reserve, is worth more than the linear market suggests.

Feeder results use the linear market so they stay comparable with Phase 1.

**Where the model disagrees with earlier estimates**
- **Solar utilisation:** the earlier figure of 61% to 84% is not supported. Daytime load on this feeder always exceeds its 150 kWp of solar, so both scenarios already use about 100% of it.
- **Stress events:** during a 30-hour, 125 MW shortfall a 200 kWh battery cannot supply all the relief requested. Lifeline covers most of the gap, but on the largest requests the feeder is still switched off for a few 15-minute steps, with its critical loads kept on.
- **Frequency support:** about 6 MW of fast response from a quarter of the peri-urban feeders is real but small at city scale. Fairness and critical-load protection are the stronger results.

### Does the Reliability Reserve keep its word?

Every evening GridSetu publishes a reserve with a confidence. We checked all 1,260 published forecasts (30 seeds × 2 weeks × T−24h, T−1h and T−15min) against what actually happened. Run it with `python -m gridsetu calibrate --seeds 30`.

<img src="outputs/calibration/reserve_calibration.png" alt="Stated vs observed reserve outcomes, and DISCOM requests vs published reserve" width="100%">

- **What the confidence covers, it delivers.** The published confidence is the chance of holding the feeder's own evening peak under the transformer limit. It said 100% every time, and the peak was held on every evening in both normal and stress weeks.
- **The DISCOM's call needs its own promise.** On 60 evenings (two per stress week, after the coal unit trips) the DISCOM asked this feeder for relief, at 1.6 to 4.5 times the published reserve (median 2.4 times). The first version of GridSetu met none of these calls. So the reserve now carries a second number: a firm **call capacity** (battery spread over the evening, consented Tier 2, and what lifeline can free) with a **call confidence** of 90%.
- **With calls as the DISCOM makes them today** (its full share of the shortage, not what we offered), requests were a median 2.15 times our call capacity, and the feeder met 0 of 60 calls in full. On those evenings it was switched off for part of the evening, with the clinic, school and pump on the battery. A shared battery cannot carry a city-wide generation shortfall on its own; it can carry what it promises.
- **With calls bounded by the day-ahead offer**, as in an ADMS/DERMS dispatch contract, the call was met on 53 of 60 evenings. The 90% call confidence held 90.8% of the time over 153 forecasts: the promise is honest. Run it with `python -m gridsetu calibrate --seeds 30 --bounded-calls`.

### Losses, voltage and transformer ageing (MATLAB low-voltage model)

The simulator above treats the feeder as one point, so it cannot see losses or voltage along the wires. [`matlab/run_f07.m`](matlab/) places the same loads on a radial 415 V network: 3 circuits × 7 buses, 600 m each, in 3×95 mm² LT aerial bunched cable (ABC), fed by a 315 kVA IS 1180 Level-2 transformer. Every parameter and its source is in [`matlab/f07_params.json`](matlab/f07_params.json). The model solves a load flow for every 15-minute step and runs the IEC 60076-7 transformer thermal model. A Python twin (`python -m gridsetu lv-study`) gives the same answer at every step, to within 10⁻⁸.

| Stress week | Baseline | GridSetu, battery at the transformer | GridSetu, storage split across the 3 circuits |
|---|--:|--:|--:|
| Technical losses (lines + transformer) | 2,461 kWh | 2,501 kWh | 2,370 kWh |
| Voltage violations (±6 %) | 191 bus-hours | 183 bus-hours | 110 bus-hours |
| Peak transformer loading | 1.26 pu | 1.10 pu | 1.08 pu |
| Peak transformer hot-spot | 82.7 °C | 78.0 °C | 77.5 °C |

<img src="outputs/lv/charts/lv_placement.png" alt="Losses, voltage violations and peak transformer loading for three storage placements" width="100%">

<img src="outputs/lv/charts/lv_voltage_profile.png" alt="Voltage along the worst circuit at the worst evening step: baseline, battery at the transformer, storage split across the circuits" width="100%">

- **GridSetu protects the transformer.** Peak loading falls from 1.26 to 1.10 pu and the hot-spot peak by about 5 °C. Insulation ageing over the stress week falls from 4.2 to 4.1 equivalent hours, against 168 hours of normal ageing.
- **Where the storage sits matters.** A battery at the transformer cannot reduce current on the wires to the homes, so line losses and voltage drop barely change. The same battery split across the middle of each circuit cuts technical losses by about 4% and voltage violations by 42%, and lifts the worst voltage from 0.906 to 0.914 pu. This is the recommended layout.
- **Voltage still dips below 0.94 pu at the evening peak** at the far end of each circuit (about a third of 15-minute steps touch the limit somewhere on the feeder). GridSetu's bus-level voltage map shows the DISCOM where a tap change or a shorter circuit would pay off.
- **Which network we assume, and why.** The CEA's distribution guidelines recommend aerial bunched cable for congested urban lanes and theft-prone areas, which describes this feeder; its resistance comes from MSEDCL's cable specification (IS 14255). Our first, assumed layout used bare ACSR Rabbit conductor; on that network the voltage was outside limits in 93% to over 99% of steps, which no working feeder would show. We keep it as a sensitivity (`outputs/lv/sensitivity_bare_rabbit.json`): the conclusions on storage placement and the transformer do not change.

### The critical bus at millisecond resolution (Simulink)

Everything above works in 15-minute steps. [`matlab/islanding/`](matlab/islanding/) builds a Simulink model of the moment the feeder trips at 18:45 and runs it at 0.1 ms steps (`run_islanding` in MATLAB). Battery inverter, island switch and critical loads are modelled as an average-value circuit with assumed, marked settings.

- **The feeder trips at 1.0 s.** We modelled two inverter designs:
  - *Inverter following the grid, ordinary island switch:* the voltage falls to 0.55 pu, loss of grid is confirmed after 40 ms and the tie opens after 100 ms. The lights flicker, but this is outside the ITIC curve for sensitive electronics.
  - *Inverter always grid-forming, static transfer switch (recommended):* the inverter holds the voltage up to its current limit (0.34 pu with the whole feeder on it) and a thyristor switch separates the critical bus within 4 ms (ABB's published sense-plus-transfer time). The bus is below 0.7 pu for 12 ms and below 0.9 pu for 23 ms, **within the ITIC curve**, so clinic equipment rides through without a UPS.
- **The water pump starts in the island.** Five times its rated current dips the voltage to 0.965 pu and the frequency to 49.84 Hz; secondary control brings it back to 50 Hz.
- **The grid returns 115° out of phase.** The island speeds up by 0.3 Hz to catch the grid's phase and closes the tie only within 10° and 0.1 Hz, at 6.94 s. The battery then ramps back to its 90 kW evening dispatch.
- **Baseline:** the critical bus is dark for the whole outage.
- **What it costs:** the recommended design needs a grid-forming inverter and a static transfer switch; their extra cost is not yet in the business case and needs a vendor quote.

<img src="docs/images/islanding-simulink-model.png" alt="The generated Simulink model: clock, variant switch, GridSetu critical-bus function, state memory, scopes" width="100%">

<img src="docs/images/islanding-waveforms.png" alt="Simulink run in MATLAB R2025a, both inverter designs and the baseline: critical-bus voltage with a zoom on the transfer, frequency, power, battery current and resynchronisation through a feeder trip" width="100%">

The Simulink model is generated by code (`build_islanding_model.m`), and `run_islanding` checks it against the same equations run as a plain loop: in MATLAB R2025a the two agree exactly for all three variants (largest difference 0). Details in [`matlab/README.md`](matlab/README.md).

### Checked against real weather and real prices

The scenario is synthetic, so we tested its two most important outside inputs against real data for the same calendar dates in 2025 (`python -m gridsetu real-data`, results in `outputs/real_data/`; sources and checks in [`docs/DATA_CARD.md`](docs/DATA_CARD.md)):

- NASA POWER hourly sunshine and temperature for Coimbatore, 20 Jul to 21 Sep 2025.
- IEX day-ahead clearing prices for 14–20 Sep 2025, all 672 fifteen-minute blocks.

Household load stays synthetic (fitted to measured homes) in every case.

**Prices: the real evening is harsher than our curve.** Real prices reached the ₹10/kWh exchange ceiling on 6 of 7 days, for most of the evening. Our curve stops at ₹9.8 and never reaches it. Midday is far cheaper than we assumed: the real 10:00–16:00 average was ₹1.17/kWh, against our ₹2.6. Both points strengthen the case for storing cheap solar-hour energy for the evening.

<img src="outputs/real_data/charts/iex_prices_vs_scenario.png" alt="IEX day-ahead prices for 14-20 September 2025 against the scenario price curve" width="100%">

**Weather: real monsoon sunshine is lower and steadier than ours.** Over the 63 days, real sunshine averaged 4.13 kWh/m²/day against 5.15 kWh/m²/day in our synthetic weather. Our weather has too many bright days and a few darker ones; part of the gap is that NASA's clear-sky sunshine, which includes Indian aerosol levels, is about 13% below our clear-sky model.

<img src="outputs/real_data/charts/weather_real_vs_synthetic.png" alt="Daily solar energy, NASA POWER against synthetic weather, July to September" width="100%">

**Forecast backtest on real weather.** The forecaster was trained on six weeks and tested on the next, for three test weeks. On real weather, with only yesterday's weather as the weather forecast, the actual net load fell inside the 80% range 79.2% of the time, against 78.0% on synthetic weather. Real weather costs the forecast nothing, and the self-adjusting band now sits close to its 80% target on the spiky fitted homes.

<img src="outputs/real_data/charts/forecast_backtest_real_weather.png" alt="Day-ahead forecast range against actual feeder net load on real weather" width="100%">

**The stress week re-run on real inputs** (same grid outage, evening unserved energy on feeder F07, one week):

| Inputs | Baseline | GridSetu |
|---|--:|--:|
| Synthetic weather and prices (as in the results above) | 886 kWh | 651 kWh |
| Real weather | 800 kWh | 465 kWh |
| Real weather and real IEX prices | 809 kWh | 513 kWh |

Our synthetic stress week forces two deeply overcast days; the real week of 14–20 September 2025 had none, so GridSetu does better on it. The critical loads stay powered in all three cases. We keep the harsher synthetic week for the headline figures.

### Our homes against real Indian homes

Household load is the biggest synthetic input, so we compared it with measured data (`python -m gridsetu household-check --sensitivity`). Two sources:

- Prayas Energy Group's eMARC smart-meter data: 116 homes in Maharashtra and Uttar Pradesh, 2018–2020, 15-minute load, public domain ([Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/YJ5SP1)). We processed all 6.1 million main-line readings.
- Tamil Nadu's domestic average: 30,602 million units over 23.9 million connections in 2022-23 ([TN DES](https://des.tn.gov.in/sites/default/files/2025-07/10.%20ELECTRICITY.pdf)).

**Our first homes were too heavy and too synchronised, so we refitted them.** The first model gave each of 420 homes 8.6 kWh a day, nearly twice a measured Indian home, and all of them peaked at the same moment. The household model now used is fitted to eMARC: each home follows the measured daily shape, scaled by its own size, with random appliance bursts on top (a quarter of its energy, about 0.8 kW for about 75 minutes). The feeder's 340 kW is anchored at the evening peak, so the same transformer now serves 1,090 homes.

| Per home | First model (420 homes) | Fitted model (1,090 homes, now used) | Measured Indian home, Aug–Oct |
|---|--:|--:|--:|
| Daily energy | 8.6 kWh a day | 4.9 kWh a day | 4.6 kWh a day (Tamil Nadu average 3.5 kWh a day) |
| Median home's daily energy | 8.3 kWh | 3.2 kWh | 4.1 kWh |
| Evening load, 17:30–19:30 | 0.56 kW | 0.22 kW | 0.21 kW |
| Evening load above the 200 W lifeline floor | 64% | 44% | 37% |
| Coincidence (peak of the average ÷ average of each home's peak) | 0.85 | 0.30 | 0.35 |

The fitted homes match measured energy, evening load and diversity closely. The remaining gaps: the median home is too light (3.2 against 4.1 kWh), so our homes are slightly more unequal than real ones, and a little more of their evening load sits above 200 W.

<img src="outputs/households/charts/households_real_vs_synthetic.png" alt="Average daily load per home: first model, fitted model and measured Indian homes" width="100%">

**What changed in the results** (monthly, both models with the same feeder peak):

| | First model, 420 homes | Fitted model, 1,090 homes |
|---|--:|--:|
| Evening unserved energy, baseline → GridSetu | 2,713 → 482 kWh | 2,223 → 574 kWh |
| Home-hours fully dark, baseline → GridSetu | 5,740 → 291 | 18,167 → 2,483 |
| Whole-feeder outage with GridSetu | 0.5 h | 2.3 h |
| Critical-load outage with GridSetu | 0 h | 0 h |

The core results hold on realistic homes: the clinic, school and pump never go dark, overload trips disappear, and evening unserved energy falls by about three quarters. Lifeline helps less than the first model suggested, because real homes already draw little in the evening, so capping them at 200 W frees less power. The headline figures above all use the fitted model.

### What it costs, and when it pays

`python -m gridsetu economics` prices the pilot feeder for a year (13 stress weeks and 39 normal weeks, matching the headline month), with the real IEX prices and a battery cost from the market: the 2025 Indian benchmark tariff for 2-hour storage, ₹2.3 lakh per MW per month ([IEEFA–JMK, 2026](https://www.ess-news.com/2026/05/19/india-awards-10-4-gw-of-standalone-bess-capacity-in-2025-but-tariff-viability-remains-a-concern/)). That tariff already covers capital, maintenance and return; we double it because a 100 kW unit costs more per MW than a 250 MW tender.

Smart plugs go only where they matter: the 365 homes whose evening Tier-3 load reaches 0.3 kW (an air conditioner or water heater). The business case re-simulates the feeder with only those homes controllable, so any benefit lost is counted. The reliability results above come from the main simulation, which has a plug in every home; with targeted plugs SAIDI is 2.29 h against 2.28 h (see [Targeted smart plugs](#targeted-smart-plugs)).

| Per year, one feeder | ₹ |
|---|--:|
| Battery (benchmark tariff × 2) | 5.52 lakh |
| Smart plugs for Tier 3 in 365 homes (₹1,500 a home, 5-year life) | 1.09 lakh |
| Edge controller and comms | 0.25 lakh |
| **Total** | **₹6.9 lakh a year**, or ₹52.5 per home per month |
| Extra energy bought for the outages avoided (at IEX prices) | 2.17 lakh |

GridSetu avoids 51,440 kWh of outage a year. So it pays for itself if an avoided outage is worth more than **₹17.6 per kWh** to the community:

- Valued at the IEX price ceiling (₹10/kWh), it does not: benefit ÷ cost is 0.57.
- Valued at what diesel backup costs (₹99.55 a litre in Chennai, about ₹33/kWh), it does: benefit ÷ cost is 1.89.
- The battery's price matters most: at utility-scale cost the break-even falls to about ₹12/kWh, at three times it rises to about ₹23/kWh.
- With a plug in every home instead (the sensitivity), the cost is ₹9.0 lakh a year, or ₹69.1 per home per month, and the break-even ₹21.7 per kWh.

GridSetu does not lower the average price paid for each kWh (₹4.00 in both cases), because it serves more energy in the expensive evening. Its value is reliability, not arbitrage.

<img src="outputs/economics/charts/business_case.png" alt="Annual cost of GridSetu against the value of outages avoided" width="100%">

<img src="outputs/economics/charts/business_case_sensitivity.png" alt="Break-even value of avoided outage under different assumptions" width="100%">

### Alternatives: what else could the DISCOM buy?

`python -m gridsetu alternatives` runs each option through the same feeder model, weeks, seeds and random draws as the baseline and GridSetu. The transformer upgrade uses layouts D and E from [`docs/TOPOLOGY.md`](docs/TOPOLOGY.md) (`outputs/lv/layouts.json`), so this table and the layout study tell one story. Annual cost and rupees per avoided home-outage-hour are worked out exactly as in the business case above. Results in `outputs/economics/alternatives.json`.

| Option, per month | Annual cost | SAIDI | Critical-load outage | ₹ per avoided home-outage-hour |
|---|--:|--:|--:|--:|
| Baseline | – | 16.7 h | 16.7 h | – |
| Transformer upgrade only, layout D | price pending | 3.8 h | 3.8 h | pending |
| Transformer upgrade only, layout E | price pending | 3.8 h | 3.8 h | pending |
| GridSetu | ₹6.87 lakh | 2.3 h | 0.0 h | ₹4.44 |
| GridSetu, a plug in every home (sensitivity) | ₹9.04 lakh | 2.3 h | 0.0 h | ₹5.53 |
| GridSetu and the layout D or E upgrade | price pending | 2.3 h | 0.0 h | pending |
| Battery only, no software | ₹5.52 lakh | 3.8 h | 0.0 h | ₹5.38 |
| Home inverters in 30% of homes | price pending | 11.7 h | 16.7 h | pending |

- **Transformer upgrade.** It ends the overload trips: at the evening peak, layout D loads its transformers to 0.93 pu and layout E to 0.74 pu, with the lowest voltage at 1.006 pu and 1.003 pu. But it has no battery, so the clinic, school and pump still go dark whenever the DISCOM rotates the feeder off. Its price is pending a source (TNPDCL schedule of rates or the RDSS cost norm), so its cost columns stay empty.
- **Battery only** costs ₹5.38 per avoided home-outage-hour. GridSetu with targeted plugs costs less, ₹4.44, and it also answers the DISCOM's calls and brings SAIDI from 3.8 h to 2.3 h. With a plug in every home GridSetu would cost ₹5.53, a little more than the battery alone.
- **Home inverters** (900 VA with a 150 Ah 12 V lead-acid battery, about 0.9 kWh usable; ownership ASSUMED). Like our lifeline, an inverter keeps only lights and fans on, and it does not help the clinic, school or pump. With inverters in 10% of homes SAIDI is 15.0 h, in 50% it is 8.3 h. Their recharging load is not added to the feeder, which slightly flatters them. Price pending a source.

### Targeted smart plugs

The business case puts a plug only in homes whose evening Tier-3 load reaches 0.3 kW (an air conditioner or water heater): 365 homes. Every home in the model has some Tier-3 load, but only about 41% of measured homes own an AC or water heater, and a plug in a home without one buys little. Re-simulated with only those homes controllable, the feeder loses almost nothing: SAIDI 2.29 h against 2.28 h with a plug in every home, and 51,440 kWh of outage avoided a year against 52,081 kWh. Against a plug in every home (kept as a sensitivity), the cost falls from ₹69.1 to ₹52.5 per home per month, the break-even from ₹21.66 to ₹17.57 per kWh, and the cost per avoided home-outage-hour from ₹5.53 to ₹4.44.

### Value of lost load

What the avoided outages are worth to each kind of customer, next to the IEX and diesel valuations above. A class without a sourced value is left out, so the total is a lower bound.

| Customers | Outage avoided a year | Value of lost load | Value a year |
|---|--:|--:|--:|
| Homes | 44,262 kWh | ₹124.22/kWh ([Khanna & Rowe, 2024](https://doi.org/10.1016/j.reseneeco.2024.101425), Delhi households) | ₹55.0 lakh |
| Shops and workshops | 3,343 kWh | pending source | – |
| Clinic, school and pump | 3,835 kWh | pending source | – |

Counting homes alone, benefit ÷ cost is 6.08. The Ministry of Power's resource-adequacy guidelines illustrate their method with ₹140/kWh for all load ([2023](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2023/jun/doc2023628218801.pdf), an illustration, not a notified value); at that value the outages avoided are worth ₹72.0 lakh a year, and benefit ÷ cost is 7.97.

### How often is there a stress week?

The headline month has one stress week in four, which is 13 a year. With fewer, the same weekly results give:

| Stress weeks a year | SAIDI a year, baseline | SAIDI a year, GridSetu | Break-even per kWh | ₹ per avoided home-outage-hour | Benefit ÷ cost at diesel |
|---|--:|--:|--:|--:|--:|
| 13 (headline) | 217 h | 30 h | ₹17.57 | ₹4.44 | 1.89 |
| 6 | 184 h | 14 h | ₹18.41 | ₹4.82 | 1.80 |
| 3 | 170 h | 7 h | ₹18.79 | ₹5.00 | 1.77 |

Most of the baseline's outage hours come from the overloaded transformer on ordinary evenings, not from the stress weeks, so the case changes little when stress weeks are rarer. Results in `outputs/economics/stress_frequency.json`.

### Who owns it, who runs it, who pays

Full model, roles and maintenance plan: [`docs/OWNERSHIP.md`](docs/OWNERSHIP.md). Computed by `python -m gridsetu ownership`.

- **Allowed:** the Electricity (Amendment) Rules, 2025 let a DISCOM, an independent storage service provider or a consumer own or operate a battery and sell, lease or rent its capacity.
- **Recommended model:** the DISCOM buys feeder reliability as a service. A local operator (a small energy-service company or a cooperative) owns the battery and is paid a fixed monthly availability fee: the same contract form as India's 2025 utility battery tenders. A trained local operator, for example from a women's self-help group, does the daily checks and runs the help desk. The residents' committee sets the fairness rules and hears complaints. The battery vendor holds the maintenance contract.
- **Who pays:** the DISCOM pays ₹6.73 lakh a year (battery, controller, local operator); the smart plugs for 365 homes are a one-off grant of ₹5.5 lakh (state scheme or company CSR). **Homes pay nothing extra.**
- **What the DISCOM gets back:** a ₹20.0 lakh transformer upgrade put off (₹1.90 lakh a year) and fewer technical losses (₹0.19 lakh a year). Its net cost is ₹4.64 lakh a year, **₹9.03 per kWh of outage avoided**.
- **Affordable?** The whole cost is ₹59.8 per home per month. Tamil Nadu's May 2026 move from 100 to 200 free units per bill costs about ₹99 per benefiting home per month; GridSetu costs less and buys reliability, not units.
- **The critical-load island costs extra.** The dedicated circuit, feeder pillar, static switch and pump soft starter that the fault and safety studies call for come to ₹12.0 lakh (cable and pillar at MSEDCL rates; switch and soft starter ASSUMED), ₹1.53 lakh a year over 15 years. Funded as a one-off grant with the plugs (₹17.5 lakh in all; the island protects a clinic, a school and drinking water), the DISCOM's cost stays ₹9.03 per kWh. Inside the availability fee it would be ₹12.01 per kWh, above the exchange ceiling, so we recommend the grant.
- **An ageing battery.** If the operator never tops up capacity, the battery keeps 98.4% of its reliability benefit on average over ten years (study 16) and the DISCOM's cost rises to ₹9.18 per kWh. A contract that obliges the operator to keep 200 kWh available holds it at ₹9.03.

```mermaid
flowchart LR
    D["DISCOM"] -->|"availability fee"| OP["Local operator<br/>(owns battery)"]
    OP -->|"day-ahead Reliability Reserve, reserve on call"| D
    S["State scheme / CSR"] -->|"one-off smart-plug grant"| OP
    OP -->|"wage"| L["Local operator staff<br/>(self-help group)"]
    OP -->|"maintenance contract"| V["Battery vendor"]
    R["Residents' committee"] -->|"fairness rules, complaints"| OP
    D -->|"power, no extra charge"| H["Homes, workshops,<br/>clinic, school, pump"]
    H -->|"bills as today"| D
```

---

## Hardware bench: built and measured

The pilot feeder rebuilt at **1:1000 power** on a real panel: an ESP32-S3 switching eight lamps through eight
relays, three PZEM-004T meters (feeder, critical load, household groups), MCB, RCCB and a latching E-stop, and a
Raspberry Pi 5 dashboard. **MEASURED, BENCH SCALE 1:1000**; battery VIRTUAL, DISCOM calls MOCK.

![Bench cases: photo above, dashboard below](hardware/bench_final/evidence/four_cases_photo_and_dashboard.jpg)

Same evening on the bench: without GridSetu the breaker trips (1 trip, peak 324.7 W on a 300 W limit); with
GridSetu one household group pauses instead (0 trips, 0 fairness violations). Stop the controller and the ESP32
puts every home back on; cut the grid or press the E-stop and the clinic lamp stays on. Every case, photographed
with the dashboard at the same moment: [hardware/bench_final](hardware/bench_final/README.md).

**Circuit, as built.** Every wire is drawn from the checked wire list (84 wires, each once; R3 is a spare relay).

![Power circuit, 230 V, as built](hardware/bench_final/wiring/power_circuit.png)

![Low-voltage circuit: ESP32-S3, relay board, buttons, meter bus](hardware/bench_final/wiring/low_voltage_circuit.png)

Full-size drawings: [power circuit](hardware/bench_final/wiring/power_circuit.svg) · [low voltage](hardware/bench_final/wiring/low_voltage_circuit.svg).

## Run it locally

**Live demo:** [gridsetu-live.netlify.app](https://gridsetu-live.netlify.app/) is a static snapshot of the dashboard with the reference runs. In the scenario lab, visitors can switch between 96 pre-run settings (battery, transformer, solar, plant breakdown, lost messages; `python -m gridsetu whatif`). The free-form lab and the copilot need the API.

**Requirements:** Python 3.11 or newer (`requirements-lock.txt` is verified on Python 3.13), Node 20 or newer. About 2 GB of RAM; no GPU needed.

```bash
git clone https://github.com/HUNT-001/gridsetu.git
cd gridsetu
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-lock.txt     # exact versions; requirements.txt has ranges

# build the dashboard once
cd web && npm install && npm run build && cd ..

# optional: copilot keys (Claude, or a free Groq / Gemini / OpenRouter key)
cp .env.example .env                                  # then edit .env

# start the API and the dashboard
python -m gridsetu serve                              # http://127.0.0.1:8000
```

The first start simulates the reference scenario (3 seeds, plus the 20-feeder fleet and unit-commitment studies, about 4 minutes) and caches it in `.cache/runs/`. Later starts are instant.

| Command | What it does |
|---|---|
| `python -m gridsetu serve` | API plus built dashboard on port 8000 |
| `python -m gridsetu run --seeds 3` | Batch study: charts, CSVs and `outputs/summary.txt` |
| `pytest -q` | 190 tests: physics and safety invariants, unit commitment, the fleet and the map, copilot tools, the Claude and OpenAI-compatible tool loops, offline answers and replay |
| `python -m gridsetu calibrate --seeds 30` | Checks every published reserve confidence against the outcome (about 14 minutes on 2 cores) |
| `python -m gridsetu numbers --check README.md` | Rebuilds `outputs/numbers.json` and fails if the README quotes a figure that no longer matches |
| `bash scripts/reproduce.sh` | Re-runs the full study and fails if any committed result changes by more than one part in a billion (install `requirements-lock.txt` first) |
| `python -m gridsetu lv-study` | Low-voltage network study (Python twin of the MATLAB model) and its charts, in `outputs/lv/` |
| `python -m gridsetu layout-study` | Candidate LV layouts A–E at the evening peak (see `docs/TOPOLOGY.md`), in `outputs/lv/layouts.json` |
| `python -m gridsetu alternatives` | Transformer upgrade, battery only, home inverters, targeted smart plugs, value of lost load and stress frequency, in `outputs/economics/alternatives.json` and `stress_frequency.json` |
| `python -m gridsetu deck-figures` | Writes `docs/FIGURES_FOR_DECK.md`: every figure the deck and form quote, with its registry key, from `outputs/numbers.json` |
| `matlab/run_f07.m`, `matlab/make_figures.m` | The MATLAB low-voltage model and its charts (MATLAB R2019b+ or GNU Octave 7+, no toolboxes) |
| `python -m gridsetu household-check` | Our synthetic homes against measured Indian homes; `--sensitivity` re-runs with 720 and 1,030 homes (about 10 minutes) |
| `python -m gridsetu economics` | Rupee business case at real IEX prices, in `outputs/economics/` (about a minute) |
| `python -m gridsetu real-data` | Checks the scenario against real weather (NASA POWER) and real prices (IEX), in `outputs/real_data/` (about 40 seconds) |
| `python -m gridsetu export-matlab` | Writes per-bus load profiles of feeder F07 for the MATLAB low-voltage model (`outputs/matlab/`) |
| `python -m gridsetu fetch-osm` | Download real OpenStreetMap streets for the city map (`--bbox south,west,north,east` to choose the area) |
| `python -m gridsetu replay --broker host:1883` | Publish a run as live telemetry to MQTT |
| `cd web && npm run dev` | Dashboard with hot reload on port 5173, with the API proxied |
| `cd web && npm run build:demo` | One self-contained HTML file with a data snapshot, for sharing without a server |

**API**

| Route | Returns |
|---|---|
| `GET /api/v1/runs` | Runs and their status |
| `POST /api/v1/runs` | Starts a scenario-lab run from `{"knobs": {...}}` |
| `GET /api/v1/runs/{id}/progress` | Live progress as Server-Sent Events |
| `GET /api/v1/runs/{id}/{resource}?week=stress` | `meta`, `summary`, `city`, `feeder`, `households`, `wams`, `island`, `network`, and on runs with the city-wide studies `fleet`, `uc` and `map` |
| `POST /api/v1/adms/ingest` | Mock ADMS/DERMS ingest of a Reliability Reserve |
| `GET /api/v1/copilot/status` | Which copilot backend is active |
| `POST /api/v1/copilot/chat` | Copilot turn as Server-Sent Events: text deltas, tool calls, dashboard actions |
| `GET /api/v1/live/stream?week=&start=&speed=` | Live telemetry replay as Server-Sent Events |

---

## Project structure

```
gridsetu/
├── config/city.yaml          every assumption: regions, plants, classes, feeder, comms, protection
├── src/gridsetu/
│   ├── weather.py            solar geometry, monsoon cloud cover, wind, day-ahead weather forecast
│   ├── profiles.py           class load curves, 1,090-household feeder fitted to eMARC, synthetic history
│   ├── forecast.py           LightGBM quantile regression with conformal calibration
│   ├── market.py             day-ahead market splitting and real-time redispatch (Pyomo + HiGHS)
│   ├── feeder.py             feeder planner LP, edge controller, islanding, Reliability Reserve
│   ├── reserve.py            uncertainty engine and the reserve object
│   ├── fairness.py           rotation ledger
│   ├── comms.py              communication slices
│   ├── network.py            220/33/11 kV AC power flow (pandapower)
│   ├── wams.py               two-area frequency dynamics, SPS and UFLS
│   ├── island.py             isolated solar, battery and diesel microgrid
│   ├── metrics.py            load, diversity, demand, capacity and plant use factors
│   ├── fleet.py              the 20 R3 feeders under both controllers, adoption curve
│   ├── uc.py                 day-ahead unit commitment (PyPSA MILP) against the linear market
│   ├── citymap.py            city map geometry: generated streets or OpenStreetMap (fetch-osm)
│   ├── envfile.py            .env loader
│   ├── realdata.py           real weather (NASA POWER) and IEX prices, mapped onto the simulated week
│   ├── realstudy.py          real-data validation: prices, weather, forecast backtest, stress week
│   ├── runner.py, plots.py   batch study and deck charts
│   ├── api/                  FastAPI service and payload packing
│   └── copilot/              copilot tools, Claude / OpenAI-compatible / Ollama / offline providers, live replay, MQTT
├── web/                      React 19, Vite, Tailwind v4, Radix/shadcn-style components
│   └── src/
│       ├── components/city/  canvas city scene, feeder inset, playback
│       ├── components/fleet/ canvas city map for the 20-feeder fleet
│       ├── components/       uPlot charts, virtualised table, UI primitives
│       ├── components/copilot/  chat panel and safe Markdown renderer
│       ├── lib/              API client, query hooks, UI store and clock, copilot and live stores
│       └── pages/            control room, city, feeder, city map, households, protection, architecture, lab
├── tests/                    invariants, Phase 2 studies, copilot
├── .env.example              copilot keys and settings
└── docs/images/              screenshots and animations used in this README
```

**Stack**

| Area | Tools |
|---|---|
| Simulation | Pyomo and PyPSA with HiGHS, pandapower, LightGBM, NumPy, pandas |
| Service | FastAPI, orjson, Server-Sent Events |
| Copilot | Anthropic Messages API (tool use), OpenAI-compatible chat APIs, Ollama, paho-mqtt |
| Interface | React 19, Vite, Tailwind v4, Radix primitives (shadcn-style), TanStack Query and Virtual, Zustand, uPlot, GSAP, Lenis |
| Type and icons | Inter, Instrument Serif and Source Code Pro (self-hosted); one inline SVG sprite of Lucide icons |

---

## Modelling assumptions

All values live in [`config/city.yaml`](config/city.yaml).

- **Pilot feeder:**
  - 1,090 households, 35 micro-enterprises, 340 kW evening peak. Household load is fitted to measured Indian homes (Prayas eMARC).
  - A 300 kW transformer, so the evening peak overloads it. This is the overloaded-transformer case RDSS targets.
  - Community battery 200 kWh / 100 kW, with 2 hours of Tier-1 energy held back for islanding.
- **Protection trips:** probabilistic above the transformer rating, with one hour to restore.
- **DISCOM relief:**
  - Requests equal the regional domestic shed fraction times the feeder's load.
  - GridSetu must deliver at least 95% of a request, or it is rotation-tripped like any other feeder. This stops it from free-riding on its neighbours.
- **Shedding order:** revenue-driven, as at a cash-strapped DISCOM. Irrigation and domestic loads go first; traction and municipal are never shed.
- **Market:** ATC-based market splitting with a ₹10/kWh exchange ceiling. Thermal units stay within ±5 MW of their day-ahead schedule in real time.
- **Communications:** 15% packet loss on the 2G/4G control slice, with 3 retries.
- **Lifeline:** a 200 W floor per home, with 5% of limited homes exceeding it and being disconnected by their meter. At a 400 W floor lifeline helps far less, so the floor matters. The DISCOM's calls are its full share of the shortage unless `discom_calls_bounded_by_offer` is set.
- **Forecasts:** trained on 8 synthetic history weeks. `simulation.weather_source: nasa_power` and `exchange_price.source: iex` switch to real 2025 weather and prices (see the data card).

## Limitations

- The headline results use synthetic data. Weather and exchange prices have been checked against real 2025 data, and household load is fitted to measured homes in Maharashtra and Uttar Pradesh (not Tamil Nadu); the city's generation and the feeder itself are still synthetic. No live DISCOM telemetry or feeder measurement was used.
- The static transfer switch and pump soft starter are priced by assumption (₹3.0 and ₹0.25 lakh); no public Indian rate was found. The second-life battery price and life are assumed.
- The ownership model (docs/OWNERSHIP.md) has not had legal or regulatory review; the DISCOM contract, the local operator wage and the cost of the grid-forming inverter and static switch are assumptions or still to be quoted.
- Feeder results use the linear market. Unit commitment is a separate study, and its schedule leaves ramp limits out. Real time assumes perfect foresight for fast units within each day.
- In the fleet study, feeders respond to the city but the city does not respond to them: the fleet's reserve is not yet offered back into the market.
- The frequency model is a two-area aggregate, not a full dynamic network model.
- The forecasts have been backtested on real weather but not on real feeder load. Real weather is hourly, so it has no within-hour cloud variability, which flatters the solar forecast. The full-year study ([docs/FULL_YEAR.md](docs/FULL_YEAR.md)) runs on real weather; the headline month stays on synthetic weather.
- The DISCOM's calls are larger than the firm call capacity (median 2.15 times), so with calls as today the call confidence can rarely be tested; with calls bounded by the offer it holds. Whether a DISCOM would contract on the offer is a policy question, not a modelling one.
- The fitted homes use 4.9 kWh a day, close to measured homes in Maharashtra and Uttar Pradesh (4.6) but above the Tamil Nadu average (3.5), and the median home is lighter than measured. The forecast's 80% range covers the actual only about 73% of the time on these spikier homes.
- The business case uses one real IEX week (September 2025) for all 52 weeks, a 2x premium for community-scale storage and assumed smart-plug and controller costs. It does not count avoided transformer failures, diesel saved at the clinic, or the DISCOM's revenue on the extra energy sold.
- Lifeline needs the smart meter's load limit to be set remotely in real time. Indian prepaid specifications include a utility-set load limit with automatic disconnect and reconnect; remote real-time changes must be confirmed with the DISCOM or meter vendor. Rationing homes to a lifeline in a shortage would also need the state regulator's approval.
- The low-voltage network (circuit lengths, conductor, bus positions, power factor) is assumed, not surveyed; the conductor is aerial bunched cable, with the earlier bare-conductor layout as a sensitivity. The voltage limit awaits confirmation against the Tamil Nadu supply code. Each assumption is marked in `matlab/f07_params.json`.
- With loose library versions (`requirements.txt`) the headline figures move by 1 to 3%. Use `requirements-lock.txt` to reproduce them exactly.

## Roadmap

- [x] **Phase 1:** multi-layer simulator, market, feeder controller, protection studies, tests
- [x] **Phase 2:** city-wide GridSetu fleet, PyPSA unit commitment, city map with OpenStreetMap streets
- [x] **Phase 3:** control-room dashboard, API, mock ADMS ingest, scenario lab
- [x] **Phase 4:** operator copilot (Claude, Ollama or offline) with tool calls into the simulator; live telemetry replay with an MQTT bridge
- [x] A second reserve confidence for the expected DISCOM call, and calls bounded by the published reserve
- [ ] Next: offer the fleet's aggregated Reliability Reserve into the market, so the city schedules around it
- [ ] Later: TimescaleDB history for the replay stream

---


