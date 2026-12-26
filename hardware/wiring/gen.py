"""GridSetu bench: one-sheet wiring diagram generator + validator.

Builds every component with real terminal names, routes every wire (orthogonal, with ferrule
numbers at both ends), then validates:
  1. connectivity: nets derived from the drawing == the intended netlist (written separately below)
  2. firmware: relay and button pins in the drawing == RELAY_PIN / BTN_PIN in gridsetu_edge.ino
  3. geometry: every wire starts and ends exactly on its terminal, no two wires overlap,
     no wire passes through a part it is not connected to, every terminal has the wires it should
  4. isolation: nothing on the UPS-output side shares a net with the feeder side
Writes wiring_sheet.svg and validation.json.
"""
import json, re, sys
from pathlib import Path
from lib import Sheet, esc

W, H = 2800, 1980
S = Sheet(W, H)
KIND = {  # colour, description
    "L": ("#8a4b17", "1.0 mm² brown"), "N": ("#1f5fbf", "1.0 mm² blue"), "PE": ("#3d9a46", "1.5 mm² green-yellow"),
    "UL": ("#8a4b17", "1.0 mm² brown, red sleeve"), "UN": ("#1f5fbf", "1.0 mm² blue, red sleeve"),
    "G": ("#1b1f23", "jumper, black (GND)"), "V5": ("#d1242f", "jumper, red (+5 V)"), "V3": ("#e8890c", "jumper, orange (+3.3 V)"),
    "S": ("#0f8a7e", "jumper (signal)")}
WIRES = []      # dicts: a, b, kind, pts, cond


def wire(a, b, kind, pts=None, cond=None, corridor=None, pre_a=None, pre_b=None):
    WIRES.append(dict(a=a, b=b, kind=kind, pts=pts, cond=cond, corridor=corridor, pre_a=pre_a, pre_b=pre_b))


def straight(a, b, kind, mids=()):
    """explicit orthogonal route through the given corner points"""
    pa, pb = S.T[a][:2], S.T[b][:2]
    wire(a, b, kind, [pa, *mids, pb])

# =============================== PARTS ===============================
# supply chain, left column (top = in, bottom = out on every DIN device)
S.svg.append('<path d="M0 34 H40" stroke="#3b4148" stroke-width="16" stroke-linecap="round"/>')
S.tx(8, 20, "Lab supply cord, 3-core 1.0 mm², 3-pin plug", "start", 11, True)
S.strip("X1", 40, 70, ["L", "N", "PE"], "X1 · supply in", lab_side="right")
for k, x, c in (("L", 57, "#8a4b17"), ("N", 91, "#1f5fbf"), ("PE", 125, "#3d9a46")):
    S.svg.append(f'<path d="M40 34 C{x-10} 34 {x} 40 {x} 58" stroke="{c}" stroke-width="3.2" fill="none"/>')
    S.reg("CORD", k, x, 58, "d", f"supply cord, {k} core")
for k in ("L", "N", "PE"):
    wire(f"CORD.{k}", f"X1.{k}t", "PE" if k == "PE" else k, [S.T[f"CORD.{k}"][:2], S.T[f"X1.{k}t"][:2]])
S.din("F1", 37, 180, "F1 · MCB 2-pole 6 A", [("1", "L in"), ("3", "N in")], [("2", "L out"), ("4", "N out")])
S.din("Q1", 37, 340, "Q1 · RCCB 2-pole 30 mA", [("1", "L in"), ("3", "N in")], [("2", "L out"), ("4", "N out")], "test button every session")
S.estop("S0", 39, 500)
S.strip("X0", 40, 650, ["L1", "L2", "L3", "N1", "N2", "N3"], "X0 · aux terminal",
        [("L1", "L3", "#8a4b17"), ("N1", "N3", "#1f5fbf")], name="X0", lab_side="right")

# top row: everything here has its screws facing DOWN into the wiring channel
S.pzem("M1", 340, 780, "0x01", "transformer (feeder) meter")
X2POS = [f"L{i}" for i in range(1, 9)] + [f"N{i}" for i in range(1, 12)]
S.strip("X2", 640, 880, X2POS, "X2 · feeder bus: L1–L8 linked, N1–N11 linked (after the breaker relays)",
        [("L1", "L8", "#8a4b17"), ("N1", "N11", "#1f5fbf")], name="X2")
for cid, x, w in (("L1", 1320, "100 W base"), ("L2", 1400, "60 W base"), ("L3", 1480, "40 W evening"), ("L4", 1560, "25 W peak")):
    S.lamp_down(cid, x, 896, w)
S.pzem("M3", 1660, 780, "0x03", "Tier-3 household meter")
S.strip("X3", 1960, 880, ["L1", "L2", "L3", "L4", "L5"], "X3 · Tier-3 L bus", [("L1", "L5", "#8a4b17")], name="X3")
S.lamp_down("L5", 2150, 896, "25 W grp 1", "#0f766e")
S.lamp_down("L6", 2230, 896, "25 W grp 2", "#0f766e")
S.socket("S3", 2320, 870, "S3 · group 3 socket", "d")
S.box("P1", 2330, 770, 120, 66, "P1 smart plug", "L7 25 W in it")
S.svg.append('<path d="M2390 836 V870" stroke="#3b4148" stroke-width="6"/>')
S.box("DIN", 2490, 870, 120, 60, "DIN rail", "earth clamp")
S.reg("DIN", "E", 2550, 930, "d", "DIN rail earth clamp")
S.box("SHELF", 2630, 870, 140, 60, "Lamp shelf", "earth screw")
S.reg("SHELF", "E", 2712, 930, "d", "lamp shelf earth screw")

