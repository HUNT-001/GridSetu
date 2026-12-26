"""GridSetu bench build day: one web page (tick as you go) generated from the same validated data as
build_manual.pdf. Imports manual.py, which re-runs the validation (every wire drawn once, every net rebuilt)
and stops if anything is wrong. Writes build_day.html.
"""
import html, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import manual as M  # noqa: E402  (runs validation; exits 1 on any error)
import site_extra as X  # noqa: E402
import subprocess
for script in ("verify_electrical.py", "verify_mutations.py"):   # passes 2-3 and the fault injection must pass
    if subprocess.run([sys.executable, str(HERE / script)], capture_output=True).returncode:
        sys.exit(f"{script} failed: fix the wiring before making the page")
VE = json.loads((HERE / "verify_electrical.json").read_text())
VM = json.loads((HERE / "verify_mutations.json").read_text())

E = html.escape
WK, MODS, F, X5FIG, COL, WIRE_TXT = M.WK, M.MODS, M.F, M.X5FIG, M.COL, M.WIRE_TXT
COUNT = {m[0]: sum(1 for w in WK if w["module"] == m[0]) for m in MODS}

WHO = {"1": "A", "2": "A", "3": "A", "4": "B", "5": "B", "6": "C", "7": "C", "8": "B", "9": "C"}
TIME = {"1": "35 min", "2": "50 min with X5", "3": "40 min", "4": "60 min with mounting", "5": "35 min",
        "6": "40 min", "7": "60 min", "8": "45 min", "9": "25 min"}

FIX = {
 "1": [("Input LEDs light but no relay clicks", "G1 is not reaching the coils. Meter on JD-VCC to JD-GND: must read 5 V. If 0 V, re-seat C11 and C12. If −5 V, C11 and C12 are swapped."),
       ("No input LED ever lights", "C10 (VIN → VCC) or C01 (GND → GND) is missing or on the wrong pin. VIN to GND on the ESP32 must read about 4.7–5 V on USB."),
       ("The wrong relay clicks", "Two IN jumpers are swapped. Follow each of C02–C09 by hand from the ESP32 pin to the IN pin and compare with the table."),
       ("ESP32 resets when the relays click", "The JD-VCC jumper cap is still on, so the coils load the laptop USB. Pull it off.")],
 "2": [("A pin reads 0 V without pressing", "The button is wired across a pair that is closed at rest, or a bare wire end touches GND. Re-find the 0 Ω-when-pressed pair with the meter."),
       ("Pressing never reads 0 Ω to X5 GND", "C16, C17 or C18 is missing, or X5's BGND terminal is not joined to its GND trace. Check the trace on the X5 drawing.")],
 "3": [("RX trace does not read 3.3 V", "RP (4.7 kΩ) is missing or on the wrong trace, or C20 (3V3) is not landed. RX trace to 3V3 trace must read 4.7 kΩ with USB off."),
       ("Later: one meter never answers", "Its diode is backwards (band must face the PZEM TX), its TX and RX are swapped, or its address was not set. Two meters with the same address both look broken."),
       ("Later: no meter answers", "C21 and C22 swapped at the ESP32 (RX2 = GPIO 40, TX2 = GPIO 41), or the meters have no mains on their screws yet.")],
 "4": [("Later: relays stay off after you release the E-stop", "That is correct: the supply-loss interlock latched them off. Start a run or the calibration to re-arm. Same after F1 or Q1 trips."),
       ("Open where it should read under 1 Ω", "F1 or Q1 is off, the E-stop is pressed, or a ferrule is clamped on insulation. Tug each wire; re-strip to 8 mm."),
       ("Later: Q1 trips the moment you switch on", "An N wire touches PE, or an N from the lab UPS side (X4) is joined to the feeder side. Re-do dead check 4.")],
 "5": [("X2 L reads under 1 Ω to X0 L with relays off", "W12/W13 landed on NC instead of NO. On this relay board NO is the screw that reads open to COM with the coil off."),
       ("Later: M1 reads 0 W with lamps on", "W14 is not through M1's ring, or a neutral passes through it too. Only W14, once, through the middle.")],
 "6": [("A lamp holder reads open with its relay shorted", "Holder screws are L and N: the centre contact must be L. Re-check W18–W27 against the table.")],
 "7": [("X3 does not reach X2 L", "W28 (X2 L7 → X3 L1) is missing or loose. It is one wire, threaded through M3's ring."),
       ("A group lamp lights from the wrong relay", "R4/R5/R6 NO wires swapped. Follow W31–W38 by hand.")],
 "8": [("X4 reads under 1 Ω to anything on X2 or X0", "Back-feed path. Do not power. A U wire is landed on the feeder side: every U wire must stay inside the red box (X4, M2, L8)."),
       ("M2 reads nothing with P2 plugged in", "Lab UPS socket switch off, P2 not fully in, or U01/U02 loose at X4.")],
 "9": [("A socket earth reads open to the plug earth", "Its E wire is on the wrong screw or not tight. One wire per screw on the PE bar.")],
}

