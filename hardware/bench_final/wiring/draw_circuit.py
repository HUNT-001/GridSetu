"""Complete circuit diagram for the bench as built: ESP32-S3, PZEM 100 A with CT rings, barrier-strip X0,
breadboard meter bus, lab UPS socket in place of a UPS. Every wire is drawn from the validated wire list
(wirekeys.json in this folder) and the script fails unless each of the 87 wires is drawn exactly once."""
import html, json, sys
from pathlib import Path

WK = [w for w in json.loads((Path(__file__).parent / "wirekeys.json").read_text()) if w["id"] not in ("W40", "W41", "W42")]  # R3 spare: not fitted
BYPAIR = {}
for w in WK:
    BYPAIR[(w["a"], w["b"])] = w
    BYPAIR[(w["b"], w["a"])] = w
E = html.escape
COL = {"L": "#8a4b17", "N": "#1f5fbf", "PE": "#3d9a46", "UL": "#8a4b17", "UN": "#1f5fbf",
       "G": "#15191d", "V5": "#d7263d", "V3": "#e8890c", "S": "#0f766e"}


class D:
    def __init__(s, w, h):
        s.w, s.h, s.el, s.top, s.drawn = w, h, [], [], []

    def t(s, x, y, txt, size=12, bold=False, anchor="start", col="#15191d", top=False):
        el = (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" text-anchor="{anchor}" '
              f'fill="{col}">{E(txt)}</text>')
        (s.top if top else s.el).append(el)

    def box(s, x, y, w, h, fill="#f3f4f6", stroke="#8a9097", rx=6, dash=None, sw=1.5):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        s.el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def line(s, pts, col, wdt=2.5, dash=None, top=False):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        p = " ".join(f"{x},{y}" for x, y in pts)
        (s.top if top else s.el).append(f'<polyline points="{p}" fill="none" stroke="{col}" stroke-width="{wdt}" stroke-linejoin="round"{d}/>')

    def dot(s, x, y, col="#15191d", r=4):
        s.top.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{col}"/>')

    def term(s, x, y):
        s.top.append(f'<circle cx="{x}" cy="{y}" r="4.5" fill="#fff" stroke="#15191d" stroke-width="1.6"/>')

    def wire(s, a, b, pts, tag=None):
        w = BYPAIR.get((a, b))
        assert w, f"not in wire list: {a} - {b}"
        s.drawn.append(w["id"])
        col = COL[w["kind"]]
        s.line(pts, col, 3 if w["kind"] in ("L", "N", "UL", "UN", "PE") else 2.4, "7 4" if w["kind"] == "PE" else None)
        if w["kind"] in ("UL", "UN"):
            s.line(pts, "#d7263d", 1, "2 6")
        s.term(*pts[0]); s.term(*pts[-1])
        if tag is None:
            segs = list(zip(pts, pts[1:]))
            (x1, y1), (x2, y2) = max(segs, key=lambda g: abs(g[1][0] - g[0][0]) + abs(g[1][1] - g[0][1]))
            tag = ((x1 + x2) / 2, (y1 + y2) / 2)
        tx, ty = tag
        s.top.append(f'<rect x="{tx-17}" y="{ty-9}" width="34" height="18" rx="9" fill="#fff" stroke="{col}" stroke-width="1.6"/>'
                     f'<text x="{tx}" y="{ty+4.5}" font-size="11" font-weight="700" text-anchor="middle" fill="#15191d">{w["id"]}</text>')

    def ring(s, x, y, vertical_wire, label, lead_to, lab_at=None, lab_anchor=None):
        rx, ry = (18, 7) if vertical_wire else (7, 18)
        lx, ly = lead_to
        s.line([(x - 3, y), (lx, ly - 4)] if vertical_wire else [(x, y - 3), (lx, ly)], "#c62828", 1.8, top=True)
        s.line([(x + 3, y), (lx, ly + 4)] if vertical_wire else [(x, y + 3), (lx, ly + 6)], "#15191d", 1.8, top=True)
        s.top.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="none" stroke="#15191d" stroke-width="5"/>')
        lx_, ly_ = lab_at or (x + (24 if vertical_wire else 0), y - (14 if vertical_wire else 26))
        s.t(lx_, ly_, label, 11.5, True, lab_anchor or ("start" if vertical_wire else "middle"), top=True)

    def switch(s, x, y1, y2, name):
        s.term(x, y1); s.term(x, y2)
        s.line([(x, y1 + 5), (x - 14, y2 - 8)], "#15191d", 2.4, top=True)
        s.t(x + 10, (y1 + y2) / 2 + 4, name, 11.5, True, top=True)
        s.t(x + 10, y1 + 4, "COM", 9.5, col="#5b636b", top=True); s.t(x + 10, y2 + 4, "NO", 9.5, col="#5b636b", top=True)

    def lamp(s, x, yL, yN, name, watts, col="#b8860b"):
        cy = (yL + yN) / 2
        s.line([(x, yL), (x, cy - 18)], "#15191d", 2); s.line([(x, cy + 18), (x, yN)], "#15191d", 2)
        s.el.append(f'<circle cx="{x}" cy="{cy}" r="18" fill="#fff6d8" stroke="{col}" stroke-width="2.4"/>'
                    f'<path d="M{x-12.7} {cy-12.7}L{x+12.7} {cy+12.7}M{x+12.7} {cy-12.7}L{x-12.7} {cy+12.7}" stroke="{col}" stroke-width="2"/>')
        s.term(x, yL); s.term(x, yN)
        s.t(x + 24, cy - 2, name, 13, True); s.t(x + 24, cy + 14, watts, 10.5, col="#5b636b")

    def earth(s, x, y, a, b, label):
        """earth wire from terminal (x, y) to the PE bar, drawn as a stub to an earth symbol"""
        self_pts = [(x, y), (x, y + 26)]
        s.wire(a, b, self_pts, tag=(x + 30, y + 13))
        s.line([(x - 10, y + 26), (x + 10, y + 26)], "#3d9a46", 2.5); s.line([(x - 6, y + 31), (x + 6, y + 31)], "#3d9a46", 2.5)
        s.line([(x - 2, y + 36), (x + 2, y + 36)], "#3d9a46", 2.5)
        s.t(x + 14, y + 42, label, 9.5, col="#2b6b35")

    def svg(s, title):
        return (f'<svg viewBox="0 0 {s.w} {s.h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{E(title)}" '
                f'font-family="Inter,DejaVu Sans,Arial,sans-serif"><rect width="{s.w}" height="{s.h}" fill="#fbfaf7"/>'
                + "".join(s.el) + "".join(s.top) + "</svg>")


