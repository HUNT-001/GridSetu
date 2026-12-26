"""'Start here' page: the order to begin in, component by component. For each part: what it is, how
to check it on the table before it goes on the board (meter readings), how to prepare it, where it
goes and which module wires it. Writes start_here.html (opens alongside build_day.html)."""
import html, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import manual as M      # noqa: E402  (validates the wiring; exits on any error)
import site_extra as X  # noqa: E402

E = html.escape
svg, t, r, screw = X.svg, X.t, X.r, X.screw


def esp_svg():
    b = r(120, 10, 140, 300, "#111827", rx=8) + r(150, 18, 80, 46, "#6b7280") + t(190, 46, "ESP32-S3", 11, True, "middle", "#fff")
    for i in range(22):
        y = 74 + i * 9.4
        b += f'<circle cx="128" cy="{y:.1f}" r="2.8" fill="#ffcf5c"/><circle cx="252" cy="{y:.1f}" r="2.8" fill="#ffcf5c"/>'
    b += r(140, 292, 30, 18, "#9ca3af", rx=3) + r(210, 292, 30, 18, "#9ca3af", rx=3)
    b += t(155, 328, "UART", 10.5, True, "middle") + t(225, 328, "USB", 10.5, True, "middle")
    b += f'<circle cx="190" cy="270" r="6" fill="#f472b6" stroke="#fff"/>' + t(270, 274, "RGB LED", 10, False, "start")
    b += r(140, 250, 24, 12, "#e5e7eb", "#555", 2) + t(152, 246, "RST", 9, True, "middle") + r(216, 250, 24, 12, "#e5e7eb", "#555", 2) + t(228, 246, "BOOT", 9, True, "middle")
    b += t(110, 78, "3V3", 9.5, True, "end") + t(110, 271, "5V · G", 9.5, True, "end") + t(270, 78, "G", 9.5, True, "start")
    return svg(380, 340, b, "ESP32-S3 DevKitC-1: module at the top, 22 pins each side, RST and BOOT buttons, RGB LED, two USB sockets UART and USB at the bottom")


def g1_svg():
    b = r(20, 40, 110, 90, "#f4f4f4", "#555", 10) + t(75, 92, "5 V adapter", 12, True, "middle")
    b += '<path d="M130 85 C 190 85, 190 60, 240 60" stroke="#222" stroke-width="5" fill="none"/>'
    b += '<path d="M130 92 C 190 92, 190 118, 240 118" stroke="#222" stroke-width="5" fill="none" stroke-dasharray="10 4"/>'
    b += t(250, 64, "lead A", 11, True) + t(250, 122, "lead B (striped or printed)", 11, True)
    b += t(170, 160, "Meter DC V: red on A, black on B. Positive reading → A is +5 V", 10.5, False, "middle")
    return svg(400, 175, b, "5 V adapter with two bare leads; find plus with the meter")


def diode_svg():
    b = '<line x1="20" y1="50" x2="90" y2="50" stroke="#9aa3ad" stroke-width="4"/><line x1="190" y1="50" x2="260" y2="50" stroke="#9aa3ad" stroke-width="4"/>'
    b += r(90, 32, 100, 36, "#222", rx=6) + r(165, 32, 14, 36, "#d9d9d9", "#999", 2)
    b += t(55, 30, "anode", 11, True, "middle") + t(225, 30, "cathode (band)", 11, True, "middle")
    b += t(140, 95, "Band faces the terminal that goes to the PZEM TX pin", 10.5, False, "middle")
    return svg(280, 110, b, "Schottky diode: band marks the cathode")


def res_svg():
    b = '<line x1="20" y1="45" x2="80" y2="45" stroke="#9aa3ad" stroke-width="4"/><line x1="200" y1="45" x2="260" y2="45" stroke="#9aa3ad" stroke-width="4"/>'
    b += r(80, 25, 120, 40, "#e9d7b0", "#8a6d3b", 12)
    for i, c in enumerate(["#e3c000", "#7b2fbf", "#d32f2f", "#c9a227"]):
        b += f'<rect x="{100 + i * 22 + (12 if i == 3 else 0)}" y="25" width="10" height="40" fill="{c}"/>'
    b += t(140, 90, "yellow · violet · red · gold = 4.7 kΩ ± 5 %", 11, True, "middle")
    return svg(280, 104, b, "4.7 kilo-ohm resistor colour bands")