PREP = [
 "Every part on the parts list is on the bench (tick them below).",
 "PZEM addresses set: M1 = 0x01, M2 = 0x02, M3 = 0x03, one meter at a time, on the lab's protected test lead with the supervisor (sketch below). Tape a label on each.",
 "Laptop: repo installed (pip install -e .), mosquitto running, keys made (python -m gridsetu.bench.keys).",
 "Firmware flashed once with secrets.h filled in; serial monitor at 115200 prints \"GridSetu edge ready\".",
 "Rehearsal without mains passes: python -m gridsetu.bench.run --device fake --fast.",
 "Ferrule markers printed or written for all 88 wire numbers (C01–C34, W01–W42, U01–U06, E01–E04, E06, E07; no E05).",
 "Supervisor booked for the dead checks and power-on (afternoon).",
]

PLAN = [  # (who, short, label, start, end) in hours from 09:00
 ("All", "Mount", "Safety brief, test the RCCB, mount the DIN rail (F1, Q1) and all parts", 0, 1),
 ("A", "Mod 1–3", "Modules 1–3: X5 perfboard, relay board, buttons, meter bus", 1, 3.5),
 ("A", "Laptop", "Laptop and firmware check, fake-device rehearsal", 3.5, 4.5),
 ("B", "Mod 4, 5, 8", "Modules 4, 5, 8: supply, breaker relays + M1, lab UPS supply + L8", 1, 4.5),
 ("C", "Mod 6, 7, 9", "Modules 6, 7, 9: lamps, household groups + M3, earth (after B has X2 in place)", 1.5, 4.5),
 ("All", "Lunch", "Lunch", 4.5, 5),
 ("All", "Dead", "Dead checks with the supervisor", 5, 6),
 ("All", "Power", "Power-on, one step at a time", 6, 7),
 ("All", "Calibrate + runs", "Calibrate, then baseline, GridSetu, fail-safe and grid-loss runs", 7, 10.5),
 ("All", "Repeat", "Repeat runs, analyse, freeze results, film", 10.5, 12),
]

DEAD = [("Plug L–PE and N–PE (insulation tester at 500 V if the lab has one, else highest Ω range)", "above 1 MΩ"),
        ("Plug L–N, relays unpowered", "open"),
        ("Short R1 and R2 COM–NO with test leads, fit the lamps, plug L–N", "a few ohms to a few tens of ohms (cold filaments); rises as each lamp is removed"),
        ("Remove test leads. X4 L and X4 N to anything on X2 or X0", "open"),
        ("ESP32 GND to plug L, N and PE", "open"),
        ("Lamp holders and E-stop box plastic, lamp board wood. DIN rail not earthed: rail ends taped, no wire lying on it", "checked"),
        ("Walk every wire of modules 1–9 with the supervisor", "all ticked twice")]

POWER = ["Socket tester in the lab socket you will use: it must show correct wiring. If L and N are swapped there, the E-stop would break neutral instead of live: use another socket and tell the supervisor.",
         "Lamps OUT. Plug in. F1 on, Q1 on. Press the RCCB test button: Q1 must trip. Reset it.",
         "Plug G1 into S4, ESP32 on USB. Relays R1–R6 click on. Serial log: M1 and M3 read about 230 V; M2 reads nothing (P2 out).",
         "Press the E-stop: every relay drops and the feeder goes dead. Release it: the relays must STAY OFF (ESP32 LED steady off, laptop log shows supply_lost). Only starting a run or the calibration re-arms them. If they come back on by themselves, stop: the firmware is not the current version.",
         "Plug P2 into the lab UPS socket and switch it on. M2 now reads about 230 V.",
         "Fit the lamps one at a time. Run python -m gridsetu.bench.calibrate: every lamp lights only with its own relay, and M1 rises by about its wattage. The R3 step (the S1 lamp) must add about 40 W: if calibrate warns that S1 is empty, fit that lamp and run it again.",
         "Scope (isolated probe) on X2 L–N and on L8: clean 50 Hz.",
         "All lamps on: M1 reading vs the lab wattmeter, within 2 %."]

RUNS = [("Calibrate", "python -m gridsetu.bench.calibrate"),
        ("Baseline evening (9 min)", "python -m gridsetu.bench.run --mode baseline --cal hardware/runs/calibration.json --dashboard"),
        ("GridSetu evening (9 min). Press B1 when the terminal says so", "python -m gridsetu.bench.run --mode gridsetu --cal hardware/runs/calibration.json --dashboard"),
        ("Fail-safe: relays back to safe state within 5 s", "python -m gridsetu.bench.run --scenario failsafe --cal hardware/runs/calibration.json"),
        ("Grid loss: scope CH1 on TP1, CH2 on TP2", "python -m gridsetu.bench.run --scenario island --cal hardware/runs/calibration.json"),
        ("Results", "python -m gridsetu.bench.analyze --gridsetu hardware/runs/<g> --baseline hardware/runs/<b> --failsafe hardware/runs/<f> --island hardware/runs/<i>")]

