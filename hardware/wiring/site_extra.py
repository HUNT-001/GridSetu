"""Extra sections for build_day.html: tiers, panel layout, part identification, wire making,
meter guide, glossary. Plain data + hand-drawn SVG; no wiring data lives here (that comes from
manual.py / gen.py, which are validated)."""
import html

E = html.escape


def svg(w, h, body, label):
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{E(label)}" '
            f'style="font-family:Inter,Arial,sans-serif;max-width:{int(w*1.25)}px;margin:0 auto">{body}</svg>')


def t(x, y, s, size=12, bold=False, anchor="start", col="#1b1f23"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" '
            f'text-anchor="{anchor}" fill="{col}">{E(s)}</text>')


def r(x, y, w, h, fill, stroke="#1b1f23", rx=4, sw=1.5, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>'


def screw(x, y, lab="", below=True):
    s = f'<circle cx="{x}" cy="{y}" r="8" fill="#c8ccd2" stroke="#555"/><line x1="{x-5}" y1="{y}" x2="{x+5}" y2="{y}" stroke="#444" stroke-width="2"/>'
    if lab:
        s += t(x, y + (22 if below else -14), lab, 11, True, "middle")
    return s


# ---------------- tiers ----------------
TIER1 = [
 "Prep done (addresses, laptop, firmware).",
 "Modules 1, 2, 3 wired and every test ticked.",
 "Laptop: mosquitto running, ESP32 on the lab Wi-Fi (serial log shows it connected).",
 "Fail-safe test on the real board, no mains: run the fail-safe scenario (command below). The controller stops at 20 s; within 5 s the relays drop to the safe pattern and the board's RGB LED blinks.",
 "Signed-command test: run one evening run (command below). In the log, all 7 attack messages at 100 s are rejected; relays click as groups rotate. Ignore every power number: there are no meters on mains yet.",
 "Button test: press B1 during that run; the event reaches the laptop and the override is logged.",
 "Move these Tier 1 run folders into hardware/runs/tier1/ so they are never analysed as results.",
]
TIER1_CMDS = ("python -m gridsetu.bench.run --scenario failsafe\n"
              "python -m gridsetu.bench.run --mode gridsetu --dashboard")


def tiers_html(cb, copybox):
    return (
        '<section class="band" id="tiers"><div class="wrap"><h2>Two finish lines</h2>'
        '<div class="two">'
        '<div class="card"><h3 style="margin-top:0"><span class="tier t1">Tier 1</span> Low voltage only · target 26 Dec</h3>'
        '<p>Modules 1–3: the ESP32, the relay board, the buttons and the meter bus. No mains anywhere. This alone shows real signed commands, rejected attacks, the 5-second fail-safe and the button override on real hardware.</p></div>'
        '<div class="card"><h3 style="margin-top:0"><span class="tier t2">Tier 2</span> Full bench with mains · go/no-go 27 Dec evening</h3>'
        '<p>Modules 4–9, dead checks with the supervisor, power-on, calibration and measured runs. If the dead checks have not passed by the evening of 27 Dec, stop here and present Tier 1 plus the simulation, labelled honestly.</p></div>'
        '</div>'
        '<h3 id="tier1done">Tier 1 is done when</h3><ul class="cl">'
        + "".join(f'<li>{cb(f"tier1-{i}", s)}<span>{E(s)}</span></li>' for i, s in enumerate(TIER1)) + '</ul>'
        + copybox(TIER1_CMDS, "c-tier1") +
        '<p class="note">The supply-loss interlock only arms once M1 has answered, so with no mains connected the relays still switch normally for these tests.</p><p class="note">Label Tier 1 clips <b>REAL ESP32 AND RELAYS, NO MAINS LOAD</b>. They prove the control and security path, not power numbers.</p>'
        '</div></section>')


# ---------------- panel layout ----------------
def layout_svg():
    W, H = 900, 640
    b = r(10, 10, 880, 620, "#f4efe4", "#7a6a4f", 10, 2)
    b += t(450, 34, "Panel board about 600 × 450 mm, seen from the front (suggested layout)", 14, True, "middle")
    # LV zone
    b += r(30, 50, 250, 290, "#e7f1ff", "#1f5fbf", 8, 2, "6 4")
    b += t(42, 70, "LOW-VOLTAGE ZONE (no 230 V here)", 12, True, col="#1f5fbf")
    b += r(50, 85, 90, 150, "#111827", rx=4) + t(95, 160, "ESP32 U1", 12, True, "middle", "#fff") + t(95, 176, "USB down", 10, False, "middle", "#cbd5e1")
    b += r(160, 85, 100, 70, "#eef6ef", "#2f6b3a") + t(210, 117, "X5 perfboard", 11, True, "middle") + t(210, 133, "meter bus", 10, False, "middle")
    b += r(160, 170, 100, 60, "#fff", "#555") + t(210, 197, "G1 5 V adapter", 10, True, "middle") + t(210, 212, "plugs into S4", 10, False, "middle")
    for i, c in enumerate(["#2e8b3d", "#d4a017", "#1f5fbf"]):
        b += f'<circle cx="{75+i*55}" cy="290" r="16" fill="{c}" stroke="#1b1f23" stroke-width="2"/>' + t(75 + i * 55, 322, f"B{i+1}", 11, True, "middle")
    b += t(155, 258, "buttons on the front edge", 10, False, "middle")
    # relay board straddles
    b += r(300, 50, 330, 120, "#1f3a8a", rx=6) + t(465, 80, "Relay board K1 (on 10 mm standoffs)", 12, True, "middle", "#fff")
    for i in range(8):
        b += r(312 + i * 39, 100, 32, 40, "#2f62d0", "#0b1f5c") + t(328 + i * 39, 125, f"R{i+1}", 10, True, "middle", "#fff")
    b += t(465, 160, "pin header faces the ESP32 · screws face the mains side", 10, False, "middle", "#dbe4ff")
    # DIN rail 1
    b += r(300, 190, 570, 64, "#d9dde3", "#8a919b", 3) + t(306, 204, "DIN rail 1", 10, True, col="#555")
    for x, w, lab, sub in [(312, 70, "X1", "cord in"), (392, 56, "F1", "MCB 6 A"), (458, 56, "Q1", "RCCB"), (524, 90, "X0", "L1–3 N1–3"), (624, 80, "S0", "E-stop*")]:
        b += r(x, 208, w, 40, "#fff", "#555") + t(x + w / 2, 225, lab, 12, True, "middle") + t(x + w / 2, 240, sub, 9.5, False, "middle")
    # meters
    b += r(300, 270, 100, 78, "#0f3d91", rx=6) + t(350, 304, "M1 PZEM", 12, True, "middle", "#fff") + t(350, 320, "feeder", 10, False, "middle", "#dbe4ff")
    b += r(410, 270, 100, 78, "#0f3d91", rx=6) + t(460, 304, "M3 PZEM", 12, True, "middle", "#fff") + t(460, 320, "Tier-3 groups", 10, False, "middle", "#dbe4ff")
    # DIN rail 2
    b += r(300, 364, 360, 64, "#d9dde3", "#8a919b", 3) + t(306, 378, "DIN rail 2", 10, True, col="#555")
    b += r(312, 382, 220, 40, "#fff", "#555") + t(422, 399, "X2 feeder bus", 12, True, "middle") + t(422, 414, "L1–L8 · N1–N11", 9.5, False, "middle")
    b += r(542, 382, 110, 40, "#fff", "#555") + t(597, 399, "X3", 12, True, "middle") + t(597, 414, "Tier-3 bus", 9.5, False, "middle")
    # red box
    b += r(680, 270, 190, 230, "#fde8e8", "#c62828", 8, 3) + t(775, 292, "RED BOX · lab UPS side", 12, True, "middle", "#c62828")
    b += t(775, 308, "separate source: live when", 10, False, "middle", "#c62828") + t(775, 321, "the panel is OFF", 10, True, "middle", "#c62828")
    b += r(700, 334, 70, 40, "#fff", "#c62828") + t(735, 359, "X4", 12, True, "middle")
    b += r(780, 334, 75, 60, "#0f3d91", rx=6) + t(817, 362, "M2", 12, True, "middle", "#fff") + t(817, 378, "PZEM", 10, False, "middle", "#dbe4ff")
    b += f'<circle cx="735" cy="440" r="26" fill="#fff8d6" stroke="#8a6d00" stroke-width="2"/>' + t(735, 445, "L8", 12, True, "middle")
    b += t(810, 445, "critical lamp", 10, False, "middle")
    # lamps row
    for i in range(7):
        x = 60 + i * 80
        b += f'<circle cx="{x}" cy="540" r="24" fill="#fff8d6" stroke="#8a6d00" stroke-width="2"/>' + t(x, 545, f"L{i+1}", 12, True, "middle")
    b += t(300, 586, "Lamp row: L1, L2 always on · L3, L4 switched (R7, R8) · L5, L6, L7 household groups", 10.5, False, "middle")
    # sockets + PE
    for i, (lab, sub) in enumerate([("S1", "40 W stand-in"), ("S3", "group 3: L7"), ("S4", "aux: G1")]):
        x = 620 + i * 85
        b += r(x, 515, 70, 56, "#fff", "#555") + t(x + 35, 540, lab, 12, True, "middle") + t(x + 35, 556, sub, 9.5, False, "middle")
    b += r(30, 360, 250, 34, "#e6f4e6", "#3d9a46", 4, 2) + t(155, 382, "PE earth bar (8 screws)", 11, True, "middle", "#1f6b2a")
    b += r(30, 405, 250, 90, "#fff", "#555", 6, 1.5, "5 4") + t(155, 430, "Lab UPS socket (on the wall)", 11, True, "middle")
    b += t(155, 448, "plug P2 goes in there; its cord", 10, False, "middle") + t(155, 463, "lands on X4 in the red box", 10, False, "middle")
    b += t(155, 478, "(red sleeves on that cord)", 10, False, "middle")
    b += t(450, 618, "* S0 can sit in its own small box at the top edge. Fit the acrylic cover over everything right of the dashed blue zone.", 10.5, False, "middle", "#555")
    return svg(W, H, b, "Suggested panel layout: low-voltage zone top left, relay board and DIN rails in the middle, red lab-UPS box right, lamps along the bottom")


MOUNT = [
 "Mark the low-voltage zone (top left) on the board with tape. Nothing at 230 V is ever mounted or routed inside it.",
 "Screw DIN rail 1 and DIN rail 2 down (two screws each end). Snap on X1, F1, Q1, X0 on rail 1, and X2, X3 on rail 2, with end stops.",
 "Fit the link bars: X0 L1–L3 and N1–N3; X2 L1–L8 and N1–N11; X3 L1–L5; X4 L1–L2 and N1–N2. Check each bar with the meter: 0 Ω along it, open to the other bar.",
 "Relay board and the three PZEMs on 10 mm standoffs (M3 screws). Never screw a PCB flat on the wood.",
 "Lamp holders and sockets along the bottom; PE bar bottom left. Draw the red box outline around X4, M2 and L8 with red tape and label it.",
 "ESP32, X5 and G1 in the low-voltage zone; buttons on the front edge where you can press them on camera.",
 "Stick a label on every part with its name (K1, M1, X2 …) before any wiring. The tables use these names.",
]


def layout_html(cb):
    return ('<section class="band alt" id="layout"><div class="wrap"><h2>Where everything goes on the board</h2>'
            '<p>Mount every part before the first wire. Any layout works if the wires match the tables, but this one keeps the 230 V side away from your hands and keeps every wire short.</p>'
            f'<div class="fig">{layout_svg()}</div>'
            '<h3>Mounting, in order (person B and C, about 60 min, before module 4)</h3><ul class="cl">'
            + "".join(f'<li>{cb(f"mount-{i}", s)}<span>{E(s)}</span></li>' for i, s in enumerate(MOUNT)) + '</ul></div></section>')


# ---------------- part identification ----------------
def relay_svg():
    W = 700
    b = r(10, 10, W - 20, 260, "#1f3a8a", rx=8) + t(W / 2, 34, "8-channel relay board, seen from above", 13, True, "middle", "#fff")
    for i in range(8):
        x = 26 + i * 82
        b += r(x, 48, 72, 58, "#2f62d0", "#0b1f5c") + t(x + 36, 82, f"R{i+1}", 12, True, "middle", "#fff")
        for j, lab in enumerate(["NO", "COM", "NC"]):
            b += screw(x + 13 + j * 23, 124, "")
            b += t(x + 13 + j * 23, 150, lab, 9, True, "middle", "#fff")
    b += t(W / 2, 172, "Screw order NO · COM · NC is common but not universal: find them with the meter (notes)", 10.5, False, "middle", "#dbe4ff")
    pins = ["GND", "IN1", "IN2", "IN3", "IN4", "IN5", "IN6", "IN7", "IN8", "VCC"]
    b += t(170, 194, "10-pin header: signals from the ESP32", 10.5, True, "middle", "#dbe4ff")
    for i, p in enumerate(pins):
        x = 50 + i * 27
        b += r(x - 8, 204, 16, 16, "#ffcf5c", "#6b4e00", 2) + f'<text x="{x}" y="240" font-size="10" font-weight="700" text-anchor="middle" fill="#fff" transform="rotate(-50 {x} 240)">{p}</text>'
    for i, p in enumerate(["GND", "VCC", "JD-VCC"]):
        x = 520 + i * 44
        b += r(x - 8, 204, 16, 16, "#ffcf5c", "#6b4e00", 2) + t(x, 240, p, 10, True, "middle", "#fff")
    b += r(554, 200, 64, 24, "none", "#ff6b6b", 4, 2.5, "4 3") + t(586, 194, "jumper cap: REMOVE", 10.5, True, "middle", "#ffb3b3")
    b += t(564, 258, "3-pin power header", 10, False, "middle", "#dbe4ff")
    return svg(W, 280, b, "Relay board: eight relays R1 to R8 with NO, COM, NC screws; 10-pin signal header; 3-pin power header with the jumper to remove")


def pzem_svg():
    b = r(10, 10, 300, 200, "#1f6b3a", rx=8) + t(160, 34, "PZEM-004T v3.0 (100 A)", 13, True, "middle", "#fff")
    for i, p in enumerate(["GND", "TX", "RX", "5V"]):
        x = 60 + i * 34
        b += r(x - 8, 50, 16, 16, "#f4f4f4", "#555", 2) + t(x, 84, p, 10.5, True, "middle", "#fff")
    b += t(111, 102, "TTL header (low voltage)", 10.5, False, "middle", "#d8f0dd")
    b += r(30, 135, 200, 50, "#2fa84f", "#14602b", 4)
    for i, lab in enumerate(["CT", "CT", "V", "V"]):
        b += screw(55 + i * 50, 160) + t(55 + i * 50, 200, lab, 10, True, "middle", "#fff")
    b += '<path d="M51 168 C 40 230, 140 250, 250 230" stroke="#c62828" stroke-width="3" fill="none"/><path d="M109 168 C 110 220, 180 240, 252 222" stroke="#111" stroke-width="3" fill="none"/>'
    b += '<ellipse cx="275" cy="228" rx="26" ry="20" fill="none" stroke="#111" stroke-width="9"/>'
    b += '<line x1="240" y1="228" x2="315" y2="228" stroke="#8a4b17" stroke-width="5"/>' + t(285, 262, "one live wire through", 10.5, True, "middle")
    return svg(330, 275, b, "PZEM 100 A: TTL header, CT ring leads on two screws, two voltage screws, one live wire passing through the black CT ring")


def mcb_svg():
    b = ""
    for k, (x, lab, sub) in enumerate([(20, "F1 · MCB 2-pole", ""), (190, "Q1 · RCCB 2-pole", "T = test button")]):
        b += r(x, 20, 140, 180, "#fff", "#555", 6)
        b += t(x + 70, 16, lab, 12, True, "middle")
        b += screw(x + 40, 45, "1  in", False) + screw(x + 100, 45, "3  in", False)
        b += r(x + 55, 85, 30, 40, "#1b1f23", rx=3) + t(x + 70, 140, "lever", 10, False, "middle")
        b += screw(x + 40, 175, "2 out") + screw(x + 100, 175, "4 out")
        if k == 1:
            b += r(x + 104, 92, 22, 22, "#ffd400", "#555", 11) + t(x + 115, 107, "T", 11, True, "middle")
    b += t(180, 228, "Supply goes into the top screws (1, 3), the load leaves from the bottom (2, 4).", 10.5, False, "middle")
    b += t(180, 244, "On the RCCB, the pole marked N is the neutral.", 10.5, False, "middle")
    return svg(360, 254, b, "MCB and RCCB: screws 1 and 3 in at the top, 2 and 4 out at the bottom; RCCB test button")


def din_svg():
    b = ""
    for i in range(5):
        x = 30 + i * 46
        b += r(x, 30, 40, 150, "#f2f2f2", "#777", 3)
        b += screw(x + 20, 55) + screw(x + 20, 155)
        b += t(x + 20, 105, f"L{i+1}", 11, True, "middle")
    b += r(28, 96, 222, 12, "#c79a2a", "#7a5a00", 2) + t(140, 92, "link bar joins these positions", 10.5, True, "middle", "#7a5a00")
    b += t(270, 59, "upper screw", 11, True) + t(270, 159, "lower screw", 11, True)
    b += t(150, 205, "\"X2 L5 lower screw\" = position L5, the screw nearest you at the bottom", 10.5, False, "middle")
    return svg(370, 215, b, "DIN terminal blocks: each position has an upper and a lower screw, joined inside; a link bar joins positions")


def misc_svg():
    b = r(20, 20, 120, 120, "#fff", "#555", 6) + f'<circle cx="80" cy="64" r="30" fill="#d32f2f" stroke="#7a0000" stroke-width="2"/>' + t(80, 16, "S0 · E-stop", 12, True, "middle")
    b += r(42, 106, 76, 24, "#e53935", "#7a0000", 3) + t(80, 123, "NC block", 10, True, "middle", "#fff")
    b += screw(48, 160, "11") + screw(112, 160, "12")
    b += t(80, 205, "red block = NC: 0 Ω, opens when pressed", 10, False, "middle")
    b += f'<circle cx="250" cy="90" r="50" fill="#fff8d6" stroke="#8a6d00" stroke-width="2"/>' + t(250, 16, "Lamp holder, from below", 12, True, "middle")
    b += f'<circle cx="250" cy="90" r="10" fill="#c8a24a" stroke="#6b4e00"/>' + t(250, 160, "centre contact = L (brown)", 10.5, True, "middle")
    b += t(250, 176, "outer shell = N (blue)", 10.5, False, "middle")
    b += r(370, 30, 130, 130, "#fff", "#555", 8) + t(435, 16, "Socket, from the back", 12, True, "middle")
    b += screw(435, 60, "E (green-yellow)") + screw(400, 125, "N") + screw(470, 125, "L")
    b += t(435, 190, "Follow the L, N, E letters printed on", 10.5, False, "middle") + t(435, 204, "your socket's back; they decide, not this picture", 10.5, False, "middle")
    return svg(520, 215, b, "E-stop NC contact 11–12; lamp holder centre is L, shell is N; socket back with L, N, E")


PARTS_ID = [
 ("Relay board K1", relay_svg, [
   "Pull the jumper cap off VCC–JD-VCC before anything. Keep it taped to the board, unused.",
   "Find COM, NO and NC on each relay with the meter, relay unpowered: COM–NC reads 0 Ω, COM–NO reads open. Then power the coil (module 1 test): COM–NO reads 0 Ω. Mark NO with a dot of marker.",
   "Relays switch when IN is pulled LOW (active-low). The firmware already knows this."]),
 ("PZEM-004T meters M1, M2, M3", pzem_svg, [
   "The TTL header pin printed 5V gets 3.3 V in this build (it keeps every signal at the ESP32's level).",
   "Check B6 on all three: CT leads tight, voltage screws marked, and later exactly one live wire through each ring.",
   "Address labels on tape: M1 = 0x01 (feeder), M2 = 0x02 (critical), M3 = 0x03 (Tier-3)."]),
 ("MCB F1 and RCCB Q1", mcb_svg, [
   "Both snap on DIN rail 1. Switch both OFF while wiring.",
   "Press the RCCB test button at first power-on: it must trip. If it does not, stop."]),
 ("DIN terminal blocks X0–X4", din_svg, [
   "Each position has two screws joined inside. A wire goes under one screw only; two wires never share a screw unless the table says so.",
   "Ferrule every stranded wire before it goes under a screw."]),
 ("E-stop, lamp holders, sockets", misc_svg, [
   "E-stop: use the NC block (often red), screws 11 and 12. It breaks L only.",
   "Lamp holder: L to the centre contact. A shell at L is a shock risk when changing lamps."]),
]


def parts_id_html():
    out = ['<section class="band" id="know"><div class="wrap"><h2>Know your parts before you wire them</h2>'
           '<p>Ten minutes here saves the hour you would lose landing a wire on the wrong screw.</p>']
    for name, fn, notes in PARTS_ID:
        out.append(f'<div class="pid"><div class="fig">{fn()}</div><div><h3 style="margin-top:0">{E(name)}</h3><ul>'
                   + "".join(f"<li>{E(n)}</li>" for n in notes) + '</ul></div></div>')
    out.append('</div></section>')
    return "".join(out)


# ---------------- a good wire ----------------
WIRE_STEPS = [
 ("Cut", "Measure the route along the board, add 10 cm, cut. Run mains wires flat along the board, never across the low-voltage zone."),
 ("Mark", "Slide a ferrule number marker (for example W14) onto each end before stripping."),
 ("Strip", "Strip 8 mm. No nicked or cut strands; if you cut strands, cut the end off and strip again."),
 ("Ferrule", "Twist the strands lightly, push them fully into a bootlace ferrule: no copper showing above the collar, strands visible at the tip."),
 ("Crimp", "Crimp with the ratchet tool until it releases. A ferrule you can pull off by hand is a fault waiting."),
 ("Land", "Ferrule fully under the screw, only metal clamped, no insulation. Tighten firmly."),
 ("Tug", "Pull the wire hard by hand. It must not move. Then tick Fitted."),
 ("Check", "Second person follows the wire from end to end by hand, reads both markers, ticks Checked."),
]
JUMPER = [
 "Dupont jumpers: push fully onto the pin until it clicks; a half-on jumper reads fine on the meter and drops out on camera.",
 "Hot-glue or tape the relay board header jumpers in a bundle once module 1 passes.",
 "X5 soldering: tin the iron, heat pad and lead together 2–3 s, feed solder, shiny cone. Bridge pads for a trace with bare tinned wire on the back.",
 "Diodes: the band (cathode) faces the terminal that goes to the PZEM TX pin. Check each one with the meter's diode mode: about 0.2–0.4 V one way, open the other.",
]


def wire_html():
    return ('<section class="band alt" id="wire"><div class="wrap"><h2>Making one good wire, every time</h2>'
            '<div class="steps">' + "".join(f'<div class="st"><b>{i+1}. {E(a)}</b><span>{E(b)}</span></div>' for i, (a, b) in enumerate(WIRE_STEPS)) +
            '</div><h3>Jumpers and soldering</h3><ul>' + "".join(f"<li>{E(j)}</li>" for j in JUMPER) + '</ul></div></section>')


# ---------------- meter guide ----------------
METER = [
 ("Is this wire connected end to end?", "Continuity (beep) or Ω, 200 Ω range", "Power OFF. Probe both ends", "Beep / under 1 Ω"),
 ("Are these two wires isolated?", "Ω, highest range", "Power OFF", "OL (open)"),
 ("Finding a relay's NO / NC", "Continuity", "Coil off, then coil on", "COM–NC beeps off, COM–NO beeps on"),
 ("ESP32 and relay supply", "DC V, 20 V range", "USB / G1 on. Black probe on GND", "3.3 V or 5 V as the test says"),
 ("Diode direction (X5)", "Diode mode", "Off board or USB off", "0.2–0.4 V one way, OL the other"),
 ("Mains voltage (supervisor only)", "AC V, 750 V range", "Probes in the 600 V CAT III sockets, one hand", "about 230 V"),
]


def meter_html():
    return ('<section class="band" id="meter"><div class="wrap"><h2>Which meter setting for which test</h2>'
            '<table class="stack"><thead><tr><th>Question</th><th>Dial</th><th>How</th><th>Good reading</th></tr></thead><tbody>'
            + "".join(f'<tr><td><b>{E(a)}</b></td><td>{E(b)}</td><td>{E(c)}</td><td>{E(d)}</td></tr>' for a, b, c, d in METER) +
            '</tbody></table><div class="warn">Never measure Ω or continuity on anything with power on: it gives false readings and can damage the meter.</div></div></section>')


# ---------------- glossary ----------------
GLOSS = [
 ("COM / NO / NC", "A relay's common, normally-open and normally-closed screws. Mains goes to COM, the load to NO. NC is never used here."),
 ("JD-VCC", "The relay board's coil supply pin. Fed from G1 so the relay coils never load the ESP32."),
 ("Active-low", "The relay switches when its IN pin is pulled to 0 V."),
 ("CT ring", "The black ring (current transformer) on each PZEM. The meter measures the current in the one live wire threaded through it."),
 ("Link bar", "A metal comb that joins several DIN terminal positions into one bus."),
 ("Ferrule", "A metal sleeve crimped on a stranded wire end so every strand is clamped."),
 ("Feeder bus (X2)", "The bench's stand-in for the LV feeder after the breaker. TP1 is measured here."),
 ("Red box", "X4, M2 and L8: the critical load fed from the lab UPS socket. A separate source, live even with the panel off."),
 ("Safe state", "What the ESP32 does at start-up and if it stops hearing the controller for 5 s: feeder closed (R1, R2), all household groups on, critical load on the grid (R3), L3 and L4 off, RGB LED blinking."),
 ("Signed command", "Every command carries an HMAC-SHA256 signature, a timestamp, a sequence number and a nonce. The ESP32 rejects anything that does not check out."),
 ("Tier 3", "The household groups that can be paused fairly in rotation (L5, L6, L7)."),
 ("Emulated breaker trip", "More than 300 W for 30 s opens R1 and R2 for 60 s: the bench's version of a feeder trip (1 W = 1 kW)."),
]


def gloss_html():
    return ('<section class="band alt" id="words"><div class="wrap"><h2>Words used on this page</h2><dl class="gl">'
            + "".join(f"<dt>{E(a)}</dt><dd>{E(b)}</dd>" for a, b in GLOSS) + '</dl></div></section>')


CSS = """.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));gap:16px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}
.tier{display:inline-block;border-radius:6px;padding:1px 8px;color:#fff;font-size:15px;margin-right:6px}.t1{background:#1f5fbf}.t2{background:#b8322a}.meta span.t1{background:#1f5fbf;color:#fff}.meta span.t2{background:#b8322a;color:#fff}.cl input{flex:none}
.pid .fig svg{max-width:600px;margin:0 auto}.pid{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:20px;align-items:start;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin:14px 0}@media(max-width:860px){.pid{grid-template-columns:minmax(0,1fr)}}
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:12px}.steps .st{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px;display:flex;flex-direction:column;gap:4px}
.gl{display:grid;grid-template-columns:minmax(0,14em) minmax(0,1fr);gap:8px 18px}.gl dt{font-weight:700}.gl dd{margin:0}@media(max-width:600px){.gl{grid-template-columns:minmax(0,1fr)}.gl dd{margin-bottom:8px}}
.mat{font-size:14px;margin:6px 0 10px;display:flex;flex-wrap:wrap;gap:6px}.mat span{border:1px solid var(--line);border-radius:12px;padding:2px 9px;background:var(--card)}"""


# ---------------- safety ----------------
ISOLATE = [
 "Pull the panel supply plug (CORD) out of the lab socket. Keep it in sight.",
 "Switch the lab UPS socket OFF and pull P2 out of it. The lab UPS side (X4, M2, L8) is a SECOND SUPPLY: the E-stop, F1 and Q1 do not switch it off.",
 "Prove it dead: two-pole voltage tester (or meter on AC V) on X0 L–N, X2 L–N and X4 L–N. Test the tester on a known live socket first.",
 "Only now touch a screw. Never trust relays, the E-stop or the ESP32 to make anything safe to touch.",
]
RULES = [
 ("Supervisor present", "For every step with 230 V connected: dead checks, power-on, runs."),
 ("One hand", "When measuring live, keep one hand away from the bench. Probes in the CAT III sockets."),
 ("Cover on", "Acrylic cover over the relay screws, DIN rails, meters and red box before power-on."),
 ("Relays are not isolation", "R1 and R2 are two separate relays: one welded contact keeps a pole live. The 6 A MCB is the real overcurrent protection; the 300 W trip is a demonstration."),
 ("Safe state is not touch-safe", "The ESP32's safe state keeps homes supplied (R1–R6 on). It is safe for the grid story, not for hands."),
 ("Hot lamps", "Incandescent lamps reach over 150 °C. Nothing flammable near them; let them cool before changing."),
 ("Never unattended", "Plug out the panel and switch the lab UPS socket off whenever nobody is at the bench."),
]


def safety_html(cb):
    return ('<section class="band danger" id="safety"><div class="wrap"><h2>Before you touch any mains screw</h2>'
            '<div class="two"><div><h3 style="margin-top:0">Isolation, every time (four steps)</h3><ol class="iso">'
            + "".join(f"<li>{E(s)}</li>" for s in ISOLATE) + '</ol>'
            '<p class="note" style="color:inherit">Every mains module below starts with a tick for this. Do not skip it because "the plug was out a minute ago".</p></div>'
            '<div><h3 style="margin-top:0">What the E-stop does, and does not</h3><ul>'
            '<li><b>Does:</b> breaks L to X0 and everything after it, drops G1, so every relay opens.</li>'
            '<li><b>Then:</b> the ESP32 sees M1 go silent and latches every relay OFF. Releasing the E-stop (or resetting F1/Q1) does not bring anything back on. Starting a run or the calibration re-arms it.</li>'
            '<li><b>Does not:</b> switch off the lab UPS side (L8 stays lit, by design: it is the critical load).</li>'
            '<li><b>Does not:</b> break N. So the lab socket must be wired correctly: the socket tester checks it at power-on.</li></ul></div></div>'
            '<div class="rules2">' + "".join(f'<div><b>{E(a)}</b><span>{E(b)}</span></div>' for a, b in RULES) + '</div>'
            '</div></section>')


# ---------------- whole bench sheet ----------------
def sheet_html(svgtext):
    return ('<section class="band" id="sheet"><div class="wrap"><h2>The whole bench on one sheet</h2>'
            '<p>All 89 wires together, same numbers as the modules. Use it to see where a module fits; wire from the module drawings. Zoom, then scroll inside the frame.</p>'
            '<div class="zbar"><button data-z="1">Fit</button><button data-z="2">2×</button><button data-z="3">3×</button><button data-z="4">4×</button></div>'
            f'<div class="zoom" id="zoom"><div id="zin">{svgtext}</div></div></div></section>')


# ---------------- validation ----------------
REVIEW = [
 ("Critical", "Releasing the E-stop (or resetting F1/Q1) would restart the loads by itself, because the ESP32 kept driving the relays.",
  "Fixed in firmware: supply-loss interlock latches every relay off when M1 goes silent with R1+R2 closed; only a deliberate run start re-arms. Pass 3 checks it, fault injection proves the check works, power-on step 4 tests it on the bench."),
 ("Critical", "The lab UPS side (X4, M2, L8) stays live after the E-stop, F1 or Q1.",
  "By design (the critical load must survive a feeder loss). Handled by the isolation procedure (lab UPS socket off and P2 out), SECOND SUPPLY labels on X4 and L8, the red box, and module 8 notes."),
 ("Warning", "The E-stop breaks L only; a lab socket with L and N swapped would leave N-side parts live.",
  "Socket tester added to the parts list and made power-on step 1. F1 and Q1 are 2-pole. Isolation is always by pulling the plug, never the E-stop."),
 ("Warning", "R1 and R2 are separate relays; the 300 W trip recloses after 60 s and needs M1.",
  "Stated as a rule: relays are not isolation, the MCB is the real protection. A silent M1 now latches everything off instead of leaving the trip blind."),
 ("Warning", "The firmware safe state keeps loads on.", "Stated as a rule: safe for the grid story, not for hands."),
 ("Warning", "Relay board fed 5 V with 3.3 V GPIO; coil and logic grounds tied; relay screws next to the header.",
  "Module 1 test checks every channel off and on. G1 must be a proper isolated 5 V adapter. Acrylic cover over the relay screws."),
 ("Warning", "Lamp L7 needs a plug and cord; P2 must fit the lab UPS socket.",
  "Added to the parts list (plug-in L7 lamp into S3, P2 with an Indian 6 A plug) and to modules 7 and 8."),
 ("Warning", "Lamp holders or the E-stop box could be metal with no earth.", "Parts list now says plastic or Bakelite; dead check 7 earths any metal part to spare screw PE.8."),
 ("Note", "Nets, colours, screw counts, firmware pins, relay roles: all match.", "Confirmed by passes 1–3."),
]


def validation_html(summary, ve, vm):
    caught = sum(1 for m in vm if m["caught"])
    passes = [
     ("Pass 1 · Connections", f"All {summary['wires_total']} wires drawn once, in their own module, and together they rebuild exactly the {summary['nets_total']} intended connections and nothing else.", True),
     ("Pass 2 · Behaviour", f"Every state of R1–R8, F1, Q1 and the E-stop, {ve['states_checked']:,} circuits. No L–N, L–earth or N–earth short; the grid and the lab UPS supply never touch; every lamp and socket is live exactly when it should be; R1+R2 open leaves X2 and S1 dead on both poles; every grid load's current passes through M1's ring, the groups' through M3's, the critical lamp's through M2's.", ve["pass"]),
     ("Pass 3 · Rules and firmware", "Wire colour matches its net; at most two conductors per screw; no jumper on a mains terminal; every earth point reaches the plug earth; relay roles match the controller's config; relay pins, buttons, meter addresses, active-low drive, safe boot, two-pole trip, watchdog and the new supply-loss interlock match the firmware.", ve["pass"]),
     ("Proof the checks work", f"{len(vm)} deliberate mistakes injected one at a time (an L–N short, a lab-UPS back-feed, a lamp bypassing its meter, a missing earth, a wrong GPIO, the interlock removed …): {caught} of {len(vm)} caught.", caught == len(vm)),
     ("Independent review", "A separate reviewer with no part in the design checked the wiring and firmware from scratch. Its findings and what was done about each are below.", True),
    ]
    out = ['<section class="band alt" id="valid"><div class="wrap"><h2>Validated three times, then attacked</h2><div class="vgrid">']
    for a, b, ok in passes:
        out.append(f'<div class="vcard {"ok" if ok else "bad"}"><b>{"✓" if ok else "✗"} {E(a)}</b><span>{E(b)}</span></div>')
    out.append('</div><h3>Independent review: findings and what was done</h3><table class="stack"><thead><tr><th>Level</th><th>Finding</th><th>What was done</th></tr></thead><tbody>')
    out += [f'<tr><td><span class="lv lv{l[0]}">{E(l)}</span></td><td>{E(f)}</td><td>{E(r)}</td></tr>' for l, f, r in REVIEW]
    out.append('</tbody></table><details class="fix"><summary>The injected mistakes</summary><ul>' +
               "".join(f'<li>{"Caught" if m["caught"] else "MISSED"}: {E(m["fault"])}</li>' for m in vm) + '</ul></details>')
    out.append('<p><b>What a computer cannot check:</b> that your parts match the list, check B6 on each meter, every screw tight and tug-tested, the dead checks with the supervisor, and one Arduino IDE build of the firmware on the real board.</p>'
               '<p class="note">Re-run any time: python hardware/wiring/manual.py · python hardware/wiring/verify_electrical.py · python hardware/wiring/verify_mutations.py</p>')
    out.append('<p><button id="reset">Clear all my ticks</button> <span id="rs" class="note"></span></p></div></section>')
    return "".join(out)


def stats_html(summary, ve, vm):
    items = [(str(summary["wires_total"]), "wires, each drawn once"), (str(summary["nets_total"]), "connections rebuilt exactly"),
             (f"{ve['states_checked']:,}", "circuit states simulated"), (f"{sum(m['caught'] for m in vm)}/{len(vm)}", "injected faults caught"),
             ("3 + 1", "validation passes + independent review")]
    return '<div class="stats">' + "".join(f'<div><b>{a}</b><span>{E(b)}</span></div>' for a, b in items) + '</div>'


GLOSS.append(("Supply-loss interlock", "If M1 goes silent while R1+R2 are closed (E-stop, MCB, RCCB or G1 lost), the ESP32 latches every relay off until a run or the calibration starts. So nothing restarts by itself."))
GLOSS.append(("Second supply", "The lab UPS supply: X4, M2 and L8. Live even when the panel plug is out. Switch the lab UPS socket off and pull P2 to isolate it."))

CSS += """
.danger{background:#7f1d1d;color:#fff}.danger h2,.danger h3{color:#fff}.danger a{color:#ffd1cc}.iso li{margin-bottom:8px}
.rules2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:10px;margin-top:16px}.rules2 div{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.25);border-radius:8px;padding:10px;display:flex;flex-direction:column;gap:3px;font-size:15px}
.zbar{display:flex;gap:8px;margin:8px 0}.zoom{overflow:auto;max-height:80vh;background:#fff;border:1px solid var(--line);border-radius:8px}.zoom svg{display:block;width:100%;height:auto}
.vgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px}.vcard{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;display:flex;flex-direction:column;gap:6px}.vcard b{font-family:Archivo,sans-serif;font-size:17px}.vcard.ok b{color:var(--ok)}.vcard.bad b{color:var(--mad)}
.lv{display:inline-block;border-radius:10px;padding:1px 8px;font-size:12.5px;font-weight:700;color:#fff}.lvC{background:#b8322a}.lvW{background:#b26a00}.lvN{background:#55607a}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,96px),1fr));gap:10px;margin:18px 0 0}.stats div{border-top:3px solid var(--ok);padding-top:6px;display:flex;flex-direction:column}.stats b{font-family:Archivo,sans-serif;font-size:26px;line-height:1.1}.stats span{font-size:13.5px;color:var(--mut)}"""