# ============================ POWER CIRCUIT ============================
P = D(2040, 1200)
P.t(30, 30, "Power circuit · 230 V · lines that cross without a dot are NOT connected", 15, True)
# lab socket and cord
P.box(30, 80, 100, 140, "#eef0f2"); P.t(80, 70, "Lab socket", 12, True, "middle"); P.t(80, 236, "normal, NOT UPS", 10.5, anchor="middle", col="#5b636b")
for k, y in (("L", 110), ("N", 150), ("PE", 190)):
    P.t(118, y + 4, k, 10, True, "end")
# X1
P.box(200, 85, 60, 125); P.t(230, 76, "X1", 12, True, "middle")
P.wire("CORD.L", "X1.Lt", [(130, 110), (200, 110)]); P.wire("CORD.N", "X1.Nt", [(130, 150), (200, 150)]); P.wire("CORD.PE", "X1.PEt", [(130, 190), (200, 190)])
# F1, Q1
for name, x, lab in (("F1", 330, "MCB 2-pole"), ("Q1", 470, "RCCB 30 mA")):
    P.box(x, 85, 70, 85, "#fff"); P.t(x + 35, 76, name, 12, True, "middle"); P.t(x + 35, 186, lab, 10, anchor="middle", col="#5b636b")
    P.t(x + 8, 106, "1", 9); P.t(x + 8, 146, "3", 9); P.t(x + 62, 106, "2", 9, anchor="end"); P.t(x + 62, 146, "4", 9, anchor="end")