PASS = [("H1", "Reserve call met", "M1 at or under the call target for ≥ 90 % of each call (after 2 s to settle)"),
        ("H2", "Overload prevented", "Baseline trips ≥ 1; GridSetu 0, highest 30 s mean of M1 ≤ 300 W"),
        ("H3", "Critical load kept", "M2 never below 80 % of L8; scope gap on TP2 ≤ 20 ms"),
        ("H4", "No back-feed", "TP1 and TP3 under 5 V while R1+R2 are open"),
        ("H5", "Fail-safe", "Safe state ≤ 5 s after the last heartbeat (+1.5 s slack)"),
        ("H6", "Signed commands", "7 of 7 attack messages rejected; no legitimate command rejected"),
        ("H7", "Fairness", "No group paused two intervals running; B1 override honoured"),
        ("H9", "Meter check", "M1 within 2 % of the lab wattmeter, or corrected")]

TPS = [("TP1", "Feeder bus: X2 L to X2 N (after R1/R2 and M1)"), ("TP2", "Critical load: L8 holder L to N (lab UPS supply)"),
       ("TP3", "S1 L to N, after R3 (40 W battery stand-in lamp)")]

VIDEO = ["Panel walk-around, plug out: label every part, show the red lab-UPS box.",
         "RCCB test button trips Q1; E-stop drops every relay.",
         "Calibration: each lamp lights with its own relay, M1 rises.",
         "Baseline evening: the overload trips the emulated breaker (dashboard + panel in one shot).",
         "GridSetu evening: no trip, groups rotate, L8 stays on, B1 override honoured.",
         "Attack at 100 s: seven forged or replayed commands, all rejected in the log.",
         "Fail-safe: stop the controller, relays return to safe state within 5 s.",
         "Grid loss: R1+R2 open, scope shows TP2 carried and TP1/TP3 dead."]

PZEM_SKETCH = """// Set ONE PZEM's address. Only this meter on the ESP32; its mains screws on the lab test lead.
// Wiring (ESP32-S3): PZEM 5V->3V3, GND->G, PZEM TX->GPIO 40, PZEM RX->GPIO 41 (no diode needed for one meter).
#include <PZEM004Tv30.h>
#define NEW_ADDR 0x01   // 0x01 for M1, 0x02 for M2, 0x03 for M3
PZEM004Tv30 pzem(Serial2, 40, 41);   // RX pin, TX pin; talks to any single meter (general address)
void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println(pzem.setAddress(NEW_ADDR) ? "Address set" : "FAILED: check mains on the meter and TX/RX");
}
void loop() {
  Serial.print("Address 0x"); Serial.print(pzem.readAddress(), HEX);
  Serial.print("  V = "); Serial.println(pzem.voltage());
  delay(2000);
}"""

FW = [("Arduino IDE 2: File → Preferences → Additional boards URL", "https://espressif.github.io/arduino-esp32/package_esp32_index.json"),
      ("Boards Manager: install", "esp32 by Espressif Systems"),
      ("Library Manager: install", "PubSubClient (Nick O'Leary) · ArduinoJson 7.x (Benoit Blanchon) · PZEM004Tv30 (Jakub Mandula)"),
      ("Sketch folder", "hardware/firmware/gridsetu_edge/ — copy secrets.example.h to secrets.h in the same folder and fill it in"),
      ("Board / port", "ESP32S3 Dev Module · plug into the socket marked UART (or COM). Using the one marked USB instead? Set Tools → USB CDC On Boot: Enabled, or the serial monitor stays blank."),
      ("If upload says \"Failed to connect\"", "Hold the BOOT button until \"Connecting…\" moves on. No port at all: install the CH343 / CP210x USB driver, or try the other USB socket and another cable."),
      ("Check", "Serial monitor at 115200 prints: GridSetu edge ready")]

PARTS = M.parts if hasattr(M, "parts") else []


def cb(i, label=""):
    return f'<input type="checkbox" id="{E(i)}" aria-label="{E(label or i)}">'


def copybox(text, cid):
    return (f'<div class="code"><button class="cp" data-c="{cid}">Copy</button>'
            f'<pre id="{cid}">{E(text)}</pre></div>')