# bottom row: screws facing UP into the channel
S.socket("S4", 50, 1300, "S4 · aux socket", "u")
S.relay8("K1", 300, 1300)
S.box("G1", 560, 1540, 240, 80, "G1 · 5 V 1 A adapter", "relay-coil supply")
S.reg("G1", "M", 660, 1540, "u", "adapter G1, 0 V lead"); S.reg("G1", "P", 730, 1540, "u", "adapter G1, +5 V lead")
S.tx(660, 1534, "0V", "middle", 9); S.tx(730, 1534, "+5V", "middle", 9)
S.svg.append('<path d="M120 1360 V1600 H560" stroke="#3b4148" stroke-width="7" fill="none" stroke-dasharray="1 0"/>')
S.tx(130, 1594, "G1 mains plug → S4", "start", 10.5, c="#5b636b")
GPIO = S.esp32("U1", 1020, 1440)
S.button("B1", 1330, 1490, "#2f8a3a", 1); S.button("B2", 1330, 1565, "#d4a017", 2); S.button("B3", 1330, 1685, "#1f5fbf", 42)

# X5 meter-bus board (perfboard): terminals on top, its own traces drawn inside
X5T = {"EGND": 1150, "E3V3": 1255, "ERX": 1280, "ETX": 1305, "BGND": 1430}
_topx = [v[0] for k, v in S.T.items() if v[2] == "d" and v[1] < 990]
for off in range(0, 40):     # keep every meter terminal >= 8 px from any top-row terminal (no shared vertical lines)
    xs = [1466 + off + g * 110 + i * 25 for g in range(3) for i in range(4)]
    if all(min(abs(x - t) for t in _topx) >= 8 for x in xs):
        break
for g, m in enumerate(("M1", "M2", "M3")):
    for i, p in enumerate(("5V", "RX", "TX", "GND")):
        X5T[f"{m}_{p}"] = 1466 + off + g * 110 + i * 25
bx0, by0 = 1135, 1880
S.body("X5", bx0, by0, 780, 95)
S.rect(bx0, by0, 780, 95, "#e7efe9", "#6b8f74", 4)
RAIL = {"RX": 1913, "TX": 1928, "3V3": 1943, "GND": 1958}
for r, y in RAIL.items():
    col = {"RX": "#0f8a7e", "TX": "#0f8a7e", "3V3": "#e8890c", "GND": "#1b1f23"}[r]
    S.svg.append(f'<line x1="{bx0+12}" y1="{y}" x2="{bx0+720}" y2="{y}" stroke="{col}" stroke-width="3"/>')
    S.tx(bx0 + 730, y + 4, r, "start", 9.5, True)
    S.T[f"X5.RAIL_{r}"] = (bx0 + 12, y, "u", "X5"); S.desc[f"X5.RAIL_{r}"] = f"X5 {r} trace"
lab = {"EGND": "GND", "E3V3": "3V3", "ERX": "RX2", "ETX": "TX2", "BGND": "GND"}
for k, x in X5T.items():
    S.screw(x, by0 + 12)
    S.reg("X5", k, x, by0 + 12, "u", f"meter-bus board X5, terminal {lab.get(k, k.replace('_', ' '))}")
    S.tx(x, by0 + 0 - 4, lab[k] if k in lab else k.split("_")[-1], "middle", 8.5, layer=S.top)
    tgt = {"EGND": "GND", "BGND": "GND", "E3V3": "3V3", "ERX": "RX", "ETX": "TX"}.get(k)
    if k.endswith("_5V"): tgt = "3V3"
    if k.endswith("_RX"): tgt = "TX"
    if k.endswith("_GND"): tgt = "GND"
    if k.endswith("_TX"):   # through a Schottky diode, band towards the meter
        d = "D" + k[1]
        S.svg.append(f'<line x1="{x}" y1="{by0+18}" x2="{x}" y2="{by0+22}" stroke="#15191d" stroke-width="2"/>'
                     f'<path d="M{x-6} {by0+22}h12M{x} {by0+22}l-6 9h12z" fill="#15191d" stroke="#15191d" stroke-width="1.5"/>'
                     f'<line x1="{x}" y1="{by0+31}" x2="{x}" y2="{RAIL["RX"]}" stroke="#15191d" stroke-width="2"/>'
                     f'<circle cx="{x}" cy="{RAIL["RX"]}" r="3.5" fill="#15191d"/>')
        S.tx(x + 8, by0 + 30, d, "start", 9, True)
        S.T[f"X5.{d}.K"] = (x, by0 + 22, "u", "X5"); S.T[f"X5.{d}.A"] = (x, by0 + 31, "u", "X5")
        S.links += [(f"X5.{k}", f"X5.{d}.K"), (f"X5.{d}.A", "X5.RAIL_RX")]
        continue
    S.svg.append(f'<line x1="{x}" y1="{by0+18}" x2="{x}" y2="{RAIL[tgt]}" stroke="#15191d" stroke-width="2"/>'
                 f'<circle cx="{x}" cy="{RAIL[tgt]}" r="3.5" fill="#15191d"/>')
    S.links.append((f"X5.{k}", f"X5.RAIL_{tgt}"))
rx = bx0 + 705
S.svg.append(f'<path d="M{rx} {RAIL["RX"]}v4l-5 2.5l10 4l-10 4l10 4l-5 2.5V{RAIL["3V3"]}" stroke="#15191d" stroke-width="2" fill="none"/>'
             f'<circle cx="{rx}" cy="{RAIL["RX"]}" r="3.5" fill="#15191d"/><circle cx="{rx}" cy="{RAIL["3V3"]}" r="3.5" fill="#15191d"/>')
S.tx(rx + 8, by0 + 26, "RP 4.7 kΩ", "start", 9, True)
S.T["X5.RP.a"] = (rx, RAIL["RX"], "u", "X5"); S.T["X5.RP.b"] = (rx, RAIL["3V3"], "u", "X5")
S.links += [("X5.RP.a", "X5.RAIL_RX"), ("X5.RP.b", "X5.RAIL_3V3")]
S.tx(bx0, by0 + 112, "X5 · meter-bus board: D1–D3 Schottky 1N5819/BAT85, band towards the meter; RP pull-up 4.7 kΩ", "start", 11.5, True)