def btn_svg():
    b = r(40, 30, 80, 80, "#e5e7eb", "#555", 8) + f'<circle cx="80" cy="70" r="24" fill="#2e8b3d" stroke="#1b1f23" stroke-width="2"/>'
    b += '<line x1="60" y1="110" x2="60" y2="140" stroke="#9aa3ad" stroke-width="4"/><line x1="100" y1="110" x2="100" y2="140" stroke="#9aa3ad" stroke-width="4"/>'
    b += t(60, 156, "1", 11, True, "middle") + t(100, 156, "2", 11, True, "middle")
    b += t(150, 60, "Normally open:", 11, True) + t(150, 78, "1–2 beep only while pressed", 11) + t(150, 96, "(4-leg buttons: find the pair", 10.5) + t(150, 112, "that does this, use those two)", 10.5)
    return svg(340, 165, b, "Push button: legs 1 and 2 connect only while pressed")


def lamp_svg():
    b = '<path d="M60 20 C 10 20, 10 90, 45 110 L 75 110 C 110 90, 110 20, 60 20 Z" fill="#fff8d6" stroke="#8a6d00" stroke-width="2"/>'
    b += r(45, 110, 30, 30, "#c8ccd2", "#666", 3) + '<path d="M50 70 Q 60 50 70 70" stroke="#8a6d00" stroke-width="2" fill="none"/>'
    rows = [("100 W", "about 35–60 Ω"), ("60 W", "about 60–100 Ω"), ("40 W", "about 90–140 Ω"), ("25 W", "about 150–220 Ω")]
    b += t(140, 30, "Cold resistance, base contact to thread", 11, True)
    for i, (w, o) in enumerate(rows):
        b += t(140, 54 + i * 20, w, 11, True) + t(200, 54 + i * 20, o, 11)
    b += t(140, 140, "OL = broken filament. Halogen reads similar.", 10.5)
    return svg(420, 155, b, "Incandescent lamp and its approximate cold resistance by wattage")


def ups_svg():
    b = r(30, 20, 120, 120, "#fdf3f2", "#b42318", 8) + t(90, 46, "Lab UPS socket", 11.5, True, "middle", "#b42318")
    b += f'<circle cx="90" cy="82" r="6" fill="#333"/><circle cx="72" cy="112" r="5" fill="#333"/><circle cx="108" cy="112" r="5" fill="#333"/>'
    b += r(160, 30, 22, 36, "#fff", "#555", 3) + t(171, 82, "switch", 10, False, "middle")
    b += t(200, 50, "P2: Indian 6 A", 11.5, True) + t(200, 68, "3-pin plug", 11.5, True)
    b += t(200, 98, "Switch OFF + P2 out", 11, False) + t(200, 114, "= isolated", 11, False)
    return svg(330, 160, b, "Lab UPS socket with its plate switch; P2 is an Indian 6 A 3-pin plug")


def tester_svg():
    b = r(30, 20, 140, 110, "#ffe9a8", "#8a6d00", 12) + t(100, 50, "socket tester", 12, True, "middle")
    for i, c in enumerate(["#22c55e", "#22c55e", "#ef4444"]):
        b += f'<circle cx="{65 + i * 35}" cy="85" r="10" fill="{c}" stroke="#333"/>'
    b += t(190, 60, "Plug into the lab socket.", 11, True) + t(190, 80, "Compare the lights with the", 11) + t(190, 98, "chart printed on the tester.", 11) + t(190, 118, "Only 'correct' = use that socket.", 11, True)
    return svg(400, 140, b, "Plug-in socket tester with three lights")


PREFIX = {"esp": ["U1"], "g1": ["G1"], "relay": ["K1"], "pzem": ["M1", "M2", "M3"], "btn": ["B1", "B2", "B3"],
          "x5": ["X5"], "mcb": ["F1", "Q1"], "estop": ["S0"], "din": ["X1", "X0", "X2", "X3", "X4", "PE", "DIN"],
          "lamps": ["L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8"], "sock": ["S1", "S4", "CORD", "P2"]}


def conn_table(key):
    pre = PREFIX.get(key)
    if not pre:
        return ""
    rows = []
    for p in pre:
        for w in M.WK:
            for end, here, there in (("a", "from", "to"), ("b", "to", "from")):
                if w[end].split(".")[0] == p:
                    rows.append((p, w[end], w["id"], w[here], w[there], w["kind"], w["module"], w.get("ct")))
    rows.sort(key=lambda r: (pre.index(r[0]), r[1], r[2]))
    body = "".join(
        f'<tr><td class="t"><b>{E(h)}</b></td><td class="wid" style="color:{M.COL[k]}">{i}</td><td>{E(th)}</td>'
        f'<td><span class="sw" style="background:{M.COL[k]}"></span>{E(M.WIRE_TXT[k])}{(" · through " + ct + "&#39;s CT ring") if ct else ""}</td><td>Module {m}</td></tr>'
        for _, _, i, h, th, k, m, ct in rows)
    return (f'<details class="conn" open><summary>Connections on this part ({len(rows)} wire ends)</summary>'
            '<table class="stack"><thead><tr><th>This terminal</th><th>Wire</th><th>Goes to</th><th>Wire type</th><th>When</th></tr></thead>'
            f'<tbody>{body}</tbody></table></details>')