P.wire("X1.Lb", "F1.1", [(260, 110), (330, 110)]); P.wire("X1.Nb", "F1.3", [(260, 150), (330, 150)])
P.wire("F1.2", "Q1.1", [(400, 110), (470, 110)]); P.wire("F1.4", "Q1.3", [(400, 150), (470, 150)])
# E-stop
P.box(610, 90, 70, 40, "#fde8e8", "#c62828"); P.t(645, 82, "S0 E-stop", 12, True, "middle"); P.t(645, 115, ".1 NC .2", 10, anchor="middle")
P.wire("Q1.2", "S0.11", [(540, 110), (610, 110)]); P.wire("S0.12", "X0.L1t", [(680, 110), (750, 110)])
P.wire("Q1.4", "X0.N1t", [(540, 150), (750, 150)])
# X0 barrier strip
P.box(750, 80, 60, 110); P.t(780, 72, "X0", 12, True, "middle")
P.t(640, 214, "X0 barrier strip: 1–3 = L1–L3,", 10, col="#5b636b"); P.t(640, 228, "4–6 = N1–N3, joined by jumpers", 10, col="#5b636b")
P.wire("X0.L2b", "S4.L", [(810, 95), (850, 95), (850, 40), (900, 40)])
P.wire("X0.N2b", "S4.N", [(810, 115), (865, 115), (865, 60), (900, 60)])
P.box(900, 25, 110, 50, "#fff"); P.t(955, 18, "S4 aux socket → G1 5 V adapter", 11, True, "middle")
P.earth(1010, 50, "S4.PE", "PE.4", "PE bar 4")
P.wire("X0.L3b", "K1.R1.COM", [(810, 155), (860, 155), (860, 260), (880, 260)], tag=(860, 200))
P.wire("X0.N3b", "K1.R2.COM", [(810, 175), (845, 175), (845, 300), (880, 300)], tag=(845, 250))
P.term(880, 260); P.term(880, 300)
P.line([(885, 260), (930, 248)], "#15191d", 2.4, top=True); P.line([(885, 300), (930, 288)], "#15191d", 2.4, top=True)
P.t(895, 242, "R1 (L)", 11, True, top=True); P.t(895, 322, "R2 (N)", 11, True, top=True)
# feeder: M1 ring on W14
P.wire("K1.R1.NO", "X2.L1b", [(940, 260), (1180, 260), (1180, 360)], tag=(1130, 260))
P.box(1010, 280, 120, 55, "#2b4a8a", "#2b4a8a"); P.t(1070, 302, "M1 · PZEM 100 A", 11, True, "middle", "#fff"); P.t(1070, 318, "0x01 feeder", 10, anchor="middle", col="#dbe4f5")
P.ring(1070, 260, False, "M1 CT ring", (1070, 280))
P.wire("K1.R2.NO", "X2.N1b", [(940, 300), (950, 300), (950, 900)])
P.t(1036, 350, "V·N", 9.5, True, "end"); P.t(1106, 350, "V·L", 9.5, True)
P.wire("X2.L2b", "M1.VL", [(1210, 360), (1210, 380), (1100, 380), (1100, 335)], tag=(1155, 380))
P.wire("X2.N2b", "M1.VN", [(1030, 900), (1030, 335)], tag=(1030, 620))
# buses
P.line([(1180, 360), (1660, 360)], "#8a4b17", 6); P.t(1190, 350, "X2 L bar (L1–L8 linked)", 11.5, True, col="#8a4b17")
P.line([(950, 900), (1985, 900)], "#1f5fbf", 6); P.t(1500, 924, "X2 N bar (N1–N11 linked)", 11.5, True, col="#1f5fbf")
for x in (1180, 1210, 1250, 1320, 1400, 1480, 1640):
    P.dot(x, 360, "#8a4b17", 5)
for x in (950, 1030, 1250, 1320, 1400, 1480, 1740, 1820, 1900, 1985):
    P.dot(x, 900, "#1f5fbf", 5)