# bottom right: earth bar, UPS input socket, UPS, and the separate critical circuit
S.pebar("PE", 1880, 1300, ["X1", "S1", "S3", "S4", "X4", "DIN rail", "lamp shelf", "spare"])
S.socket("S1", 2230, 1300, "S1 · UPS input socket", "u")
S.box("UPS", 2230, 1420, 220, 100, "UPS 600 VA", "line-interactive", fill="#2a2d31", fg="#fff", stroke="#2a2d31")
S.svg.append('<path d="M2300 1420 V1360" stroke="#3b4148" stroke-width="7"/>')
S.tx(2308, 1404, "input plug → S1", "start", 10, c="#5b636b")
S.svg.append('<rect x="2475" y="1292" width="315" height="683" rx="8" fill="#fdf3f2" stroke="#b42318" stroke-width="2" stroke-dasharray="8 6"/>')
S.tx(2485, 1952, "UPS OUTPUT: a separate source,", "start", 11.5, True, "#b42318")
S.tx(2485, 1968, "live when the panel is off. Never join to X2.", "start", 11.5, True, "#b42318")
S.pzem("M2", 2500, 1330, "0x02", "critical-load meter", ttl_up=True)
S.strip("X4", 2500, 1640, ["L1", "L2", "N1", "N2", "PE"], "", [("L1", "L2", "#8a4b17"), ("N1", "N2", "#1f5fbf")], lab_side="none", name="X4")
S.tx(2500, 1812, "X4 · critical terminal (above)", "start", 11.5, True)
S.lamp_up("L8", 2700, 1640, "40 W critical", "#b42318")
S.svg.append('<path d="M2400 1520 V1790 H2660" stroke="#3b4148" stroke-width="12" fill="none" stroke-linejoin="round"/>')
S.tx(2408, 1560, "P2: plug in the", "start", 10, c="#5b636b"); S.tx(2408, 1574, "UPS outlet", "start", 10, c="#5b636b")
for k, x in (("L", 2517), ("N", 2585), ("PE", 2653)):
    S.reg("P2", k, x, 1784, "u", f"UPS output cord P2, {k} core")
wire("P2.L", "X4.L1b", "UL", [S.T["P2.L"][:2], S.T["X4.L1b"][:2]])
wire("P2.N", "X4.N1b", "UN", [S.T["P2.N"][:2], S.T["X4.N1b"][:2]])
wire("P2.PE", "X4.PEb", "PE", [S.T["P2.PE"][:2], S.T["X4.PEb"][:2]])

# =============================== WIRES ===============================
# supply chain (direct)
straight("X1.Lb", "F1.1", "L"); straight("X1.Nb", "F1.3", "N")
straight("F1.2", "Q1.1", "L"); straight("F1.4", "Q1.3", "N")
straight("Q1.2", "S0.11", "L"); straight("S0.12", "X0.L1t", "L")
straight("Q1.4", "X0.N1t", "N", [(91, 620), (159, 620)])
# main channel (corridor) wires: top parts face down, bottom parts face up
C = "main"
for a, b, k, *cond in [
    ("X0.L3b", "K1.R1.COM", "L"), ("X0.N3b", "K1.R2.COM", "N"), ("X0.L2b", "S4.L", "L"), ("X0.N2b", "S4.N", "N"),
    ("K1.R1.NO", "X2.L1b", "L"), ("K1.R2.NO", "X2.N1b", "N"), ("X2.N2b", "M1.VN", "N"),
    ("X2.L2b", "M1.VL", "L"),
    ("X2.L3b", "L1.L", "L"), ("L1.N", "X2.N3b", "N"), ("X2.L4b", "L2.L", "L"), ("L2.N", "X2.N4b", "N"),
    ("X2.L5b", "K1.R7.COM", "L"), ("K1.R7.NO", "L3.L", "L"), ("L3.N", "X2.N5b", "N"),
    ("X2.L6b", "K1.R8.COM", "L"), ("K1.R8.NO", "L4.L", "L"), ("L4.N", "X2.N6b", "N"),
    ("X2.L7b", "X3.L1b", "L"), ("X2.N7b", "M3.VN", "N"),
    ("X3.L2b", "M3.VL", "L"),
    ("X3.L3b", "K1.R4.COM", "L"), ("K1.R4.NO", "L5.L", "L"), ("L5.N", "X2.N8b", "N"),
    ("X3.L4b", "K1.R5.COM", "L"), ("K1.R5.NO", "L6.L", "L"), ("L6.N", "X2.N9b", "N"),
    ("X3.L5b", "K1.R6.COM", "L"), ("K1.R6.NO", "S3.L", "L"), ("S3.N", "X2.N10b", "N"),
    ("X2.L8b", "K1.R3.COM", "L"), ("K1.R3.NO", "S1.L", "L"), ("S1.N", "X2.N11b", "N"),
    ("S1.PE", "PE.2", "PE"), ("S3.PE", "PE.3", "PE"), ("S4.PE", "PE.4", "PE"), ("DIN.E", "PE.6", "PE"), ("SHELF.E", "PE.7", "PE"),
    *[(f"{m}.{p}", f"X5.{m}_{p}", {"5V": "V3", "GND": "G"}.get(p, "S")) for m in ("M1", "M2", "M3") for p in ("5V", "RX", "TX", "GND")],
]:
    wire(a, b, k, cond=cond[0] if cond else None, corridor=C)
wire("X1.PEb", "PE.1", "PE", corridor=C, pre_a=[(125, 150), (318, 150)])
wire("X4.PEt", "PE.5", "PE", corridor=C, pre_a=[(2653, 1612), (2783, 1612)], )
# critical circuit, its own small channel inside the red box
for a, b, k, *cond in [("X4.L1t", "L8.L", "UL"), ("L8.N", "X4.N1t", "UN"), ("X4.N2t", "M2.VN", "UN"),
                       ("X4.L2t", "M2.VL", "UL")]:
    wire(a, b, k, cond=cond[0] if cond else None, corridor="crit")