def ck(i, s):
    return f'<li><input type="checkbox" id="{E(i)}" aria-label="{E(s)}"><span>{s}</span></li>'


# (key, name, shop, picture, check list, prepare list, goes to, module)
C = [
 ("tester", "Socket tester", "Electrical", tester_svg, [
   "Plug it into the lab socket you plan to use. The lights must match <b>correct</b> on its chart.",
   "If it shows L–N reversed or no earth: pick another socket and tell the supervisor."],
  ["Write the good socket's location on the board in marker."], "Lab wall socket", "Power-on step 1"),
 ("esp", "ESP32-S3 DevKitC-1 (U1)", "Electronics", esp_svg, [
   "USB cable into the socket marked UART (or COM), other end into the laptop: the red power LED lights.",
   "Arduino IDE shows a new COM port (Tools → Port). None? Install the CH343 or CP210x driver, try the other USB socket and another cable (some are charge-only).",
   "Tools → Board: ESP32S3 Dev Module. Upload File → Examples → Basics → Blink: the RGB LED blinks. The board works."],
  ["Then upload the GridSetu firmware with secrets.h filled in (build-day page, Firmware). Serial monitor 115200 prints <b>GridSetu edge ready</b>.",
   "Fix it in the low-voltage zone with double-sided foam tape, USB socket reachable. Its pins stay free for the Dupont jumpers: never solder to them."], "Low-voltage zone", "Module 1"),
 ("g1", "5 V adapter (G1)", "Electronics", g1_svg, [
   "Plug into any socket. Meter on DC V 20: about 4.9–5.3 V between the leads.",
   "Note which lead gave a positive reading with the red probe: that is +5 V. Mark it with red tape."],
  ["Unplug. Cut one female–female Dupont jumper in half. Solder +5 V to one half and the other lead to the other half, cover each joint with heat-shrink or tape. These plug onto JD-VCC and the 3-pin GND (wires C12, C11)."], "Plugs into S4", "Module 1 (C11, C12)"),
 ("relay", "8-channel relay board (K1)", "Electronics", X.relay_svg, [
   "Leave the JD-VCC jumper ON for this one test. Jumpers: ESP32 VIN → VCC, ESP32 GND → GND, ESP32 on USB.",
   "Touch IN1 to GND with a jumper: relay 1 clicks and its LED lights. Repeat for IN2…IN8. All eight must click.",
   "Meter on continuity, relay off: COM–NC beeps, COM–NO silent. Hold IN to GND: COM–NO beeps. Mark NO on each relay with a dot."],
  ["Now pull the JD-VCC jumper off and tape it to the board. From here the coils run only from G1.",
   "Mount on four 10 mm standoffs."], "Middle of the board, header towards the ESP32", "Module 1, then 5–8"),
 ("pzem", "PZEM-004T 100 A meters with CT ring (M1, M2, M3)", "Electronics", X.pzem_svg, [
   "100 A version: the black CT ring's red and black leads sit in two of the four screws. Check both are tight.",
   "Check B6 (build-day page): find the two voltage screws from the board's print and mark them V·L and V·N. Later, thread exactly one live wire once through each ring (W14 for M1, W28 for M3, U03 for M2).",
   "Set addresses one at a time with the supervisor (Prep sketch): 0x01, 0x02, 0x03."],
  ["Label each with tape: M1 feeder 0x01, M2 critical 0x02, M3 groups 0x03. Mount on standoffs."], "M1 and M3 middle, M2 in the red box", "Modules 3, 5, 7, 8"),
 ("btn", "Push buttons (B1, B2, B3)", "Electronics", btn_svg, [
   "Continuity across the two legs: beeps only while pressed. Four-leg type: find the pair that does this."],
  ["Mark the two legs to use with a marker dot."], "Front edge of the low-voltage zone", "Module 2"),
 ("diode", "Schottky diodes (D1, D2, D3)", "Electronics", diode_svg, [
   "Meter on diode mode, red on the plain end, black on the band: about 0.15–0.45 V. Swap the probes: OL."],
  ["Solder onto X5 with the band towards each meter's TX terminal (build-day page, X5 drawing)."], "X5 perfboard", "Module 2 (X5 build)"),
 ("res", "Resistor 4.7 kΩ (RP)", "Electronics", res_svg, [
   "Meter on Ω (20 k range): 4.6–4.8 kΩ."], ["Solder onto X5 between the RX trace and the 3V3 trace."], "X5 perfboard", "Module 2 (X5 build)"),
 ("x5", "Meter-bus perfboard X5", "Electronics", lambda: M.X5FIG.svg(), [
   "After soldering, USB off, meter on Ω: RX trace to 3V3 trace reads 4.6–4.8 kΩ (the resistor).",
   "Diode mode on each diode, in place: 0.15–0.45 V towards the TX terminal, OL the other way.",
   "Continuity: every terminal reaches only its own trace; GND and BGND beep to each other."],
  ["Screw terminals in a row along one edge, labelled as in the drawing, so each jumper lands without crossing."], "Low-voltage zone, beside the ESP32", "Built in module 2, wired in modules 2–3"),
 ("sock", "Sockets S1, S4, supply cord and P2", "Electrical", None, [
   "Open each socket's back: find the L, N and E (earth) letters next to the screws.",
   "Supply cord and P2: brown = L, blue = N, green-yellow = earth. Check each core end to end with continuity to the plug pin."],
  ["Ferrules on the cord ends. Red sleeve on both P2 cores (lab UPS side)."], "Bottom row (sockets); cords at X1 and X4", "Modules 4, 7, 8, 9"),
 ("mcb", "MCB F1 and RCCB Q1", "Electrical", X.mcb_svg, [
   "Lever OFF: 1–2 and 3–4 read open. Lever ON: both under 1 Ω.",
   "RCCB: same test. Its T button only works with mains on (power-on step 2)."],
  ["Leave both OFF. Clip onto the DIN rail (about 10 cm, screwed to the board) with screws 1 and 3 on top. The rail is not earthed: tape its ends."], "DIN rail 1", "Module 4"),
 ("estop", "E-stop S0", "Electrical", X.misc_svg, [
   "Released: 11–12 beeps. Pressed (it stays down): open. Twist: it springs back and beeps again.",
   "If it beeps only when pressed, you have the NO block: use the other block or swap it."],
  ["Fit it in its plastic box at the top edge of the board."], "Top edge, next to DIN rail 1", "Module 4"),
 ("din", "DIN terminal blocks, link bars, end stops, earth bar", "Electrical", X.din_svg, [
   "Each block: upper and lower screw beep to each other, and not to the next block.",
   "After fitting a link bar: every position on it beeps to every other; nothing beeps across to the other bar."],
  ["Count the strips: X1 = 3 (L, N, PE), X0 = your 6-way barrier strip, X2 = 19, X3 = 5, X4 = 5 (4 + PE). End plate on the open side, end stop on both ends of each strip."], "DIN rails 1 and 2, X4 in the red box", "Modules 4–9"),
 ("lamps", "Lamps and holders (L1–L8 + the 40 W S1 lamp)", "Electrical", lamp_svg, [
   "Each lamp: reads a resistance in the range shown, never OL.",
   "Holders are plastic or Bakelite. Note which screw goes to the centre contact: that one takes L (brown)."],
  ["Lamps stay OUT of the holders until power-on step 6. Write the wattage on tape next to each holder."], "Bottom row; L8 in the red box", "Modules 6–8"),
 ("ups", "Lab UPS socket and P2", "In the lab", ups_svg, [
   "Find the lab socket on UPS backup and check it with the socket tester: correct wiring.",
   "Switch it off: the tester goes dark. P2 (Indian 6 A 3-pin) must fit it firmly."],
  ["Run P2 from that socket to X4 in the red box. The panel cord goes into a normal (non-UPS) socket."], "Wall, near the red box", "Module 8"),
 ("wire", "Wire, ferrules, markers", "Electrical", None, [
   "Read the print on the insulation: 1.0 mm² brown and blue, 1.5 mm² green-yellow.",
   "Try one practice ferrule: strip 8 mm, crimp, pull hard. It must not come off."],
  ["Write or print the 88 marker numbers before the day (C01–C34, W01–W42, U01–U06, E01–E04, E06, E07; there is no E05)."], "Everywhere", "Every module"),
]