# L1, L2
P.wire("X2.L3b", "L1.L", [(1250, 360), (1250, 610)]); P.lamp(1250, 610, 670, "L1", "100 W"); P.wire("L1.N", "X2.N3b", [(1250, 670), (1250, 900)])
P.wire("X2.L4b", "L2.L", [(1320, 360), (1320, 610)]); P.lamp(1320, 610, 670, "L2", "60 W"); P.wire("L2.N", "X2.N4b", [(1320, 670), (1320, 900)])
# L3, L4 via R7, R8
for x, rc, rn, lamp, watt, nb in ((1400, "K1.R7.COM", "K1.R7.NO", "L3", "40 W", "X2.N5b"), (1480, "K1.R8.COM", "K1.R8.NO", "L4", "60 W", "X2.N6b")):
    tap = {"L3": "X2.L5b", "L4": "X2.L6b"}[lamp]
    P.wire(tap, rc, [(x, 360), (x, 440)], tag=(x, 400)); P.switch(x, 440, 480, rc.split(".")[1])
    P.wire(rn, f"{lamp}.L", [(x, 480), (x, 610)]); P.lamp(x, 610, 670, lamp, watt); P.wire(f"{lamp}.N", nb, [(x, 670), (x, 900)])
# R3: spare relay, nothing connected
P.box(1545, 600, 64, 60, "#f7f7f5", "#9aa1a8", 6, "5 4"); P.t(1577, 626, "R3", 11, True, "middle", "#5b636b"); P.t(1577, 644, "spare", 10, anchor="middle", col="#5b636b")
# M3 branch and X3
P.wire("X2.L7b", "X3.L1b", [(1640, 360), (1640, 500)], tag=(1640, 470))
P.box(1665, 400, 120, 50, "#2b4a8a", "#2b4a8a"); P.t(1725, 421, "M3 · PZEM 100 A", 11, True, "middle", "#fff"); P.t(1725, 437, "0x03 groups", 10, anchor="middle", col="#dbe4f5")
P.ring(1640, 425, True, "M3 CT ring", (1665, 425), lab_at=(1632, 392), lab_anchor="end")
P.wire("X3.L2b", "M3.VL", [(1700, 500), (1700, 450)]); P.t(1706, 466, "V·L", 9.5, True)
P.wire("X2.N7b", "M3.VN", [(1785, 425), (1985, 425), (1985, 900)], tag=(1880, 425)); P.t(1790, 420, "V·N", 9.5, True)
P.line([(1640, 500), (1960, 500)], "#8a4b17", 6); P.t(1960, 488, "X3 Tier-3 L bar (linked)", 11, True, "end", "#8a4b17")
for x in (1640, 1700, 1740, 1820, 1900):
    P.dot(x, 500, "#8a4b17", 5)
for x, r, lamp, watt, tap, nb in ((1740, "R4", "L5", "24 W G1", "X3.L3b", "X2.N8b"), (1820, "R5", "L6", "24 W G2", "X3.L4b", "X2.N9b")):
    P.wire(tap, f"K1.{r}.COM", [(x, 500), (x, 560)], tag=(x, 530)); P.switch(x, 560, 600, r)
    P.wire(f"K1.{r}.NO", f"{lamp}.L", [(x, 600), (x, 690)]); P.lamp(x, 690, 750, lamp, watt, "#0f766e"); P.wire(f"{lamp}.N", nb, [(x, 750), (x, 900)])
P.wire("X3.L5b", "K1.R6.COM", [(1900, 500), (1900, 560)], tag=(1900, 530)); P.switch(1900, 560, 600, "R6")
P.wire("K1.R6.NO", "L7.L", [(1900, 600), (1900, 690)]); P.lamp(1900, 690, 750, "L7", "30 W G3", "#0f766e"); P.wire("L7.N", "X2.N10b", [(1900, 750), (1900, 900)])
# lamps as built (role table)
P.box(60, 420, 760, 400, "#ffffff", "#c9ced4", 8)
P.t(80, 452, "Lamps as built · ratings written on each bulb", 14, True)
for i, (lid, w, rel, role) in enumerate([("L1", "100 W", "R1 + R2 feeder", "homes base load, always on"), ("L2", "60 W", "R1 + R2 feeder", "homes base load, always on"),
        ("L3", "40 W", "R7", "battery stand-in: off = virtual battery supplying"), ("L4", "60 W", "R8", "evening load (the peak)"),
        ("L5", "24 W LED", "R4", "household group G1"), ("L6", "24 W LED", "R5", "household group G2"), ("L7", "30 W LED", "R6", "household group G3"),
        ("L8", "30 W LED", "lab UPS socket", "clinic, school, pump: never switched"), ("R3", "", "spare", "nothing connected")]):
    y = 488 + i * 36
    P.t(80, y, lid, 13, True); P.t(130, y, w, 13); P.t(250, y, rel, 13, col="#5b636b"); P.t(420, y, role, 13)