# relay coil supply
straight("K1.JDGND", "G1.M", "G"); straight("K1.JDVCC", "G1.P", "V5")
# relay inputs -> ESP32 (crossing-free order, matches RELAY_PIN in firmware)
hdr = {p: S.T[f"K1.{p}"][1] for p in ["GND", "IN1", "IN2", "IN3", "IN4", "IN5", "IN6", "IN7", "IN8", "VCC"]}
esp = lambda p: S.T[f"U1.{p}"][1]
straight("K1.GND", "U1.GND2", "G", [(980, hdr["GND"]), (980, 1420), (1240, 1420), (1240, esp("GND2"))])
for inn, pin, cx in (("IN1", "G4", 965), ("IN2", "G5", 950), ("IN3", "G6", 935), ("IN4", "G7", 920), ("IN5", "G15", 905),
                     ("IN6", "G16", 890), ("IN7", "G17", 875), ("IN8", "G18", 860)):
    straight(f"K1.{inn}", f"U1.{pin}", "S", [(cx, hdr[inn]), (cx, esp(pin))])
straight("K1.VCC", "U1.VIN", "V5", [(845, hdr["VCC"]), (845, esp("VIN"))])
# buttons (internal pull-ups) and their GND chain
straight("U1.G1", "B1.1", "S", [(1300, esp("G1")), (1300, S.T["B1.1"][1])]); straight("U1.G2", "B2.1", "S", [(1290, esp("G2")), (1290, S.T["B2.1"][1])]); straight("U1.G42", "B3.1", "S", [(1320, esp("G42")), (1320, S.T["B3.1"][1])])
straight("B1.2", "B2.2", "G", [(1420, 1510), (1420, 1585)])
straight("B2.2", "B3.2", "G", [(1420, 1585), (1420, 1705)])
straight("B3.2", "X5.BGND", "G", [(1430, 1705)])
# ESP32 -> meter-bus board
straight("U1.GND", "X5.EGND", "G", [(1004, esp("GND")), (1004, 1873), (1150, 1873)])
straight("U1.3V3", "X5.E3V3", "V3", [(1008, esp("3V3")), (1008, 1430), (1255, 1430)])
straight("U1.RX2", "X5.ERX", "S", [(1280, esp("RX2"))])
straight("U1.TX2", "X5.ETX", "S", [(1305, esp("TX2"))])

# =============================== ROUTING ===============================
def stub(t, n=16):
    x, y, d, _ = S.T[t]
    return (x + {"l": -n, "r": n}.get(d, 0), y + {"u": -n, "d": n}.get(d, 0))

CORR = {"main": (968, 1276), "crit": (1495, 1605)}
for cname, (y0, y1) in CORR.items():
    ws = [w for w in WIRES if w["corridor"] == cname]
    # entry x of each wire end into the channel
    for w in ws:
        w["xa"] = (w["pre_a"][-1][0] if w["pre_a"] else S.T[w["a"]][0])
        w["xb"] = S.T[w["b"]][0]
    # interval packing (left-edge algorithm), 30 px clearance between wires on one track
    ws.sort(key=lambda w: min(w["xa"], w["xb"]))
    tracks = []
    for w in ws:
        lo, hi = sorted((w["xa"], w["xb"]))
        for i, end in enumerate(tracks):
            if lo > end + 30:
                tracks[i] = hi; w["track"] = i; break
        else:
            tracks.append(hi); w["track"] = len(tracks) - 1
    step = (y1 - y0) / max(len(tracks), 1)
    step = min(step, 10)
    for w in ws:
        ty = y0 + 6 + w["track"] * step
        pa = [S.T[w["a"]][:2], *(w["pre_a"] or [])]
        pts = pa + [(w["xa"], ty), (w["xb"], ty), S.T[w["b"]][:2]]
        w["pts"] = pts
    print(cname, "tracks:", len(tracks), "step", step)

# simplify points (drop duplicates / collinear)
for w in WIRES:
    p = [tuple(map(float, q)) for q in w["pts"]]
    out = [p[0]]
    for q in p[1:]:
        if q != out[-1]:
            out.append(q)
    simp = [out[0]]
    for i in range(1, len(out) - 1):
        a, b, c = simp[-1], out[i], out[i + 1]
        if (a[0] == b[0] == c[0]) or (a[1] == b[1] == c[1]):
            continue
        simp.append(b)
    simp.append(out[-1])
    w["pts"] = simp

# build order: the manual's modules, in the order the wires are fitted
MODULES = [
 ("1", "ESP32-S3 to relay board", [("K1.GND","U1.GND2"),("K1.IN1","U1.G4"),("K1.IN2","U1.G5"),("K1.IN3","U1.G6"),("K1.IN4","U1.G7"),("K1.IN5","U1.G15"),
        ("K1.IN6","U1.G16"),("K1.IN7","U1.G17"),("K1.IN8","U1.G18"),("K1.VCC","U1.VIN"),("K1.JDGND","G1.M"),("K1.JDVCC","G1.P")]),
 ("2", "Override buttons", [("U1.G1","B1.1"),("U1.G2","B2.1"),("U1.G42","B3.1"),("B1.2","B2.2"),("B2.2","B3.2"),("B3.2","X5.BGND")]),
 ("3", "Meter bus X5", [("U1.GND","X5.EGND"),("U1.3V3","X5.E3V3"),("U1.RX2","X5.ERX"),("U1.TX2","X5.ETX"),
        *[(f"{m}.{p}", f"X5.{m}_{p}") for m in ("M1","M2","M3") for p in ("5V","RX","TX","GND")]]),
 ("4", "Supply and protection", [("CORD.L","X1.Lt"),("CORD.N","X1.Nt"),("CORD.PE","X1.PEt"),("X1.Lb","F1.1"),("X1.Nb","F1.3"),("F1.2","Q1.1"),("F1.4","Q1.3"),
        ("Q1.2","S0.11"),("S0.12","X0.L1t"),("Q1.4","X0.N1t"),("X0.L2b","S4.L"),("X0.N2b","S4.N")]),
 ("5", "Breaker relays, meter M1, feeder bus X2", [("X0.L3b","K1.R1.COM"),("X0.N3b","K1.R2.COM"),("K1.R1.NO","X2.L1b"),("K1.R2.NO","X2.N1b"),
        ("X2.N2b","M1.VN"),("X2.L2b","M1.VL")]),
 ("6", "Lamps L1 to L4", [("X2.L3b","L1.L"),("L1.N","X2.N3b"),("X2.L4b","L2.L"),("L2.N","X2.N4b"),("X2.L5b","K1.R7.COM"),("K1.R7.NO","L3.L"),("L3.N","X2.N5b"),
        ("X2.L6b","K1.R8.COM"),("K1.R8.NO","L4.L"),("L4.N","X2.N6b")]),
 ("7", "Household groups (Tier 3)", [("X2.L7b","X3.L1b"),("X2.N7b","M3.VN"),("X3.L2b","M3.VL"),("X3.L3b","K1.R4.COM"),("K1.R4.NO","L5.L"),
        ("L5.N","X2.N8b"),("X3.L4b","K1.R5.COM"),("K1.R5.NO","L6.L"),("L6.N","X2.N9b"),("X3.L5b","K1.R6.COM"),("K1.R6.NO","S3.L"),("S3.N","X2.N10b")]),
 ("8", "UPS and critical load", [("X2.L8b","K1.R3.COM"),("K1.R3.NO","S1.L"),("S1.N","X2.N11b"),("P2.L","X4.L1b"),("P2.N","X4.N1b"),("P2.PE","X4.PEb"),
        ("X4.L1t","L8.L"),("L8.N","X4.N1t"),("X4.N2t","M2.VN"),("X4.L2t","M2.VL")]),
 ("9", "Earth", [("X1.PEb","PE.1"),("S1.PE","PE.2"),("S3.PE","PE.3"),("S4.PE","PE.4"),("X4.PEt","PE.5"),("DIN.E","PE.6"),("SHELF.E","PE.7")]),
]
pos = {}
for mi, (_, _, pairs) in enumerate(MODULES):
    for j, pr in enumerate(pairs):
        pos[pr] = (mi, j)