ORDER = [
 ("Sort", "Put the parts in three trays: low voltage, mains, tools. Tick each item off the parts checklist.", "30 min"),
 ("Check every part", "Go through the cards below one by one, on the table, before anything goes on the board. A dead relay found now costs 5 minutes; found after wiring it costs an hour.", "90 min"),
 ("Laptop and ESP32", "Install Arduino IDE and the libraries, upload Blink, then the GridSetu firmware. Install the repo, mosquitto, make the keys, run the fake-device rehearsal.", "60 min"),
 ("Meter addresses", "With the supervisor: set M1 = 0x01, M2 = 0x02, M3 = 0x03, one at a time.", "30 min"),
 ("Mount", "Board layout from the build-day page: rails, terminal strips, link bars, standoffs, labels on every part.", "60 min"),
 ("Tier 1 wiring", "Modules 1, 2, 3 on the build-day page: relay board, X5 + buttons, meter bus. Test after each.", "2–3 h"),
 ("Tier 1 tests", "Fail-safe and signed-command runs with no mains. Film them.", "30 min"),
 ("Tier 2 wiring", "Modules 4–9 with the plug out, isolation tick at the start of each.", "4 h"),
 ("Dead checks, power-on, runs", "With the supervisor. Then calibrate and do the measured runs.", "half a day"),
]