# earth for X1
P.earth(260, 190, "X1.PEb", "PE.1", "PE bar 1")
# red box: lab UPS socket side
P.box(30, 960, 900, 210, "#fdf3f2", "#b42318", 8, "8 6", 1.6)
P.t(46, 984, "SECOND SUPPLY · lab UPS socket · live even when the panel plug is out · red sleeves · never joined to X2", 12, True, col="#b42318")
P.box(45, 1000, 105, 90, "#eef0f2"); P.t(97, 1110, "Lab UPS socket", 11, True, "middle"); P.t(97, 1124, "(with its switch)", 9.5, anchor="middle", col="#5b636b")
for k, y in (("L", 1010), ("N", 1040), ("PE", 1070)):
    P.t(140, y + 4, k, 10, True, "end")
P.t(160, 1000, "P2 cord", 10, col="#5b636b")
P.box(230, 995, 70, 100); P.t(265, 1110, "X4", 12, True, "middle")
P.wire("P2.L", "X4.L1b", [(150, 1010), (230, 1010)]); P.wire("P2.N", "X4.N1b", [(150, 1040), (230, 1040)]); P.wire("P2.PE", "X4.PEb", [(150, 1070), (230, 1070)])
P.wire("X4.L1t", "L8.L", [(300, 1005), (700, 1005), (700, 1020)], tag=(620, 1005))
P.box(430, 1025, 120, 45, "#2b4a8a", "#2b4a8a"); P.t(490, 1044, "M2 · PZEM 100 A", 10.5, True, "middle", "#fff"); P.t(490, 1060, "0x02 critical", 9.5, anchor="middle", col="#dbe4f5")
P.ring(490, 1005, False, "M2 CT ring", (490, 1025), lab_at=(512, 990), lab_anchor="start")
P.wire("X4.L2t", "M2.VL", [(300, 1025), (380, 1025), (380, 1035), (430, 1035)], tag=(345, 1025)); P.t(436, 1032, "", 9)
P.wire("X4.N2t", "M2.VN", [(300, 1048), (395, 1048), (395, 1058), (430, 1058)], tag=(345, 1048))
P.lamp(700, 1020, 1080, "L8", "30 W critical", "#b42318")
P.wire("L8.N", "X4.N1t", [(700, 1080), (700, 1140), (330, 1140), (330, 1068), (300, 1068)], tag=(520, 1140))
P.earth(300, 1090, "X4.PEt", "PE.5", "PE bar 5")
# DIN rail and lamp shelf earths, PE bar
P.t(1000, 1025, "DIN rail and lamp board: not earthed (plastic holders, wood board, rail ends taped)", 11, col="#5b636b")
P.box(1450, 990, 520, 120, "#eef7ef", "#3d9a46")
P.t(1466, 1012, "PE earth bar · one wire per screw", 12, True, col="#2b6b35")
for i, s in enumerate(["1 X1 (cord earth)", "2 spare", "3 spare", "4 S4", "5 X4 (lab UPS side)", "6 spare", "7 spare", "8 spare"]):
    P.t(1466 + (i // 4) * 250, 1036 + (i % 4) * 18, f"screw {s}", 11, col="#2b6b35")

# ============================ LOW VOLTAGE ============================
V = D(1620, 900)
V.t(30, 30, "Low voltage · ESP32-S3, relay board, buttons, breadboard meter bus · no mains here", 15, True)
# ESP32-S3
V.box(700, 80, 160, 420, "#1d2126", "#1d2126", 10); V.t(780, 300, "ESP32-S3", 14, True, "middle", "#fff"); V.t(780, 318, "DevKitC-1", 11, anchor="middle", col="#c9cdd2")
for y, lab in ((110, "3V3"), (200, "4"), (220, "5"), (240, "6"), (260, "7"), (280, "15"), (300, "16"), (320, "17"), (340, "18"), (460, "5V"), (480, "G")):
    V.t(712, y + 4, lab, 11, True, col="#fff")
for y, lab in ((110, "G"), (200, "1"), (240, "2"), (280, "42"), (420, "41 TX2"), (460, "40 RX2")):
    V.t(848, y + 4, lab, 11, True, "end", "#fff")
# relay board
V.box(200, 150, 220, 250, "#1f3a8a", "#1f3a8a", 8); V.t(310, 140, "Relay board K1 · 10-pin header", 12, True, "middle")
for y, lab in ((170, "GND"), (200, "IN1"), (220, "IN2"), (240, "IN3"), (260, "IN4"), (280, "IN5"), (300, "IN6"), (320, "IN7"), (340, "IN8"), (380, "VCC")):
    V.t(408, y + 4, lab, 11, True, "end", "#fff")
V.wire("K1.GND", "U1.GND2", [(420, 170), (460, 170), (460, 60), (900, 60), (900, 110), (860, 110)], tag=(560, 60))
for i, (inn, g, y) in enumerate((("IN1", "G4", 200), ("IN2", "G5", 220), ("IN3", "G6", 240), ("IN4", "G7", 260),
                                  ("IN5", "G15", 280), ("IN6", "G16", 300), ("IN7", "G17", 320), ("IN8", "G18", 340))):
    V.wire(f"K1.{inn}", f"U1.{g}", [(420, y), (700, y)], tag=(500 + (i % 2) * 90, y))
V.wire("K1.VCC", "U1.VIN", [(420, 380), (440, 380), (440, 460), (700, 460)], tag=(570, 460))
V.box(200, 430, 220, 80, "#1f3a8a", "#1f3a8a", 8); V.t(310, 530, "K1 power header · jumper cap REMOVED", 11, True, "middle", "#b42318")
V.t(212, 456, "JD-VCC", 11, True, col="#fff"); V.t(212, 496, "GND (by JD-VCC)", 11, True, col="#fff")
V.box(30, 430, 100, 80, "#f4f4f2"); V.t(80, 420, "G1 · 5 V adapter", 11, True, "middle"); V.t(80, 528, "plugs into S4", 10, anchor="middle", col="#5b636b")
V.t(120, 456, "+5 V", 10.5, True, "end"); V.t(120, 496, "0 V", 10.5, True, "end")
V.wire("G1.P", "K1.JDVCC", [(130, 452), (200, 452)]); V.wire("G1.M", "K1.JDGND", [(130, 492), (200, 492)])
# buttons
for b, y, pin in (("B1", 200, "G1"), ("B2", 240, "G2"), ("B3", 280, "G42")):
    V.box(960, y - 13, 50, 26, "#e6e8ea"); V.el.append(f'<circle cx="985" cy="{y}" r="8" fill="#c62828"/>')
    V.t(985, y - 16, b, 10, True, "middle")
    V.wire(f"U1.{pin}", f"{b}.1", [(860, y), (960, y)], tag=(910, y))
V.t(940, 168, "buttons: legs A, B diagonal", 10, col="#5b636b")
V.wire("B1.2", "B2.2", [(1010, 200), (1010, 240)], tag=(1038, 220)); V.wire("B2.2", "B3.2", [(1010, 240), (1010, 280)], tag=(1038, 260))
V.wire("B3.2", "X5.BGND", [(1010, 280), (1030, 280), (1030, 600)], tag=(1030, 440))
# breadboard rails
V.box(580, 570, 1000, 310, "#ffffff", "#b9c0c7", 10, "6 5"); V.t(596, 870, "Breadboard meter bus (= X5): tape-label the four rails", 11.5, True, col="#5b636b")
for y, x0, col, lab in ((600, 600, "#15191d", "GND rail"), (640, 640, "#e8890c", "3V3 rail"), (700, 940, "#0f766e", "TX line rail (ESP 41)"), (760, 900, "#0f766e", "RX line rail (ESP 40)")):
    V.line([(x0, y), (1530, y)], col, 5); V.t(x0 + (10 if x0 < 900 else 8) + (60 if y == 760 else 0), y - 7, lab, 10.5, True, col=col)
V.wire("U1.GND", "X5.EGND", [(700, 480), (600, 480), (600, 600)], tag=(650, 480)); V.dot(600, 600)
V.wire("U1.3V3", "X5.E3V3", [(700, 110), (680, 110), (680, 40), (1570, 40), (1570, 640), (1530, 640)], tag=(1200, 40)); V.dot(1530, 640)
V.wire("U1.TX2", "X5.ETX", [(860, 420), (940, 420), (940, 700)], tag=(940, 520)); V.dot(940, 700)
V.wire("U1.RX2", "X5.ERX", [(860, 460), (900, 460), (900, 760)], tag=(900, 540)); V.dot(900, 760)
V.dot(1030, 600)
# RP
V.line([(920, 640), (920, 676)], "#15191d", 2); V.box(912, 676, 16, 50, "#f3e2c0", "#7a5c2e", 3); V.line([(920, 726), (920, 760)], "#15191d", 2)
V.dot(920, 640); V.dot(920, 760); V.t(908, 790, "RP 4.7 kΩ (RX line ↔ 3V3)", 10.5, True)
# PZEM headers + diodes
for g, (m, x) in enumerate((("M1", 1100), ("M2", 1260), ("M3", 1420))):
    V.box(x - 10, 140, 120, 90, "#2b4a8a", "#2b4a8a", 8); V.t(x + 50, 168, f"{m} · {['0x01', '0x02', '0x03'][g]}", 12, True, "middle", "#fff")
    V.t(x + 50, 186, "TTL pins", 10, anchor="middle", col="#dbe4f5")
    xs = {"5V": x, "RX": x + 30, "TX": x + 60, "GND": x + 90}
    for p, xx in xs.items():
        V.t(xx, 222, p, 9.5, True, "middle", "#fff")
    V.wire(f"{m}.5V", f"X5.{m}_5V", [(xs["5V"], 230), (xs["5V"], 640)], tag=(xs["5V"], 300 + g * 18)); V.dot(xs["5V"], 640)
    V.wire(f"{m}.GND", f"X5.{m}_GND", [(xs["GND"], 230), (xs["GND"], 600)], tag=(xs["GND"], 360 + g * 18)); V.dot(xs["GND"], 600)
    V.wire(f"{m}.RX", f"X5.{m}_RX", [(xs["RX"], 230), (xs["RX"], 700)], tag=(xs["RX"], 420 + g * 18)); V.dot(xs["RX"], 700)
    V.wire(f"{m}.TX", f"X5.{m}_TX", [(xs["TX"], 230), (xs["TX"], 716)], tag=(xs["TX"], 480 + g * 18))
    # diode: cathode (band) up towards the meter, anode down on the RX rail
    d = xs["TX"]
    V.el.append(f'<path d="M{d-9} 748 L{d+9} 748 L{d} 728 Z" fill="#15191d"/><line x1="{d-10}" y1="726" x2="{d+10}" y2="726" stroke="#15191d" stroke-width="3"/>')
    V.line([(d, 716), (d, 726)], "#15191d", 2); V.line([(d, 748), (d, 760)], "#15191d", 2); V.dot(d, 760)
    V.t(d + 12, 742, f"D{g+1} band ↑", 10, True)

drawn = P.drawn + V.drawn
ids = sorted(w["id"] for w in WK)
missing = sorted(set(ids) - set(drawn)); dup = sorted({i for i in drawn if drawn.count(i) > 1})
assert not missing and not dup, (missing, dup)
print(f"{len(set(drawn))} of {len(ids)} wires drawn, each once")

legend = [("#8a4b17", "L · brown 1.0 mm²", None), ("#1f5fbf", "N · blue 1.0 mm²", None), ("#3d9a46", "PE · green-yellow 1.5 mm²", "7 4"),
          ("#15191d", "GND jumper", None), ("#d7263d", "+5 V jumper", None), ("#e8890c", "3.3 V jumper", None), ("#0f766e", "signal jumper", None)]
leg = "".join(f'<span class="lg"><svg width="34" height="10"><line x1="0" y1="5" x2="34" y2="5" stroke="{c}" stroke-width="4"'
              f'{f" stroke-dasharray=\"{d}\"" if d else ""}/></svg>{E(t)}</span>' for c, t, d in legend)
page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>GridSetu bench · complete circuit</title>
<style>body{{margin:0;font:15px/1.5 Inter,system-ui,sans-serif;background:#fbfaf7;color:#15191d}}.wrap{{max-width:1500px;margin:0 auto;padding:20px 16px 40px}}
h1{{font-size:28px;margin:0 0 6px}}h2{{font-size:20px;margin:26px 0 8px}}.fig{{background:#fff;border:1px solid #d8dbe0;border-radius:8px;overflow:auto}}.fig svg{{display:block;width:100%;min-width:1100px;height:auto}}
.lg{{display:inline-flex;align-items:center;gap:6px;margin:0 16px 6px 0;font-size:13.5px}}.note{{color:#5b636b;font-size:14px}}ul{{margin:6px 0 0 18px;padding:0}}
.zb button{{font:500 14px Inter,sans-serif;min-height:38px;padding:6px 12px;margin-right:6px;border:1px solid #d8dbe0;border-radius:6px;background:#fff;cursor:pointer}}</style></head><body><div class="wrap">
<h1>GridSetu bench · complete circuit diagram (as built, 29 Dec 2026)</h1>
<p>Built from the validated wire list: all {len(ids)} wires appear exactly once, with the same numbers as the build pages. As built: ESP32-S3 DevKitC-1, PZEM-004T 100 A meters with CT rings, barrier strip as X0, breadboard as the meter bus, and the lab's UPS socket as the second supply.</p>
<div>{leg}</div>
<div class="zb"><button data-z="100">Fit</button><button data-z="170">Zoom 1.7×</button><button data-z="250">Zoom 2.5×</button></div>
<h2>1 · Power circuit (230 V)</h2><div class="fig"><div class="zi">{P.svg("Power circuit")}</div></div>
<ul class="note"><li>Relays: supply to COM, load from NO. NC is never used. The E-stop uses its NC contact (.1, .2) and breaks L only.</li>
<li>Each CT ring has ONE live wire through it, once: W14 (M1), W28 (M3), U03 (M2). The ring leads stay in the meter's two CT screws.</li>
<li>L3 (40 W, R7) is the battery stand-in: when R7 opens, the virtual battery is supplying and M1 drops by about 40 W. R3 is a spare relay with nothing connected (wires W40–W42 of the earlier design are not fitted).</li>
<li>Panel cord into a normal socket; P2 into the lab UPS socket. To work on the red box: switch that socket off and pull P2.</li></ul>
<h2>2 · Low voltage (ESP32-S3, relay board, buttons, meter bus)</h2><div class="fig"><div class="zi">{V.svg("Low-voltage circuit")}</div></div>
<ul class="note"><li>ESP32 pins are the numbers printed on the board. Relay board VCC from the ESP32 5V pin; JD-VCC from G1, jumper cap removed.</li>
<li>The PZEM pin printed "5V" gets 3.3 V from the 3V3 rail. Never 5 V.</li>
<li>Diodes: band towards each meter's TX pin, plain leg on the RX line rail. RP 4.7 kΩ from the RX line rail to the 3V3 rail.</li>
<li>Black dots are joints. Lines that cross without a dot are not connected.</li></ul>
</div><script>{{document.querySelectorAll('.zb button').forEach(b=>b.addEventListener('click',()=>document.querySelectorAll('.zi').forEach(z=>z.style.width=b.dataset.z+'%')))}}</script></body></html>"""
(Path(__file__).parent / "GridSetu_complete_circuit.html").write_text(page)
(Path(__file__).parent / "power_circuit.svg").write_text(P.svg("Power circuit")); (Path(__file__).parent / "low_voltage_circuit.svg").write_text(V.svg("Low-voltage circuit"))