for w in WIRES:
    k = (w["a"], w["b"])
    assert k in pos, f"wire {k} not in any module"
    w["module"] = MODULES[pos[k][0]][0]
assert len(pos) == len(WIRES), "module list and wires differ"
WIRES.sort(key=lambda w: pos[(w["a"], w["b"])])
# numbering
order = {"L": "W", "N": "W", "PE": "E", "UL": "U", "UN": "U", "G": "C", "V5": "C", "V3": "C", "S": "C"}
cnt = {"W": 0, "E": 0, "U": 0, "C": 0}
for w in WIRES:
    p = order[w["kind"]]; cnt[p] += 1; w["id"] = f"{p}{cnt[p]:02d}"

# =============================== VALIDATION ===============================
errors, notes = [], []
# --- geometry
for w in WIRES:
    pts = w["pts"]
    if tuple(pts[0]) != tuple(map(float, S.T[w["a"]][:2])) or tuple(pts[-1]) != tuple(map(float, S.T[w["b"]][:2])):
        errors.append(f"{w['id']}: does not start/end on its terminals")
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if x1 != x2 and y1 != y2:
            errors.append(f"{w['id']}: diagonal segment {x1,y1}->{x2,y2}")
segs = []
for w in WIRES:
    for (x1, y1), (x2, y2) in zip(w["pts"], w["pts"][1:]):
        segs.append((w, (x1, y1), (x2, y2)))
term_pts = {}
for k, (x, y, d, c) in S.T.items():
    term_pts.setdefault((float(x), float(y)), []).append(k)
def overlap(s1, s2):
    (_, a1, a2), (_, b1, b2) = s1, s2
    if a1[0] == a2[0] == b1[0] == b2[0]:
        lo, hi = max(min(a1[1], a2[1]), min(b1[1], b2[1])), min(max(a1[1], a2[1]), max(b1[1], b2[1]))
        return hi - lo > 0.5, (a1[0], lo, hi, "v")
    if a1[1] == a2[1] == b1[1] == b2[1]:
        lo, hi = max(min(a1[0], a2[0]), min(b1[0], b2[0])), min(max(a1[0], a2[0]), max(b1[0], b2[0]))
        return hi - lo > 0.5, (a1[1], lo, hi, "h")
    return False, None
shared_ok = 0
for i in range(len(segs)):
    for j in range(i + 1, len(segs)):
        if segs[i][0] is segs[j][0]:
            continue
        ov, info = overlap(segs[i], segs[j])
        if ov:
            wi, wj = segs[i][0], segs[j][0]
            common = {wi["a"], wi["b"]} & {wj["a"], wj["b"]}
            # allowed only for a daisy-chain sharing one terminal and the short stub next to it
            if common and (info[2] - info[1]) <= 26:
                shared_ok += 1; continue
            errors.append(f"overlap {wi['id']} / {wj['id']} at {info}")
# pass-through
for w in WIRES:
    own = {S.T[w["a"]][3], S.T[w["b"]][3]}
    for (x1, y1), (x2, y2) in zip(w["pts"], w["pts"][1:]):
        for cid, (bx, by, bw, bh) in S.bodies.items():
            if cid in own:
                continue
            ax0, ax1 = sorted((x1, x2)); ay0, ay1 = sorted((y1, y2))
            if ax1 > bx + 1 and ax0 < bx + bw - 1 and ay1 > by + 1 and ay0 < by + bh - 1:
                errors.append(f"{w['id']} ({w['a']}→{w['b']}) passes through {cid}")
# terminal usage
use = {}
for w in WIRES:
    for t in (w["a"], w["b"]):
        use[t] = use.get(t, 0) + 1
multi = {t: n for t, n in use.items() if n > 1}
ALLOWED_MULTI = {"B2.2": 2, "B3.2": 2}
for t, n in multi.items():
    if ALLOWED_MULTI.get(t) != n:
        errors.append(f"terminal {t} has {n} wires")