out = []
o = out.append
o(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>GridSetu bench: start here</title>
<meta name="claude:search" content="Where to start building a 1:1000 scale electrical feeder test bench: nine steps from sorting the parts to the measured runs, then one card per component with a drawing, the meter checks to do on the table before mounting it, how to prepare it, where it goes on the board and which wiring module uses it. Looks like a workshop checklist with part drawings.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@600;800&family=Inter:wght@400;500;600&display=swap">
<style>
:root{{color-scheme:light dark;--bg:light-dark(#fbfaf6,#0f1424);--ink:light-dark(#151a2b,#e8e9f0);--mut:light-dark(#545b70,#a4a9bd);--ind:light-dark(#1d2f6f,#2c3f80);--mad:light-dark(#b8322a,#ef6b5f);--line:light-dark(#dcdcd2,#2b3350);--card:light-dark(#ffffff,#161c31);--ok:light-dark(#1f7a4d,#5fc48f)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}}
h1,h2,h3{{font-family:Archivo,Inter,sans-serif;line-height:1.1;text-wrap:balance;margin:0 0 .5em}}h1{{font-size:clamp(32px,4.6vw,50px)}}h2{{font-size:clamp(24px,3.2vw,34px)}}h3{{font-size:19px}}
p,li{{max-width:76ch}}a{{color:var(--mad)}}.band{{padding:clamp(26px,4vw,54px) max(5vw,16px)}}.wrap{{max-width:1240px;margin:0 auto}}.alt{{background:color-mix(in srgb,var(--ind) 6%,var(--bg))}}
.fig{{background:#fff;border-radius:8px;padding:10px;border:1px solid var(--line)}}.fig svg{{width:100%;height:auto;display:block}}
.cl{{list-style:none;padding:0;margin:8px 0}}.cl li{{display:flex;gap:10px;align-items:flex-start;padding:7px 0;border-bottom:1px solid var(--line)}}.cl li.done span{{color:var(--mut);text-decoration:line-through}}
input[type=checkbox]{{width:22px;height:22px;flex:none;accent-color:var(--ok);cursor:pointer;margin:1px 0 0}}input:focus-visible,a:focus-visible{{outline:3px solid var(--mad);outline-offset:2px}}
.note{{font-size:14px;color:var(--mut)}}.warn{{border-left:4px solid var(--mad);padding:8px 12px;background:color-mix(in srgb,var(--mad) 9%,transparent);margin:12px 0}}
@media (prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important;transition:none!important}}}}
html{{scroll-padding-top:64px}}
table{{border-collapse:collapse;width:100%;font-size:14.5px;margin:10px 0}}th,td{{text-align:left;vertical-align:top;padding:6px 8px;border-bottom:1px solid var(--line)}}th{{font-weight:600;background:color-mix(in srgb,var(--ind) 8%,transparent)}}
.wid{{font-weight:800;font-family:Archivo,sans-serif;white-space:nowrap}}.sw{{display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:-1px;margin-right:5px;border:1px solid #0003}}.cond{{font-size:13px;color:var(--mad);font-weight:600}}
.conn summary,.mod summary{{cursor:pointer;font-weight:700;min-height:44px;display:flex;align-items:center;font-family:Archivo,sans-serif}}
.mod{{border-top:2px solid var(--line);padding-top:16px;margin-top:18px}}.mn{{display:inline-block;background:var(--mad);color:#fff;border-radius:6px;padding:0 8px;margin-right:8px}}.mod .fig{{margin:10px 0}}
.tst{{border-left:4px solid var(--ok);padding:8px 12px;background:color-mix(in srgb,var(--ok) 9%,transparent);margin:12px 0}}
@media(max-width:600px){{table{{font-size:13px}}.stack thead{{display:none}}.stack tr{{display:grid;padding-block:8px;border-bottom:1px solid var(--line)}}.stack td{{display:flow-root;border:0;padding:2px 0;padding-inline-start:6.5em}}.stack td::before{{content:attr(data-l);float:inline-start;width:6em;margin-inline-start:-6.5em;font-weight:600;color:var(--mut)}}.stack td:empty{{display:none}}.mod .fig,.cc .fig{{overflow-x:auto}}.mod .fig svg{{min-width:640px}}}}
</style>
<script>new MutationObserver(()=>{{for(const c of document.querySelectorAll('.stack td:not([data-l])')){{let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}}}).observe(document,{{childList:true,subtree:true}})</script>
</head><body>
<style>
.hero{{display:grid;grid-template-columns:minmax(0,.85fr) minmax(0,1.15fr);gap:30px;align-items:start}}@media(max-width:900px){{.hero{{grid-template-columns:minmax(0,1fr)}}}}
.road{{counter-reset:s;display:grid;gap:8px}}.road a{{display:grid;grid-template-columns:44px minmax(0,1fr) auto;gap:12px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px;color:var(--ink);text-decoration:none}}
.road a:hover{{border-color:var(--ok)}}.road b{{font-family:Archivo,sans-serif;font-size:17px}}.road .k{{width:40px;height:40px;border-radius:50%;background:var(--ind);color:#fff;display:grid;place-items:center;font-family:Archivo,sans-serif;font-size:18px}}.road .k.t2{{background:#b8322a}}.road small{{color:var(--mut);font-size:13.5px;white-space:nowrap}}.road span{{display:block;color:var(--mut);font-size:14.5px}}
</style>
<header class="band"><div class="wrap hero"><div>
<h1>Start here: what to do first, part by part</h1>
<p>Before any wire goes on the board, every part gets checked on the table with the meter. Then the laptop, then the meter addresses, then mounting, then the wiring modules on the build-day page. Follow the nine steps in order.</p>
<div class="warn"><b>No mains until step 9.</b> Steps 1–8 are done with the panel plug out of the wall. The only exceptions are the socket tester (step 2) and setting the meter addresses (step 4), both with the supervisor.</div>
<p>Wiring detail is on the build-day page: <a href="GridSetu_build_day.html">GridSetu_build_day.html</a> (keep both files in the same folder).</p>
<div id="prog" style="font-weight:600;margin-top:10px"></div><div style="height:10px;background:var(--line);border-radius:5px;overflow:hidden;margin-top:6px"><div id="pbar" style="height:100%;width:0;background:var(--ok)"></div></div>
</div><nav class="road" aria-label="Nine steps">""")
for i, (a, b, tm) in enumerate(ORDER):
    href = "#check" if i == 1 else ("#order" if i != 0 else "#sort")
    o(f'<a href="{href if i < 2 else "#s" + str(i + 1)}"><span class="k{" t2" if i >= 7 else ""}">{i+1}</span><div><b>{E(a)}</b><span>{E(b)}</span></div><small>{E(tm)}</small></a>')
o('</nav></div></header>')

# sort
o('<section class="band alt" id="sort"><div class="wrap"><h2>1 · Sort the parts into three trays</h2><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:14px">')
trays = [("Low voltage tray", ["ESP32 + USB cable", "Relay board", "3 PZEM meters", "5 V adapter", "3 buttons", "3 diodes, 4.7 kΩ resistor", "Perfboard + screw terminals", "40 Dupont jumpers", "Standoffs, M3 screws, nuts"]),
         ("Mains tray", ["MCB, RCCB, E-stop + box", "36 grey + 2 PE DIN blocks, 7 link bars", "End plates, end stops, earth bar, DIN rail", "9 lamp holders (1 on a cord with a plug: the S1 lamp), 9 lamps", "2 sockets (S1, S4), 3 plugs (cord, P2, S1 lamp), 2 m cord", "Wire brown, blue, green-yellow", "Ferrules, markers, red sleeves, cable ties"]),
         ("Tools tray", ["Multimeter (with fresh battery)", "Socket tester, two-pole voltage tester", "Screwdrivers, stripper, ferrule crimper", "Soldering iron + solder", "Tape, labels, red tape, marker"])]
for k, (name, items) in enumerate(trays):
    o(f'<div style="background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px"><h3 style="margin-top:0">{E(name)}</h3><ul class="cl">' + "".join(ck(f"tray{k}-{j}", E(s)) for j, s in enumerate(items)) + '</ul></div>')
o('</div></div></section>')

# component cards
o("""<style>.cc{display:grid;grid-template-columns:minmax(0,.9fr) minmax(0,1.1fr);gap:22px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin:16px 0}@media(max-width:900px){.cc{grid-template-columns:minmax(0,1fr)}}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 10px}.tags span{font-size:13px;font-weight:600;padding:3px 10px;border-radius:12px;background:color-mix(in srgb,var(--ind) 10%,transparent)}.tags .sE{background:#1f5fbf;color:#fff}.tags .sM{background:#8a4b17;color:#fff}.tags .sB{background:#55607a;color:#fff}
.cc h4{margin:12px 0 2px;font-family:Archivo,sans-serif;font-size:15px;color:var(--mut)}.jump{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 0}.jump a{font-size:14px;font-weight:600;padding:6px 12px;border:1px solid var(--line);border-radius:16px;text-decoration:none;color:var(--ink);background:var(--card)}</style>""")
o('<section class="band" id="check"><div class="wrap"><h2>2 · Check every part on the table</h2><p>One card per part. Do the checks in the order shown; the socket tester first because it decides which lab socket you use.</p><div class="jump">' +
  "".join(f'<a href="#c-{k}">{E(n.split(" (")[0])}</a>' for k, n, *_ in C) + '</div>')
for k, name, shop, fn, checks, prep, where, mod in C:
    cls = {"Electronics": "sE", "Electrical": "sM", "Borrow": "sB", "In the lab": "sB"}[shop]
    pic = f'<div class="fig">{fn()}</div>' if fn else '<div class="fig" style="display:grid;place-items:center;min-height:160px;color:#333;font-weight:600;text-align:center">L = brown · N = blue · E = green-yellow<br>Strip 8 mm → ferrule → crimp → tug</div>'
    o(f'<div class="cc" id="c-{k}"><div>{pic}</div><div><h3 style="margin-top:0">{E(name)}</h3>'
      f'<div class="tags"><span class="{cls}">{E(shop)} shop</span><span>Goes to: {E(where)}</span><span>Wired in: {E(mod)}</span></div>'
      '<h4>Check now</h4><ul class="cl">' + "".join(ck(f"chk-{k}-{i}", s) for i, s in enumerate(checks)) + '</ul>'
      '<h4>Prepare</h4><ul class="cl">' + "".join(ck(f"prep-{k}-{i}", s) for i, s in enumerate(prep)) + '</ul></div>'
      + (f'<div style="grid-column:1/-1">{conn_table(k)}</div>' if conn_table(k) else '') + '</div>')
o('</div></section>')

# steps 3-9
steps = [
 (3, "Laptop and ESP32", ["Arduino IDE 2: add the board URL https://espressif.github.io/arduino-esp32/package_esp32_index.json, install <b>esp32 by Espressif Systems</b>.",
     "Libraries: <b>PubSubClient</b>, <b>ArduinoJson</b> 7.x, <b>PZEM004Tv30</b>.",
     "Laptop: <code>pip install -e .</code>, start mosquitto, <code>python -m gridsetu.bench.keys</code>, copy the two key lines into secrets.h with the Wi-Fi name, password and the laptop's IP.",
     "Upload the firmware (board: ESP32S3 Dev Module; on the USB socket set USB CDC On Boot: Enabled). Serial monitor 115200: <b>GridSetu edge ready</b>.",
     "Rehearsal with no hardware: <code>python -m gridsetu.bench.run --device fake --fast</code> finishes with no errors."], False),
 (4, "Meter addresses (with the supervisor)", ["One PZEM at a time on the ESP32-S3 (PZEM 5V pin → 3V3, GND → G, PZEM TX → GPIO 40, PZEM RX → GPIO 41), its mains screws on the lab's protected test lead.",
     "Upload the address sketch from the build-day page (Prep) with NEW_ADDR = 0x01, check the serial monitor, label the meter M1. Repeat 0x02 → M2, 0x03 → M3."], False),
 (5, "Mount everything", ["Follow the board layout on the build-day page: low-voltage zone top left, rails, strips with link bars, standoffs, red box.",
     "Label every part (K1, M1, X2 …) before the first wire."], False),
 (6, "Tier 1 wiring: modules 1, 2, 3", ["Wire each module below in order: drawing, then every wire in the table, then its test before the next module."], False),
 (7, "Tier 1 tests", ["Build-day page, Tier 1 finish line: fail-safe within 5 s, 7 of 7 attacks rejected, button override logged. Film them."], False),
 (8, "Tier 2 wiring: modules 4–9", ["Isolation at the start of every module. Check B6 before each meter's mains wires. Wire each module below in order."], True),
 (9, "Dead checks, power-on, runs", ["Supervisor present. Dead checks, then power-on step by step (socket tester, RCCB test, E-stop latch test …), calibrate, then the measured runs."], True),
]
def module_block(mid):
    title = next(m for m in M.MODS if m[0] == mid)
    _, ttl, _, before, test = title
    rows = "".join(
        f'<tr><td class="tick"><input type="checkbox" id="mw-{w["id"]}" aria-label="{w["id"]} fitted"></td><td class="wid" style="color:{M.COL[w["kind"]]}">{w["id"]}</td>'
        f'<td>{E(w["from"])}</td><td>{E(w["to"])}</td><td><span class="sw" style="background:{M.COL[w["kind"]]}"></span>{E(M.WIRE_TXT[w["kind"]])}'
        f'{("<div class=cond>Thread it once through " + w["ct"] + "&#39;s CT ring.</div>") if w.get("ct") else ""}</td></tr>'
        for w in M.WK if w["module"] == mid)
    extra = f'<h4>X5 perfboard (build first)</h4><div class="fig">{M.X5FIG.svg()}</div>' if mid == "2" else ""
    return (f'<div class="mod" id="mod{mid}"><h3><span class="mn">{mid}</span>{E(ttl)}</h3>'
            + ('' if mid in "123" else '<div class="warn" style="margin-top:0"><b>Isolation first:</b> panel plug out, lab UPS socket off and P2 out, tested dead.</div>')
            + '<ul>' + "".join(f"<li>{E(b.replace(' (drawing below the table)', ' (drawing above)').replace(' (page 4)', ''))}</li>" for b in before) + '</ul>'
            + extra + f'<div class="fig">{M.F[mid].svg()}</div>'
            + f'<table class="stack"><thead><tr><th>✓</th><th>Wire</th><th>From</th><th>To</th><th>Wire type</th></tr></thead><tbody>{rows}</tbody></table>'
            + '<div class="tst"><b>Test before the next module</b><ul class="cl">' + "".join(ck(f"mt-{mid}-{i}", E(x)) for i, x in enumerate(test)) + '</ul></div></div>')


o('<section class="band alt" id="order"><div class="wrap"><h2>Then, in this order</h2>')
for n, title, items, mains in steps:
    o(f'<div class="cc" id="s{n}" style="grid-template-columns:minmax(0,1fr)"><div><h3 style="margin-top:0"><span class="{"t2" if mains else ""}" style="display:inline-grid;place-items:center;width:34px;height:34px;border-radius:50%;background:{"#b8322a" if mains else "var(--ind)"};color:#fff;margin-right:8px">{n}</span>{E(title)}</h3>'
      '<ul class="cl">' + "".join(ck(f"step{n}-{i}", s) for i, s in enumerate(items)) + '</ul>' +
      ("".join(module_block(m) for m in "123") if n == 6 else "") + ("".join(module_block(m) for m in "456789") if n == 8 else "") +
      (f'<p><a href="GridSetu_build_day.html">Same steps on the build-day page, with fixes if a test fails →</a></p>' if n >= 4 else '') + '</div></div>')
o('<p class="note">Labels for videos: Tier 1 = REAL ESP32 AND RELAYS, NO MAINS LOAD. Tier 2 runs = MEASURED, BENCH SCALE 1:1000.</p></div></section>')

o("""<script>{
const K='gridsetu-start-here-v1';let st={};try{st=JSON.parse(localStorage.getItem(K)||'{}')}catch(e){}
const boxes=[...document.querySelectorAll('input[type=checkbox]')];
const mark=b=>{const r=b.closest('li,tr');if(r)r.classList.toggle('done',b.checked)};
const prog=()=>{const n=boxes.filter(b=>b.checked).length,t=boxes.length;document.getElementById('prog').textContent=n+' of '+t+' ticks done';document.getElementById('pbar').style.width=Math.round(n/t*100)+'%'};
boxes.forEach(b=>{if(st[b.id])b.checked=true;mark(b);b.addEventListener('change',()=>{st[b.id]=b.checked;try{localStorage.setItem(K,JSON.stringify(st))}catch(e){}mark(b);prog()})});prog();
}</script></body></html>""")
(HERE / "start_here.html").write_text("".join(out))
print("start_here.html written,", "".join(out).count('type="checkbox"'), "checkboxes")
