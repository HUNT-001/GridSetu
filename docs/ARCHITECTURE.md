# Architecture: data, energy and money on one feeder

One diagram shows the three flows on pilot feeder F07 (the legend is in the diagram):

- **Energy** (solid orange lines): from the grid, the rooftop solar and the community battery to the homes, workshops and critical loads.
- **Data and control** (dashed blue lines): meter readings, forecasts, the day-ahead Reliability Reserve, signed commands and notices to residents.
- **Money** (thick green lines): who pays whom. Homes pay nothing extra.

Sizes come from `config/city.yaml`. Costs and results are in the README and [`OWNERSHIP.md`](OWNERSHIP.md); none are repeated here.

The exports are in [`images/architecture_flows.png`](images/architecture_flows.png) and [`images/architecture_flows.pdf`](images/architecture_flows.pdf). To make them again after editing the diagram, run `bash scripts/export_architecture.sh`.

```mermaid
flowchart LR
    %% ---------------- energy side
    subgraph GRID["Grid"]
        direction TB
        IEX["IEX day-ahead market"]
        G33["33/11 kV substation<br/>11 kV feeder"]
    end
    subgraph F07["Feeder F07, low voltage"]
        direction TB
        DT["Distribution transformer<br/>315 kVA"]
        LV["LV street circuits"]
        BAT["Community battery<br/>200 kWh / 100 kW"]
        SS["Static transfer switch"]
        PV["Rooftop solar<br/>90 kWp, behind home meters"]
    end
    subgraph USERS["Customers"]
        direction TB
        HOMES["1,090 homes<br/>smart meter; smart plug where<br/>there is an AC or water heater"]
        ENT["35 workshops<br/>Tier 2, opted in"]
        CRIT["Clinic, school, water pump<br/>Tier 1, never paused"]
    end

    %% ---------------- control and people
    subgraph CTRL["GridSetu"]
        direction TB
        EDGE["Edge controller<br/>at the battery"]
        PLAT["GridSetu platform<br/>forecast, Reliability Reserve,<br/>fairness ledger, dashboard"]
    end
    subgraph PEOPLE["Who runs and pays"]
        direction TB
        DISCOM["DISCOM control room<br/>ADMS / DERMS"]
        OP["Local operator<br/>owns the battery"]
        RWA["Residents' committee"]
        GRANT["State scheme or company CSR"]
        VEND["Battery vendor"]
    end

    %% energy (links 0-8)
    G33 ==> DT
    DT ==> LV
    PV ==> LV
    LV <==> BAT
    LV ==> HOMES
    LV ==> ENT
    LV ==> SS
    BAT ==>|"island if the 11 kV line trips"| SS
    SS ==> CRIT

    %% data and control (links 9-19)
    HOMES -.->|"meter readings"| EDGE
    EDGE -.->|"pause and resume Tier 3; lifeline cap"| HOMES
    EDGE -.->|"charge and discharge"| BAT
    EDGE <-.->|"feeder state; next-day plan"| PLAT
    IEX -.->|"prices"| PLAT
    PLAT -.->|"day-ahead Reliability Reserve<br/>(IEC 61968-5)"| DISCOM
    DISCOM -.->|"signed reserve call"| PLAT
    PLAT -.->|"pause notice by SMS"| HOMES
    HOMES -.->|"override (always honoured)"| PLAT
    PLAT -.->|"monthly fairness ledger"| RWA
    PLAT -.->|"alarms, daily report"| OP

    %% money (links 20-24)
    DISCOM ==>|"availability fee"| OP
    GRANT ==>|"one-off grant for the smart plugs"| OP
    OP ==>|"maintenance contract"| VEND
    HOMES ==>|"normal tariff, nothing extra"| DISCOM
    DISCOM ==>|"power purchase"| IEX

    %% legend (links 25-27): one sample line per flow
    subgraph LEGEND["Legend"]
        direction TB
        K1a[" "] ==>|"energy"| K1b[" "]
        K2a[" "] -.->|"data and control"| K2b[" "]
        K3a[" "] ==>|"money"| K3b[" "]
    end

    classDef energy fill:#FFF4E5,stroke:#D97706,color:#1F2937
    classDef data fill:#EAF2FF,stroke:#2563EB,color:#1F2937
    classDef people fill:#ECFDF5,stroke:#059669,color:#1F2937
    class G33,DT,LV,BAT,SS,PV,HOMES,ENT,CRIT energy
    class EDGE,PLAT,IEX data
    class DISCOM,OP,RWA,GRANT,VEND people
    classDef key fill:none,stroke:none,color:#00000000
    class K1a,K1b,K2a,K2b,K3a,K3b key
    style LEGEND fill:#FFFFFF,stroke:#9CA3AF
    linkStyle 0,1,2,3,4,5,6,7,8 stroke:#D97706,stroke-width:2.5px
    linkStyle 9,10,11,12,13,14,15,16,17,18,19 stroke:#2563EB,stroke-width:1.5px
    linkStyle 20,21,22,23,24 stroke:#059669,stroke-width:3.5px
    linkStyle 25 stroke:#D97706,stroke-width:2.5px
    linkStyle 26 stroke:#2563EB,stroke-width:1.5px
    linkStyle 27 stroke:#059669,stroke-width:3.5px
```

## What each part does

| Part | Role | Code |
|---|---|---|
| Edge controller | Runs the battery and Tier-3 pauses every 15 minutes. If the platform or the communications fail, it keeps the critical loads on and starts no new pauses | `feeder.py`, `comms.py` |
| GridSetu platform | Forecasts the feeder's net load with a calibrated range and publishes the Reliability Reserve the day before. It keeps the fairness ledger (the homes paused least go first) and runs the dashboard | `forecast.py`, `reserve.py`, `fairness.py`, `api/` |
| DISCOM | Receives the reserve in its ADMS, calls it with a signed command and pays a fixed availability fee | `security.py` (signed commands) |
| Static transfer switch | Islands the clinic, school and pump on the battery when the 11 kV line trips, and never backfeeds the dead line | `island.py`, `matlab/` (Simulink) |
| Local operator | Owns the battery, does daily checks and runs the help desk, paid through the availability fee | [`OWNERSHIP.md`](OWNERSHIP.md) |
| Residents' committee | Agrees the fairness rules and reviews the ledger every month | [`SERVICE_BLUEPRINT.md`](SERVICE_BLUEPRINT.md) |