# --- connectivity
parent = {}
def find(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        parent[x] = parent[parent[x]]; x = parent[x]
    return x
def union(a, b): parent[find(a)] = find(b)
for w in WIRES: union(w["a"], w["b"])
for a, b in S.links: union(a, b)
union("U1.GND", "U1.GND2")      # the DevKit's two GND pins are the same copper
nets = {}
for t in list(parent):
    nets.setdefault(find(t), set()).add(t)
derived = [n for n in nets.values() if len(n) > 1]

def X(c, pos, tb=("t", "b")): return {f"{c}.{p}{s}" for p in pos for s in tb}
L8s = [f"L{i}" for i in range(1, 9)]; N11 = [f"N{i}" for i in range(1, 12)]
EXPECTED = {
    "supply L": {"CORD.L", *X("X1", ["L"]), "F1.1"}, "supply N": {"CORD.N", *X("X1", ["N"]), "F1.3"},
    "MCB→RCCB L": {"F1.2", "Q1.1"}, "MCB→RCCB N": {"F1.4", "Q1.3"}, "RCCB→E-stop": {"Q1.2", "S0.11"},
    "aux L (X0)": {"S0.12", *X("X0", ["L1", "L2", "L3"]), "K1.R1.COM", "S4.L"},
    "aux N (X0)": {"Q1.4", *X("X0", ["N1", "N2", "N3"]), "K1.R2.COM", "S4.N"},
    "feeder L (X2, X3)": {"K1.R1.NO", *X("X2", L8s), "M1.VL", "L1.L", "L2.L", "K1.R7.COM", "K1.R8.COM", "K1.R3.COM",
                          *X("X3", ["L1", "L2", "L3", "L4", "L5"]), "M3.VL", "K1.R4.COM", "K1.R5.COM", "K1.R6.COM"},
    "feeder N (X2)": {"K1.R2.NO", *X("X2", N11), "M1.VN", "L1.N", "L2.N", "L3.N", "L4.N", "M3.VN", "L5.N", "L6.N", "S3.N", "S1.N"},
    "R7 → L3": {"K1.R7.NO", "L3.L"}, "R8 → L4": {"K1.R8.NO", "L4.L"},
    "R4 → L5": {"K1.R4.NO", "L5.L"}, "R5 → L6": {"K1.R5.NO", "L6.L"}, "R6 → S3": {"K1.R6.NO", "S3.L"}, "R3 → UPS input": {"K1.R3.NO", "S1.L"},
    "earth": {"CORD.PE", *X("X1", ["PE"]), *{f"PE.{i}" for i in range(1, 9)}, "S1.PE", "S3.PE", "S4.PE", *X("X4", ["PE"]), "P2.PE", "DIN.E", "SHELF.E"},
    "UPS out L (X4)": {"P2.L", *X("X4", ["L1", "L2"]), "M2.VL", "L8.L"},
    "UPS out N (X4)": {"P2.N", *X("X4", ["N1", "N2"]), "M2.VN", "L8.N"},
    "coil 0 V": {"K1.JDGND", "G1.M"}, "coil +5 V": {"K1.JDVCC", "G1.P"},
    "logic GND": {"K1.GND", "U1.GND", "U1.GND2", "B1.2", "B2.2", "B3.2", "X5.EGND", "X5.BGND", "X5.RAIL_GND",
                  *{f"X5.{m}_GND" for m in ("M1", "M2", "M3")}, *{f"{m}.GND" for m in ("M1", "M2", "M3")}},
    "relay VCC 5 V": {"K1.VCC", "U1.VIN"},
    "3.3 V": {"U1.3V3", "X5.E3V3", "X5.RAIL_3V3", "X5.RP.b", *{f"X5.{m}_5V" for m in ("M1", "M2", "M3")}, *{f"{m}.5V" for m in ("M1", "M2", "M3")}},
    "UART RX line": {"U1.RX2", "X5.ERX", "X5.RAIL_RX", "X5.RP.a", "X5.D1.A", "X5.D2.A", "X5.D3.A"},
    "UART TX line": {"U1.TX2", "X5.ETX", "X5.RAIL_TX", *{f"X5.{m}_RX" for m in ("M1", "M2", "M3")}, *{f"{m}.RX" for m in ("M1", "M2", "M3")}},
    **{f"{m} TX → D{m[1]}": {f"{m}.TX", f"X5.{m}_TX", f"X5.D{m[1]}.K"} for m in ("M1", "M2", "M3")},
    "B1": {"U1.G1", "B1.1"}, "B2": {"U1.G2", "B2.1"}, "B3": {"U1.G42", "B3.1"},
}
# relay inputs from firmware
ino = (Path(__file__).resolve().parents[1] / "firmware" / "gridsetu_edge" / "gridsetu_edge.ino").read_text()
rp = [int(v) for v in re.search(r"RELAY_PIN\[8\] = \{([^}]*)\}", ino).group(1).split(",")]
bp = [int(v) for v in re.search(r"BTN_PIN\[3\] = \{([^}]*)\}", ino).group(1).split(",")]
gp2pin = {v: k for k, v in GPIO.items()}
for i, g in enumerate(rp):
    EXPECTED[f"IN{i+1} (GPIO {g})"] = {f"K1.IN{i+1}", f"U1.{gp2pin[g]}"}
fw = {"RELAY_PIN": rp, "BTN_PIN": bp,
      "buttons_match": [f"U1.{gp2pin[g]}" for g in bp] == ["U1.G1", "U1.G2", "U1.G42"]}
if not fw["buttons_match"]:
    errors.append("button pins in the drawing differ from BTN_PIN in the firmware")
for m, a in (("m1", "0x01"), ("m2", "0x02"), ("m3", "0x03")):
    if not re.search(rf"PZEM004Tv30 {m}\(Serial2, PZEM_RX, PZEM_TX, {a}\)", ino):
        errors.append(f"firmware address of {m} is not {a}")
if not re.search(r"PZEM_RX = 40, PZEM_TX = 41", ino):
    errors.append("firmware UART pins are not RX2=16, TX2=17")
exp_sets = {k: frozenset(v) for k, v in EXPECTED.items()}
der_sets = {frozenset(n) for n in derived}
missing = [k for k, v in exp_sets.items() if v not in der_sets]
extra = [sorted(n) for n in der_sets if n not in set(exp_sets.values())]
for k in missing:
    want = exp_sets[k]
    near = [sorted(n) for n in der_sets if n & want]
    errors.append(f"net '{k}' not as intended; drawing has {near}")
for n in extra:
    errors.append(f"unexpected net in drawing: {n}")
# isolation and short-circuit rules
feeder = exp_sets["feeder L (X2, X3)"] | exp_sets["feeder N (X2)"] | exp_sets["aux L (X0)"] | exp_sets["aux N (X0)"]
for n in der_sets:
    if n & {"P2.L", "P2.N"} and n & feeder:
        errors.append("UPS output joined to the feeder side")
    if any(t.endswith(".L") or ".L" in t for t in n) and False:
        pass
for k, v in exp_sets.items():
    pass
lnet = [k for k in EXPECTED if "N" not in k.split()[-1]]
# every L-type net must not contain an N-named terminal of the same circuit (catches L–N shorts)
for n in der_sets:
    hasL = any(re.search(r"\.(L\d*[tb]?|Lout|Lin|L)$", t) for t in n)
    hasN = any(re.search(r"\.(N\d*[tb]?|N)$", t) for t in n)
    if hasL and hasN:
        errors.append(f"possible L–N short: {sorted(n)}")

report = {"wires": len(WIRES), "by_type": cnt, "terminals_drawn": len(S.T), "nets_checked": len(EXPECTED),
          "nets_matching": len(EXPECTED) - len(missing), "firmware": fw, "shared_daisy_chain_stubs": shared_ok,
          "errors": errors}
Path("validation.json").write_text(json.dumps(report, indent=2)); Path("expected_nets.json").write_text(json.dumps({k: sorted(v) for k, v in EXPECTED.items()}, indent=0)); Path("links.json").write_text(json.dumps(S.links + [["U1.GND","U1.GND2"]]))
print(json.dumps({k: v for k, v in report.items() if k != "errors"}, indent=1))
print("ERRORS:", len(errors)); [print(" -", e) for e in errors[:60]]

# =============================== RENDER ===============================
def tag(x, y, text, col, vertical):
    if vertical:
        return (f'<g class="ft" data-w="{text}"><rect x="{x-7.5}" y="{y-17}" width="15" height="34" rx="3" fill="#fff" stroke="{col}" stroke-width="1.4"/>'
                f'<text x="{x}" y="{y}" transform="rotate(-90 {x} {y})" text-anchor="middle" dy="3.3" font-size="9" font-weight="600" font-family="IBM Plex Mono,monospace">{text}</text></g>')
    return (f'<g class="ft" data-w="{text}"><rect x="{x-17}" y="{y-7.5}" width="34" height="15" rx="3" fill="#fff" stroke="{col}" stroke-width="1.4"/>'
            f'<text x="{x}" y="{y+3.3}" text-anchor="middle" font-size="9" font-weight="600" font-family="IBM Plex Mono,monospace">{text}</text></g>')

wsvg, tsvg = [], []
for w in WIRES:
    col = KIND[w["kind"]][0]
    d = "M" + " L".join(f"{x:g} {y:g}" for x, y in w["pts"])
    dash = ' stroke-dasharray="9 6"' if w["cond"] else ""
    wsvg.append(f'<g class="wire" data-w="{w["id"]}"><path d="{d}" stroke="#fff" stroke-width="6" fill="none" opacity=".9"/>'
                f'<path d="{d}" stroke="{col}" stroke-width="2.6" fill="none" stroke-linejoin="round"{dash}/>'
                + (f'<path d="{d}" stroke="#f2d230" stroke-width="2.6" fill="none" stroke-dasharray="6 6"/>' if w["kind"] == "PE" else "")
                + (f'<path d="{d}" stroke="#d1242f" stroke-width="2.6" fill="none" stroke-dasharray="3 14"/>' if w["kind"] in ("UL", "UN") else "")
                + '</g>')
    # ferrule tags at both ends, on the first straight run away from the terminal
    for end in (0, -1):
        pts = w["pts"] if end == 0 else w["pts"][::-1]
        (x1, y1), (x2, y2) = pts[0], pts[1]
        L = abs(x2 - x1) + abs(y2 - y1)
        if L < 30:
            if len(pts) > 2:
                (x1, y1), (x2, y2) = pts[1], pts[2]; L = abs(x2 - x1) + abs(y2 - y1); off = min(24, L / 2)
            else:
                off = L / 2
        else:
            off = 26 if L > 52 else L / 2
        ux, uy = (x2 - x1) / L if L else 0, (y2 - y1) / L if L else 0
        tsvg.append(tag(x1 + ux * off, y1 + uy * off, w["id"], col, x1 == x2))
        if len(w["pts"]) == 2 and L < 60:
            break

legend = [("L", "L (live), 1.0 mm² brown"), ("N", "N (neutral), 1.0 mm² blue"), ("PE", "earth, 1.5 mm² green-yellow"),
          ("UL", "UPS output, red sleeve"), ("G", "GND jumper"), ("V5", "+5 V jumper"), ("V3", "+3.3 V jumper"), ("S", "signal jumper")]
leg = ['<g font-family="IBM Plex Sans,system-ui,sans-serif">']
lx, ly = 470, 90
leg.append(f'<rect x="{lx-10}" y="{ly-30}" width="760" height="300" rx="8" fill="#fff" stroke="#15191d" stroke-width="1.5"/>')
leg.append(f'<text x="{lx}" y="{ly}" font-size="18" font-weight="700">GridSetu bench · complete wiring diagram</text>')
leg.append(f'<text x="{lx}" y="{ly+20}" font-size="12" fill="#5b636b">Scale 1:1000 power, 60× time · sheet 1 of 1 · rev C · 13 Dec 2026</text>')
for i, (k, t) in enumerate(legend):
    x = lx + (i % 2) * 360; y = ly + 48 + (i // 2) * 22
    col = KIND[k][0]
    leg.append(f'<line x1="{x}" y1="{y-4}" x2="{x+34}" y2="{y-4}" stroke="{col}" stroke-width="3"/>')
    if k == "PE": leg.append(f'<line x1="{x}" y1="{y-4}" x2="{x+34}" y2="{y-4}" stroke="#f2d230" stroke-width="3" stroke-dasharray="6 6"/>')
    if k == "UL": leg.append(f'<line x1="{x}" y1="{y-4}" x2="{x+34}" y2="{y-4}" stroke="#d1242f" stroke-width="3" stroke-dasharray="3 10"/>')
    leg.append(f'<text x="{x+44}" y="{y}" font-size="12">{esc(t)}</text>')
yy = ly + 148
for t in ["W·E·U·C nn = ferrule number, printed at both ends of every wire. Dashed = fit only if check B6 says so.",
          "Lines that cross without a dot are not connected. Only screws, pins and dots are connections.",
          "DIN parts: supply in at the top screws, out at the bottom. Relays: mains to COM, load from NO; NC unused.",
          "PZEM screw order differs between batches: identify I in / I out / V·L / V·N with check B6 first.",
          f"Checked by computer: {len(EXPECTED)} nets, {len(WIRES)} wires, firmware pins, overlaps, isolation: "
          + ("0 errors." if not errors else f"{len(errors)} errors.")]:
    leg.append(f'<text x="{lx}" y="{yy}" font-size="12">{esc(t)}</text>'); yy += 20
leg.append("</g>")
nt = ['<g font-family="IBM Plex Sans,system-ui,sans-serif">']
tx0, ty0 = 1300, 60
nt.append(f'<rect x="{tx0-10}" y="{ty0-30}" width="1480" height="{40 + 22 * 18}" rx="8" fill="#fff" stroke="#15191d" stroke-width="1.5"/>')
nt.append(f'<text x="{tx0}" y="{ty0}" font-size="16" font-weight="700">Connectivity check · {len(EXPECTED) - len(missing)} of {len(EXPECTED)} nets in this drawing match the design ' + ("✓" if not errors else "✗") + '</text>')
short = lambda t: t.replace("CORD.", "cord ").replace("RAIL_", "").replace(".", ":")
for i, (k, v) in enumerate(EXPECTED.items()):
    col, row = divmod(i, 17)
    x, y = tx0 + col * 490, ty0 + 26 + row * 22
    ok = frozenset(v) in der_sets
    mem = sorted(v, key=lambda t: (t.split(".")[0], t))
    mtxt = ", ".join(short(t) for t in mem[:5]) + (f" … +{len(mem)-5}" if len(mem) > 5 else "")
    nt.append(f'<text x="{x}" y="{y}" font-size="11.5"><tspan font-weight="600" fill="{"#0f7a3d" if ok else "#b42318"}">{"✓" if ok else "✗"} {esc(k)}</tspan>'
              f'<tspan fill="#5b636b"> · {esc(mtxt)}</tspan></text>')
nt.append("</g>")
leg += nt
# CT rings: the meter's ring sits on its live wire (drawn on the wire's longest straight run)
CT = {("K1.R1.NO", "X2.L1b"): "M1", ("X2.L7b", "X3.L1b"): "M3", ("X4.L1t", "L8.L"): "M2"}
ringsvg = []
for w in WIRES:
    w["ct"] = CT.get((w["a"], w["b"]))
    if not w["ct"]:
        continue
    mx, my = S.T[f'{w["ct"]}.VL'][0], S.T[f'{w["ct"]}.VL'][1] + 70     # just below the meter's screws
    def free(px, py):
        for (bx, by, bw, bh) in S.bodies.values():
            if bx - 40 <= px <= bx + bw + 40 and by - 40 <= py <= by + bh + 40:
                return False
        return all(abs(px - tx_) + abs(py - ty_) > 45 for (tx_, ty_, *_r) in S.T.values())
    cands = []
    for (x1, y1), (x2, y2) in zip(w["pts"], w["pts"][1:]):
        L = abs(x2 - x1) + abs(y2 - y1)
        for k in range(30, int(L) - 29, 10):
            t = k / L; px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            if free(px, py):
                cands.append(((px - mx) ** 2 + (py - my) ** 2, px, py, y1 == y2))
    assert cands, w["ct"]
    _, cx, cy, horiz = min(cands)
    rx, ry = (7, 17) if horiz else (17, 7)
    ringsvg.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx+3}" ry="{ry+3}" fill="none" stroke="#15191d" stroke-width="5"/>'
                   f'<rect x="{cx + (14 if horiz else 24)}" y="{cy - (34 if horiz else 10)}" width="86" height="18" rx="4" fill="#15191d"/>'
                   f'<text x="{cx + (57 if horiz else 67)}" y="{cy - (21 if horiz else -3)}" font-size="11" font-weight="700" fill="#fff" text-anchor="middle">{w["ct"]} CT ring</text>')