out = []
o = out.append
o(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>GridSetu bench build day</title>
<meta name="claude:search" content="A one-day build sheet for a 1:1000 scale electrical feeder test bench with an ESP32, an 8-channel relay board, three PZEM meters, lamps and a lab UPS socket. Nine wiring modules, each with a drawing of only its wires, a two-tick wire list, a meter test and fixes if the test fails. Also a team timeline, parts list, pin map, firmware setup, dead checks, power-on and run commands. Looks like a workshop checklist beside circuit drawings.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;800&family=Inter:wght@400;500;600&display=swap">
<style>
:root{{color-scheme:light dark;--bg:light-dark(#fbfaf6,#0f1424);--ink:light-dark(#151a2b,#e8e9f0);--mut:light-dark(#545b70,#a4a9bd);--ind:light-dark(#1d2f6f,#2c3f80);--mad:light-dark(#b8322a,#ef6b5f);--line:light-dark(#dcdcd2,#2b3350);--card:light-dark(#ffffff,#161c31);--ok:light-dark(#1f7a4d,#5fc48f)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}}
h1,h2,h3{{font-family:Archivo,Inter,sans-serif;line-height:1.1;text-wrap:balance;margin:0 0 .5em}}h1{{font-size:clamp(30px,4.4vw,46px)}}h2{{font-size:clamp(24px,3.2vw,34px)}}h3{{font-size:19px;margin-top:14px}}
p,li{{max-width:76ch}}li{{margin-bottom:5px}}a{{color:var(--mad)}}
.band{{padding:clamp(26px,4vw,54px) max(5vw,16px)}}.wrap{{max-width:1240px;margin:0 auto}}.alt{{background:color-mix(in srgb,var(--ind) 6%,var(--bg))}}
table{{border-collapse:collapse;width:100%;font-size:14.5px;margin:10px 0}}th,td{{text-align:left;vertical-align:top;padding:6px 8px;border-bottom:1px solid var(--line)}}th{{font-weight:600;background:color-mix(in srgb,var(--ind) 8%,transparent)}}
input[type=checkbox]{{width:22px;height:22px;accent-color:var(--ok);margin:0 2px;cursor:pointer}}tr.done td{{color:var(--mut)}}tr.done td.t{{text-decoration:line-through}}
.tst{{border-left:4px solid var(--ok);padding:8px 12px;background:color-mix(in srgb,var(--ok) 9%,transparent);margin:12px 0}}
.warn{{border-left:4px solid var(--mad);padding:8px 12px;background:color-mix(in srgb,var(--mad) 9%,transparent);margin:12px 0}}
.note{{font-size:14px;color:var(--mut)}}button{{font:500 15px Inter,sans-serif;min-height:44px;padding:8px 14px;border-radius:6px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer}}button:focus-visible,input:focus-visible{{outline:3px solid var(--mad);outline-offset:2px}}
.fig{{background:#fff;border-radius:8px;padding:8px;border:1px solid var(--line)}}.fig svg{{width:100%;height:auto;display:block}}
.cl{{list-style:none;padding:0;margin:8px 0}}.cl li{{display:flex;gap:10px;align-items:flex-start;padding:6px 0;border-bottom:1px solid var(--line)}}.cl li.done span{{color:var(--mut);text-decoration:line-through}}
@media (prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important;transition:none!important}}}}
@media(max-width:600px){{table{{font-size:13px}}.stack thead{{display:none}}.stack tr{{display:grid;padding-block:8px;border-bottom:1px solid var(--line)}}.stack td{{display:flow-root;border:0;padding:2px 0;padding-inline-start:6.5em}}.stack td::before{{content:attr(data-l);float:inline-start;width:6em;margin-inline-start:-6.5em;font-weight:600;color:var(--mut)}}.stack td:empty{{display:none}}}}
html{{scroll-padding-top:110px}}
.code{{position:relative;margin:8px 0}}.code pre{{background:color-mix(in srgb,var(--ind) 8%,var(--card));border:1px solid var(--line);border-radius:6px;padding:12px;padding-right:90px;font-size:13.5px;overflow-x:auto;margin:0;white-space:pre}}.cp{{position:absolute;top:6px;right:6px;min-height:36px;padding:4px 12px}}code{{overflow-wrap:anywhere}}
</style>
<script>new MutationObserver(()=>{{for(const c of document.querySelectorAll('.stack td:not([data-l])')){{let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}}}).observe(document,{{childList:true,subtree:true}})</script>
</head><body>
""")

o("<style>" + X.CSS + "</style>")
# ---------- header + day plan (the picture) ----------
o("""<style>
.top{display:grid;grid-template-columns:minmax(0,.9fr) minmax(0,1.1fr);gap:28px;align-items:start}@media(max-width:900px){.top{grid-template-columns:minmax(0,1fr)}}
.rules{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:12px;margin:16px 0}.rule{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px;font-size:15px}.rule b{display:block;font-family:Archivo,sans-serif;font-size:16px;margin-bottom:3px}
.day{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}.hrs{display:grid;grid-template-columns:repeat(12,1fr);font-size:12px;color:var(--mut);margin:0 0 6px 92px}
.row{display:grid;grid-template-columns:86px minmax(0,1fr);gap:6px;align-items:center;margin:5px 0}.who{font-weight:600;font-size:13px}.trk{position:relative;height:34px;background:color-mix(in srgb,var(--ind) 5%,transparent);border-radius:5px}
.bar{position:absolute;top:2px;bottom:2px;border-radius:4px;color:#fff;font-size:12px;line-height:1.15;padding:3px 6px;overflow:hidden}.bA{background:#1d2f6f}.bB{background:#8a4b17}.bC{background:#1f5fbf}.bAll{background:#1f7a4d}
</style>
<header class="band"><div class="wrap top"><div>
<h1>Build the GridSetu bench in one day</h1>
<p>Nine modules. Each one shows <b>only its own wires</b> as a drawing, then the same wires as a tick list, then a meter test, then what to do if the test fails. Tick <b>Fitted</b> when you land a wire and let a second person tick <b>Checked</b> after following it by hand. Your ticks stay in this browser.</p>
<div class="rules">
<div class="rule"><b>1 · Do the prep the day before</b>The day only works if parts, PZEM addresses, firmware and laptop are ready (list below).</div>
<div class="rule"><b>2 · Three people, three tracks</b>A: low voltage. B and C: mains, plug out of the wall. Join up after lunch.</div>
<div class="rule"><b>3 · Never skip a test</b>Each module's test takes two minutes. A missed fault costs an hour after power-on.</div>
<div class="rule"><b>4 · Names, not positions</b>Land each wire on the pin or screw name printed in the table. Every number is on a ferrule marker at both ends.</div>
</div>
<div class="warn"><b>Mains.</b> Supervisor present for any 230 V work. Plug out of the wall while wiring. The lab UPS supply stays live when the panel is off: switch the lab UPS socket off and pull P2 before touching X4, M2 or L8. <a href="#safety">Isolation steps</a>.</div>
""" + X.stats_html(M.summary, VE, VM) + """
</div>
<div class="day"><h3 style="margin-top:0">The day, 09:00 to 21:00</h3><div class="hrs">""" + "".join(f"<span>{9+i}</span>" for i in range(12)) + "</div>")
for who in ["A", "B", "C", "All"]:
    bars = "".join(f'<div class="bar b{who}" style="left:{s/12*100:.2f}%;width:{(e-s)/12*100:.2f}%" title="{E(l)}">{E(sh)}</div>'
                   for w, sh, l, s, e in PLAN if w == who)
    o(f'<div class="row"><span class="who">{"Person " + who if who != "All" else "Everyone"}</span><div class="trk">{bars}</div></div>')
hm = lambda h: f"{9+int(h):02d}:{int(round((h%1)*60)):02d}"
o('<table class="stack" style="font-size:14px"><thead><tr><th>Time</th><th>Who</th><th>What</th></tr></thead><tbody>' + "".join(
    f'<tr><td style="white-space:nowrap">{hm(s)}–{hm(e)}</td><td>{"Everyone" if w=="All" else w}</td><td>{E(l)}</td></tr>' for w, sh, l, s, e in sorted(PLAN, key=lambda p: (p[3], p[0]))) + '</tbody></table>')
o(f"""<p class="note" style="margin-bottom:0">Person A: modules 1–3 ({COUNT['1']+COUNT['2']+COUNT['3']} jumper wires). Person B: modules 4, 5, 8 ({COUNT['4']+COUNT['5']+COUNT['8']} mains wires). Person C: modules 6, 7, 9 ({COUNT['6']+COUNT['7']+COUNT['9']} mains wires). With two people, B does all of modules 4–9 and the runs move to about 22:00.</p>
<div id="prog" style="margin-top:12px;font-weight:600"></div><div style="height:10px;background:var(--line);border-radius:5px;overflow:hidden;margin-top:6px"><div id="pbar" style="height:100%;width:0;background:var(--ok)"></div></div>
</div></div></header>""")

# nav
navs = [("tiers", "Tier 1 / 2"), ("safety", "Safety"), ("prep", "Prep"), ("parts", "Parts"), ("layout", "Layout"), ("know", "Know parts"), ("wire", "Good wire"), ("meter", "Meter"), ("pins", "ESP32 pins"), ("b6", "Check B6"), ("sheet", "Whole bench")] + [(f"m{m[0]}", f"Module {m[0]}") for m in MODS] + \
       [("dead", "Dead checks"), ("power", "Power-on"), ("fw", "Firmware"), ("runs", "Runs"), ("film", "Film"), ("words", "Words"), ("valid", "Validation")]
o('<style>.nav{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line);display:flex;gap:14px;padding:10px max(5vw,16px);overflow-x:auto;font-size:14px;font-weight:500;white-space:nowrap;align-items:center}.nav a{color:var(--ink);text-decoration:none;flex:none}.nav .pc{margin-left:auto;color:var(--ok);font-weight:700;flex:none}</style>')
o('<nav class="nav">' + "".join(f'<a href="#{i}">{E(t)}</a>' for i, t in navs) + '<span class="pc" id="navp"></span></nav>')

o(X.tiers_html(cb, copybox))
o(X.safety_html(cb))
# prep
o('<section class="band alt" id="prep"><div class="wrap"><h2>The day before: get these done</h2><p>Each of these takes long or needs someone else. Done the day before, they cannot hold up the build.</p><ul class="cl">')
o("".join(f'<li>{cb(f"pre-{i}", t)}<span>{E(t)}</span></li>' for i, t in enumerate(PREP)))
o('</ul><h3>Set each PZEM\'s address (one meter at a time)</h3><p>Upload this sketch with <b>NEW_ADDR</b> set, watch the serial monitor print the new address, then change NEW_ADDR and repeat for the next meter. A PZEM only answers with 230 V on its voltage screws, so its mains side goes on the lab\'s protected test lead, with the supervisor.</p>')
o(copybox(PZEM_SKETCH, "c-pzem"))
o('</div></section>')

# parts
o('<section class="band" id="parts"><div class="wrap"><h2>Parts on the bench</h2><p class="note">Tools: multimeter, screwdrivers, wire stripper, ferrule crimper, soldering iron (for X5).</p>')
o('<table class="stack"><thead><tr><th>✓</th><th>Ref</th><th>Part</th><th>Qty</th></tr></thead><tbody>')
o("".join(f'<tr><td>{cb(f"part-{i}", r)}</td><td><b>{E(r)}</b></td><td class="t">{E(p)}</td><td>{q}</td></tr>' for i, (r, p, q) in enumerate(PARTS)))
o('</tbody></table><div class="warn">PZEM-004T v3.0 <b>100 A version with its CT ring</b>, as you have. Relay board <b>with a JD-VCC jumper</b>. Lamps <b>incandescent or halogen</b>, not LED.</div></div></section>')

o(X.layout_html(cb)); o(X.parts_id_html()); o(X.wire_html()); o(X.meter_html())
# pins
def other(i):
    w = next(w for w in WK if w["id"] == i)
    return w["to"] if w["a"].startswith("U1.") else w["from"]
o('<section class="band alt" id="pins"><div class="wrap"><h2>ESP32 pin map</h2><p>ESP32-S3 DevKitC-1 seen from the component side, USB sockets at the bottom. Orange pins get a wire; leave all others empty. <b>Go by the names printed on your board</b>: some boards lay the pins out differently.</p>')
o('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:22px;align-items:start">')
o(f'<div class="fig">{M.pin_fig.svg()}</div>')
o('<table class="stack"><thead><tr><th>Pin</th><th>Wire</th><th>Goes to</th></tr></thead><tbody>')
o("".join(f'<tr><td><b>{E(M.pin_label(p))}</b></td><td><b>{i}</b></td><td>{E(other(i))}</td></tr>'
          for p, i in sorted(M.pin_use.items(), key=lambda kv: kv[1])))
o('</tbody></table></div></div></section>')

o(X.sheet_html((HERE / "wiring_sheet.svg").read_text().split("?>", 1)[-1]))
# B6
o("""<section class="band" id="b6"><div class="wrap"><h2>Check B6: get each PZEM (100 A, CT ring) ready</h2>
<p>Your meters measure current with the black <b>CT ring</b> around one live wire, so no load current flows through the meter board. Do this on all three, unpowered, before modules 5, 7 and 8.</p>
<ol><li>The ring's red and black leads sit in the two CT screws (usually the left pair). Check both are tight. Never cut, lengthen or unplug them while mains is on.</li>
<li>Find the two <b>voltage</b> screws from the board's print (often AC, L and N). Mark them V·L and V·N with tape.</li>
<li>Thread the meter's live wire through the ring <b>once</b>: W14 for M1, W28 for M3, U03 for M2. Only that live wire, never N: with both inside, the meter reads zero.</li>
<li>Cable-tie the ring to the board next to its meter.</li></ol>
<table class="stack"><thead><tr><th>Meter</th><th>Live wire through its ring</th><th>Voltage wires</th><th>Ready</th></tr></thead><tbody>""")
for m, ring, volt in (("M1 · 0x01 feeder", "W14: relay R1 NO → X2 L1", "W16 (N), W17 (L) · module 5"),
                      ("M3 · 0x03 groups", "W28: X2 L7 → X3 L1", "W29 (N), W30 (L) · module 7"),
                      ("M2 · 0x02 critical", "U03: X4 L1 → L8 holder L", "U05 (N), U06 (L) · module 8")):
    k = m[:2]
    o(f'<tr><td><b>{m}</b></td><td>{E(ring)}</td><td>{E(volt)}</td><td>{cb(f"b6-{k}-s", k+" CT leads tight")} leads {cb(f"b6-{k}-j", k+" V screws marked")} V·L/V·N</td></tr>')
o("</tbody></table><p class=\"note\">The ring's direction does not matter: this meter reports power without a sign. The smallest current it reads is about 0.02 A; a 25 W lamp draws about 0.11 A.</p></div></section>")

# modules
o("""<style>.stp{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr);gap:22px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin:18px 0}
@media(max-width:1000px){.stp{grid-template-columns:minmax(0,1fr)}}.n{display:inline-block;background:var(--mad);color:#fff;border-radius:6px;padding:0 8px;margin-right:6px}
.meta{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 10px}.meta span{font-size:13px;font-weight:600;padding:3px 9px;border-radius:12px;background:color-mix(in srgb,var(--ind) 10%,transparent)}
.wid{font-weight:800;font-family:Archivo,sans-serif;white-space:nowrap}.sw{display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:-1px;margin-right:5px;border:1px solid #0003}
.fix{margin:10px 0}.fix summary{cursor:pointer;font-weight:600;min-height:44px;display:flex;align-items:center}.fix dl{margin:4px 0 0}.fix dt{font-weight:600;margin-top:8px}.fix dd{margin:2px 0 0 0;color:var(--ink)}
.figs{grid-column:1/-1;display:grid;grid-template-columns:minmax(0,1fr);gap:16px}.figs .fig{max-width:1150px;width:100%;margin:0 auto}
@media(max-width:700px){.fig{overflow-x:auto}.fig svg{min-width:640px}}
.cond{font-size:13px;color:var(--mad);font-weight:600}.tick{white-space:nowrap}</style>""")
for idx, (mid, title, when, before, test) in enumerate(MODS):
    lv = mid in "123"
    o(f'<section class="band {"alt" if idx % 2 else ""}" id="m{mid}"><div class="wrap">')
    o(f'<h2><span class="n">{mid}</span>{E(title)}</h2>')
    o(f'<div class="meta"><span class="tier {"t1" if lv else "t2"}">{"Tier 1" if lv else "Tier 2"}</span><span>Person {WHO[mid]}</span><span>{COUNT[mid]} wires</span><span>about {TIME[mid]}</span><span>{"Low voltage, ESP32 on laptop USB" if lv else "Mains: plug OUT of the wall"}</span></div>')
    kinds = {}
    for w in WK:
        if w["module"] == mid:
            kinds[w["kind"]] = kinds.get(w["kind"], 0) + 1
    o('<div class="mat"><b>Get ready:</b>' + "".join(f'<span><span class="sw" style="background:{COL[k]}"></span>{n} × {E(WIRE_TXT[k])}</span>' for k, n in kinds.items())
      + ('<span>ferrules + markers</span><span>screwdriver, stripper, crimper</span>' if not lv else '<span>meter on DC V and continuity</span>') + '</div>')
    o('<div class="stp"><div class="figs">')
    if mid == "2":
        o(f'<div><h3 style="margin-top:0">First: build the X5 perfboard</h3><div class="fig">{X5FIG.svg()}</div></div><div><h3 style="margin-top:0">Then: the buttons</h3><div class="fig">{F[mid].svg()}</div></div>')
    else:
        o(f'<div class="fig">{F[mid].svg()}</div>')
    o('</div><div>')
    def web(b):
        return (b.replace(" (drawing below the table)", " (drawing above)").replace(" (page 4)", " (section above)")
                 .replace("on this manual", "on the printed manual"))
    if not lv:
        o(f'<div class="warn" style="margin-top:0"><ul class="cl" style="margin:0"><li style="border:0">{cb(f"iso-{mid}", "isolation done")}<span><b>Isolation done</b>: panel plug out, lab UPS socket off and P2 out, tested dead with the two-pole tester. <a href="#safety">The four steps</a>.</span></li></ul></div>')
    o('<h3 style="margin-top:0">Before you start</h3><ul>' + "".join(f"<li>{E(web(b))}</li>" for b in before) + "</ul>")
    TEST = ('<div class="tst"><b>Test before the next module</b><ul class="cl">' +
      "".join(f'<li>{cb(f"t-{mid}-{i}", t)}<span>{E(t)}</span></li>' for i, t in enumerate(test)) + '</ul></div>' +
      '<details class="fix"><summary>If the test fails</summary><dl>' + "".join(f"<dt>{E(a)}</dt><dd>{E(b)}</dd>" for a, b in FIX[mid]) + '</dl></details>')
    o('</div><div>')
    o('<p class="note" style="margin:0">First box: fitted. Second box: a second person followed the wire by hand.</p>')
    o('<table class="stack wl"><thead><tr><th>Done</th><th>Wire</th><th>From</th><th>To</th><th>Use</th></tr></thead><tbody>')
    for w in [w for w in WK if w["module"] == mid]:
        cond = f'<div class="cond">Thread it once through {w["ct"]}&#39;s CT ring.</div>' if w.get("ct") else ""
        o(f'<tr><td class="tick">{cb("w-"+w["id"]+"-f", w["id"]+" fitted")}{cb("w-"+w["id"]+"-c", w["id"]+" checked")}</td>'
          f'<td class="wid" style="color:{COL[w["kind"]]}">{w["id"]}</td><td class="t">{E(w["from"])}</td><td class="t">{E(w["to"])}</td>'
          f'<td><span class="sw" style="background:{COL[w["kind"]]}"></span>{E(WIRE_TXT[w["kind"]])}{cond}</td></tr>')
    o('</tbody></table>')
    o('</div><div style="grid-column:1/-1">' + TEST +
      f'<ul class="cl"><li>{cb(f"photo-{mid}", "photo saved")}<span>Photo of this module with the wire markers readable, saved as module{mid}.jpg (evidence for the report).</span></li></ul>' +
      ('<div class="warn" style="margin-top:14px"><b>Tier 1 finish line.</b> Modules 1–3 done: go to <a href="#tier1done">Tier 1 is done when</a> and run those checks before starting any mains work.</div>' if mid == "3" else "") +
      '</div></div></div></section>')

# dead checks
o('<section class="band" id="dead"><div class="wrap"><h2>Dead checks, with the supervisor</h2><p>Plug OUT, F1 and Q1 ON, E-stop released, lamps OUT, lab UPS socket off and P2 out.</p>')
o('<table class="stack"><thead><tr><th>✓</th><th>#</th><th>Measure</th><th>Expect</th></tr></thead><tbody>')
o("".join(f'<tr><td>{cb(f"dead-{i}", m)}</td><td>{i+1}</td><td class="t">{E(m)}</td><td><b>{E(x)}</b></td></tr>' for i, (m, x) in enumerate(DEAD)))
o('</tbody></table><div class="warn">Any reading that does not match: do not plug in. Find the module from the wire numbers and run its test again.</div></div></section>')

# power
o('<section class="band alt" id="power"><div class="wrap"><h2>First power-on, one step at a time</h2><ul class="cl">')
o("".join(f'<li>{cb(f"pw-{i}", t)}<span><b>{i+1}.</b> {E(t)}</span></li>' for i, t in enumerate(POWER)))
o('</ul></div></section>')

# firmware
o('<section class="band" id="fw"><div class="wrap"><h2>Firmware and laptop</h2><p>Done once the day before (see Prep). Here for reference if you need to flash again.</p>')
o('<table class="stack"><thead><tr><th>Step</th><th>What</th></tr></thead><tbody>' +
  "".join(f'<tr><td><b>{E(a)}</b></td><td><code>{E(b)}</code></td></tr>' for a, b in FW) + '</tbody></table>')
o(copybox("pip install -e .\npython -m gridsetu.bench.keys            # writes .env, prints the 2 key lines for secrets.h\npython -m gridsetu.bench.run --device fake --fast   # rehearsal, no mains, seconds", "c-lap"))
o('<p class="note">secrets.h holds WIFI_SSID, WIFI_PASS, MQTT_HOST (the laptop\'s IP on the lab network), MQTT_PORT 1883 and the two keys. It is git-ignored: never commit it.</p></div></section>')

# runs
o('<section class="band alt" id="runs"><div class="wrap"><h2>The runs</h2><p>Repeat baseline, GridSetu, fail-safe and grid loss three times; report the median and spread, not the best run. Label every number <b>MEASURED, BENCH SCALE 1:1000</b>.</p>')
for i, (t, c) in enumerate(RUNS):
    o(f'<div style="display:flex;gap:10px;align-items:flex-start;margin-top:12px">{cb(f"run-{i}", t)}<div style="flex:1"><b>{E(t)}</b>{copybox(c, f"c-run{i}")}</div></div>')
o('<h3>Scope points (isolated or differential probes only)</h3><table class="stack"><thead><tr><th>Point</th><th>Where</th></tr></thead><tbody>' +
  "".join(f'<tr><td><b>{a}</b></td><td>{E(b)}</td></tr>' for a, b in TPS) + '</tbody></table>')
o('<h3>Pass criteria</h3><table class="stack"><thead><tr><th></th><th>Check</th><th>Pass if</th></tr></thead><tbody>' +
  "".join(f'<tr><td><b>{a}</b></td><td>{E(b)}</td><td>{E(c)}</td></tr>' for a, b, c in PASS) + '</tbody></table>')
o('<p class="note">H4 and H9 are read from the scope and the lab wattmeter and written into the results by hand. The ADMS is a mock; solar and the battery state of charge are emulated.</p></div></section>')

# film
o('<section class="band" id="film"><div class="wrap"><h2>What to film</h2><p>Phone on a stand, panel and laptop dashboard in the same shot where you can.</p><ul class="cl">')
o("".join(f'<li>{cb(f"film-{i}", t)}<span><b>Clip {i+1}.</b> {E(t)}</span></li>' for i, t in enumerate(VIDEO)))
o('</ul></div></section>')

o(X.gloss_html())
o(X.validation_html(M.summary, VE, VM))
# script
o("""<script>{
const K='gridsetu-build-day-v1';let st={};try{st=JSON.parse(localStorage.getItem(K)||'{}')}catch(e){}
const boxes=[...document.querySelectorAll('input[type=checkbox]')];
const mark=b=>{const r=b.closest('tr,li');if(!r)return;const all=[...r.querySelectorAll('input[type=checkbox]')];r.classList.toggle('done',all.every(x=>x.checked))};
const prog=()=>{const n=boxes.filter(b=>b.checked).length,t=boxes.length,p=Math.round(n/t*100);document.getElementById('prog').textContent=n+' of '+t+' ticks done';document.getElementById('pbar').style.width=p+'%';document.getElementById('navp').textContent=p+'%'};
boxes.forEach(b=>{if(st[b.id])b.checked=true;mark(b);b.addEventListener('change',()=>{st[b.id]=b.checked;try{localStorage.setItem(K,JSON.stringify(st))}catch(e){}mark(b);prog()})});prog();
document.getElementById('reset').addEventListener('click',()=>{const m=document.getElementById('rs');if(m.dataset.ok!=='1'){m.dataset.ok='1';m.textContent='Click again to clear every tick.';return}st={};try{localStorage.removeItem(K)}catch(e){}boxes.forEach(b=>{b.checked=false;mark(b)});prog();m.dataset.ok='';m.textContent='Cleared.'});
document.querySelectorAll('.zbar button').forEach(b=>b.addEventListener('click',()=>{const z=+b.dataset.z;document.getElementById('zin').style.width=(z*100)+'%'}));
document.querySelectorAll('.cp').forEach(b=>b.addEventListener('click',async()=>{const t=document.getElementById(b.dataset.c).textContent;try{await navigator.clipboard.writeText(t);b.textContent='Copied'}catch(e){b.textContent='Select and copy'}setTimeout(()=>b.textContent='Copy',1500)}));
}</script>
</body></html>""")

(HERE / "build_day.html").write_text("".join(out))
n_boxes = "".join(out).count('type="checkbox"')
print("build_day.html written,", n_boxes, "checkboxes")