assert len(ringsvg) == 3, "every meter needs its CT wire"
# channel labels
chan = ''
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="IBM Plex Sans,system-ui,sans-serif">'
       f'<rect width="{W}" height="{H}" fill="#fbfaf7"/><rect x="6" y="6" width="{W-12}" height="{H-12}" fill="none" stroke="#15191d" stroke-width="2"/>'
       + chan + "".join(S.svg) + "".join(wsvg) + "".join(ringsvg) + "".join(S.top) + "".join(tsvg) + "".join(leg) + "</svg>")
Path("wiring_sheet.svg").write_text(svg)
# wire list for the page
Path("wirekeys.json").write_text(json.dumps(MODULES and [{"id": w["id"], "a": w["a"], "b": w["b"], "kind": w["kind"], "cond": w["cond"], "module": w["module"], "ct": w.get("ct"), "from": S.desc[w["a"]], "to": S.desc[w["b"]], "pts": w["pts"]} for w in WIRES], indent=0)); Path("wirelist.json").write_text(json.dumps([{"id": w["id"], "from": S.desc[w["a"]], "to": S.desc[w["b"]], "kind": KIND[w["kind"]][1],
                                              "cond": w["cond"]} for w in sorted(WIRES, key=lambda w: (w["id"][0], int(w["id"][1:])))], indent=1))
sys.exit(1 if errors else 0)
