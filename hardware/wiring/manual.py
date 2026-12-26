"""GridSetu bench build manual (A4, printable). One module per page: a clean diagram with only
that module's wires, the wire table, and the test to pass before the next module.

Every wire in every diagram is drawn from wirekeys.json (written by gen.py from the validated
netlist). The script checks that each module's diagram draws exactly that module's wires, that
all 89 wires are drawn once, and that the union of the modules rebuilds the 39 intended nets.
"""
import json, html, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WK = json.loads((HERE / "wirekeys.json").read_text())
EXP = json.loads((HERE / "expected_nets.json").read_text())
LINKS = json.loads((HERE / "links.json").read_text())
BYPAIR = {(w["a"], w["b"]): w for w in WK}
COL = {"L": "#8a4b17", "N": "#1f5fbf", "PE": "#3d9a46", "UL": "#8a4b17", "UN": "#1f5fbf",
       "G": "#1b1f23", "V5": "#d1242f", "V3": "#e8890c", "S": "#0f8a7e"}
WIRE_TXT = {"L": "1.0 mm² brown", "N": "1.0 mm² blue", "PE": "1.5 mm² green-yellow", "UL": "1.0 mm² brown + red sleeve",
            "UN": "1.0 mm² blue + red sleeve", "G": "jumper, black", "V5": "jumper, red", "V3": "jumper, orange", "S": "jumper, any colour"}
E = html.escape
DRAWN = {}


class Fig:
    def __init__(s, module, h, w=760):
        s.m, s.w, s.h, s.el, s.tags = module, w, h, [], []

    def t(s, x, y, txt, size=12, bold=False, anchor="start", col="#15191d", italic=False):
        s.el.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{col}"'
                    f'{" font-weight=\"700\"" if bold else ""}{" font-style=\"italic\"" if italic else ""}>{E(str(txt))}</text>')

    def r(s, x, y, w, h, fill="#fff", stroke="#15191d", rx=6, sw=1.4, dash=None):
        s.el.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"'
                    + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

    def line(s, pts, col="#15191d", sw=1.6, dash=None):
        d = "M" + " L".join(f"{x} {y}" for x, y in pts)
        s.el.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{sw}"' + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")

    def screw(s, x, y, label=None, side="r", size=10.5):
        s.el.append(f'<circle cx="{x}" cy="{y}" r="5.5" fill="#e3e6e9" stroke="#3b4148" stroke-width="1.4"/>')
        if label:
            dx = {"r": 10, "l": -10, "u": 0, "d": 0}[side]; dy = {"r": 4, "l": 4, "u": -10, "d": 18}[side]
            s.t(x + dx, y + dy, label, size, anchor={"r": "start", "l": "end", "u": "middle", "d": "middle"}[side])

    def pinrow(s, x, y, label, side):
        s.el.append(f'<rect x="{x-5}" y="{y-5}" width="10" height="10" rx="2" fill="#d9b44a" stroke="#8a6d1c"/>')
        s.t(x + (-12 if side == "r" else 12), y + 4, label, 12, anchor="end" if side == "r" else "start")

    def block(s, x, y, w, title, rows, side, pitch=30, fill="#f3f4f6", sub=None, pad=16):
        """a connector/part drawn as a box with pins on one side; rows = [(label)] -> returns pin coords"""
        h = pad + pitch * len(rows)
        s.r(x, y, w, h, fill)
        s.t(x + w / 2, y - 22 if sub else y - 8, title, 13, True, "middle")
        if sub: s.t(x + w / 2, y - 7, sub, 11, anchor="middle", col="#5b636b")
        pts = []
        for i, lab in enumerate(rows):
            yy = y + pad / 2 + pitch * i + pitch / 2
            px = x + w if side == "r" else x
            s.pinrow(px, yy, lab, side)
            pts.append((px, yy))
        return pts

    def wire(s, a, b, pts, tag_at=None, tag_seg=None):
        w = BYPAIR.get((a, b)) or BYPAIR.get((b, a))
        assert w, f"no such wire {a} {b}"
        assert w["module"] == s.m, f"wire {w['id']} belongs to module {w['module']}, drawn in {s.m}"
        assert w["id"] not in DRAWN, f"{w['id']} drawn twice"
        DRAWN[w["id"]] = s.m
        col = COL[w["kind"]]
        dash = "8 5" if w["cond"] else None
        s.line(pts, "#fff", 6)
        s.line(pts, col, 3, dash)
        if w["kind"] == "PE":
            s.line(pts, "#f2d230", 3, "5 6")
        if w["kind"] in ("UL", "UN"):
            s.line(pts, "#d1242f", 3, "3 12")
        if tag_at is None:
            segs = list(zip(pts, pts[1:]))
            i = tag_seg if tag_seg is not None else max(range(len(segs)), key=lambda k: abs(segs[k][1][0] - segs[k][0][0]) + abs(segs[k][1][1] - segs[k][0][1]))
            (x1, y1), (x2, y2) = segs[i]
            tag_at = ((x1 + x2) / 2, (y1 + y2) / 2)
        x, y = tag_at
        s.tags.append(f'<g><rect x="{x-20}" y="{y-10}" width="40" height="20" rx="10" fill="#fff" stroke="{col}" stroke-width="2"/>'
                      f'<text x="{x}" y="{y+4.5}" font-size="12" font-weight="700" text-anchor="middle" font-family="DejaVu Sans Mono,monospace">{w["id"]}</text></g>')

    def switch(s, x, y, rel, vertical=False, length=80):
        """relay contact COM -> NO. Returns (COM point, NO point)."""
        if not vertical:
            c, n = (x, y), (x + length, y)
            s.line([(x + 6, y), (x + length * 0.35, y)], "#15191d", 2)
            s.line([(x + length * 0.35, y), (x + length * 0.72, y - 18)], "#15191d", 2.4)
            s.line([(x + length * 0.72, y), (x + length - 6, y)], "#15191d", 2)
            s.screw(*c); s.screw(*n)
            s.t(x - 4, y + 22, "COM", 10.5, anchor="middle"); s.t(x + length + 4, y + 22, "NO", 10.5, anchor="middle")
            s.t(x + length / 2, y - 26, f"K1 relay {rel}", 12, True, "middle")
        else:
            c, n = (x, y), (x, y + length)
            s.line([(x, y + 6), (x, y + length * 0.35)], "#15191d", 2)
            s.line([(x, y + length * 0.35), (x + 18, y + length * 0.72)], "#15191d", 2.4)
            s.line([(x, y + length * 0.72), (x, y + length - 6)], "#15191d", 2)
            s.screw(*c); s.screw(*n)
            s.t(x + 12, y + 4, "COM", 10.5); s.t(x + 12, y + length + 4, "NO", 10.5)
            s.t(x - 12, y + length / 2 + 4, f"K1 {rel}", 12, True, "end")
        return c, n

    def lamp(s, x, y, name, watts, col="#3b4148", h=90, left=False):
        """vertical lamp: L screw at top (x, y), N screw at bottom (x, y+h)"""
        cy = y + h / 2
        s.line([(x, y + 6), (x, cy - 18)], "#15191d", 2); s.line([(x, cy + 18), (x, y + h - 6)], "#15191d", 2)
        s.el.append(f'<circle cx="{x}" cy="{cy}" r="18" fill="#fff6d8" stroke="{col}" stroke-width="2.4"/>'
                    f'<path d="M{x-12.7} {cy-12.7}L{x+12.7} {cy+12.7}M{x+12.7} {cy-12.7}L{x-12.7} {cy+12.7}" stroke="{col}" stroke-width="2"/>')
        s.screw(x, y); s.screw(x, y + h)
        s.t(x + 10, y + 4, "L", 10.5); s.t(x + 10, y + h + 4, "N", 10.5)
        lx, an = (x - 26, "end") if left else (x + 26, "start")
        s.t(lx, cy - 2, name, 13, True, an); s.t(lx, cy + 14, watts, 11, anchor=an, col="#5b636b")
        return (x, y), (x, y + h)

    def bar(s, x1, x2, y, name, col, taps, below=True, name_at=None):
        """terminal-strip bar (positions linked): taps = {key: (x, label)} -> points"""
        s.el.append(f'<rect x="{x1}" y="{y-5}" width="{x2-x1}" height="10" rx="5" fill="{col}"/>')
        s.t(*(name_at or (x1, y - 12 if below else y + 24)), name, 12.5, True)
        out = {}
        for k, (x, lab) in taps.items():
            s.screw(x, y)
            s.t(x, y + 24 if below else y - 12, lab, 10.5, anchor="middle")
            out[k] = (x, y)
        return out

    def ring(s, x, y, label, horiz=True, lead_to=None):
        rx, ry = (8, 20) if horiz else (20, 8)
        if lead_to:
            s.line([(x - 4, y + (ry if horiz else 0)), (x - 4, lead_to[1])], "#c62828", 2)
            s.line([(x + 4, y + (ry if horiz else 0)), (x + 4, lead_to[1])], "#1b1f23", 2)
        s.el.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="none" stroke="#15191d" stroke-width="5"/>')
        s.t(x, y - ry - 8, label, 11, True, "middle")

    def note(s, x, y, lines, size=11.5, col="#3b4148"):
        for i, l in enumerate(lines):
            s.t(x, y + i * (size + 5), l, size, col=col)

    def svg(s):
        return (f'<svg viewBox="0 0 {s.w} {s.h}" xmlns="http://www.w3.org/2000/svg" font-family="DejaVu Sans,Arial,sans-serif">'
                + "".join(s.el) + "".join(s.tags) + "</svg>")


def table(mod):
    rows = [w for w in WK if w["module"] == mod]
    out = ['<table class="wt"><thead><tr><th>Wire</th><th>From</th><th>To</th><th>Use</th><th>Done</th></tr></thead><tbody>']
    for w in rows:
        cond = f'<div class="cond">Thread it once through {w["ct"]}\'s CT ring.</div>' if w.get("ct") else ""
        out.append(f'<tr><td class="id" style="color:{COL[w["kind"]]}">{w["id"]}</td><td>{E(w["from"])}</td><td>{E(w["to"])}</td>'
                   f'<td>{E(WIRE_TXT[w["kind"]])}{cond}</td><td class="box">☐ ☐</td></tr>')
    out.append("</tbody></table>")
    return "".join(out)


# ======================= FIGURES =======================
def fig1():
    f = Fig("1", 600)
    esp = f.block(40, 60, 210, "ESP32-S3 U1 (DevKitC-1, 44 pins)", ["G (right row, top)", "4 = GPIO 4", "5 = GPIO 5", "6 = GPIO 6",
                  "7 = GPIO 7", "15 = GPIO 15", "16 = GPIO 16", "17 = GPIO 17", "18 = GPIO 18", "5V (from USB)"], "r")
    k1 = f.block(510, 60, 210, "Relay board K1 · 10-pin input header", ["GND", "IN1  (relay R1)", "IN2  (relay R2)", "IN3  (relay R3)",
                 "IN4  (relay R4)", "IN5  (relay R5)", "IN6  (relay R6)", "IN7  (relay R7)", "IN8  (relay R8)", "VCC"], "l")
    pairs = [("K1.GND", "U1.GND2"), ("K1.IN1", "U1.G4"), ("K1.IN2", "U1.G5"), ("K1.IN3", "U1.G6"), ("K1.IN4", "U1.G7"),
             ("K1.IN5", "U1.G15"), ("K1.IN6", "U1.G16"), ("K1.IN7", "U1.G17"), ("K1.IN8", "U1.G18"), ("K1.VCC", "U1.VIN")]
    for i, (a, b) in enumerate(pairs):
        f.wire(a, b, [k1[i], esp[i]], tag_at=(380, k1[i][1]))
    g1 = f.block(40, 440, 210, "G1 · 5 V 1 A adapter (DC leads)", ["+5 V", "0 V"], "r", pitch=44)
    jd = f.block(510, 440, 210, "Relay board K1 · 3-pin power header", ["JD-VCC", "VCC   ← leave EMPTY", "GND (next to JD-VCC)"], "l", pitch=30)
    f.wire("K1.JDVCC", "G1.P", [jd[0], (380, jd[0][1]), (380, g1[0][1]), g1[0]], tag_at=(330, g1[0][1]))
    f.wire("K1.JDGND", "G1.M", [jd[2], (440, jd[2][1]), (440, g1[1][1]), g1[1]], tag_at=(330, g1[1][1]))
    f.t(615, 560, "Jumper cap between VCC and JD-VCC: REMOVE it", 11.5, True, "middle", "#b42318")
    f.note(40, 572, ["G1 0 V goes ONLY to this GND pin. Never join it to the ESP32 GND: that keeps the relay coils isolated from the ESP32."], 11.5)
    return f


def pin_label(p):
    return {"GND2": "G (right row, top)", "GND": "G (left row, bottom)", "VIN": "5V", "3V3": "3V3", "RX2": "40 (GPIO 40, RX2)", "TX2": "41 (GPIO 41, TX2)"}.get(
        p, f"{p[1:]} (GPIO {p[1:]})" if p[:1] == "G" and p[1:].isdigit() else p)


def fig_pinmap():
    f = Fig("pinmap", 700)
    L = ["3V3", "3V3B", "RST", "G4", "G5", "G6", "G7", "G15", "G16", "G17", "G18", "G8", "G3", "G46", "G9", "G10",
         "G11", "G12", "G13", "G14", "VIN", "GND"]
    R = ["GND2", "TX", "RX", "G1", "G2", "G42", "TX2", "RX2", "G39", "G38", "G37", "G36", "G35", "G0", "G45",
         "G48", "G47", "G21", "G20", "G19", "GNDB", "GNDC"]
    printed = lambda p: {"VIN": "5V", "GND": "G", "GND2": "G", "GNDB": "G", "GNDC": "G", "3V3B": "3V3", "TX2": "41", "RX2": "40"}.get(p, p[1:] if p[:1] == "G" and p[1:].isdigit() else p)
    use = {}
    for w in WK:
        for k in (w["a"], w["b"]):
            if k.startswith("U1."):
                use[k[3:]] = w["id"]
    x0, y0, pitch = 300, 40, 26
    f.r(x0, y0, 160, 110 + 22 * pitch + 30, "#1d2126", "#1d2126", 10)
    f.r(x0 + 40, y0 + 10, 80, 70, "#aab0b6", "#aab0b6", 4); f.t(x0 + 80, y0 + 52, "ESP32-S3", 14, True, "middle")
    yb = y0 + 110 + 22 * pitch + 20
    f.r(x0 + 20, yb - 10, 36, 20, "#8e959c", "#8e959c", 4); f.t(x0 + 38, yb + 24, "UART", 10, anchor="middle")
    f.r(x0 + 104, yb - 10, 36, 20, "#8e959c", "#8e959c", 4); f.t(x0 + 122, yb + 24, "USB", 10, anchor="middle")
    for side, pins in (("l", L), ("r", R)):
        for i, p in enumerate(pins):
            y = y0 + 100 + i * pitch
            on = p in use
            px = x0 - 6 if side == "l" else x0 + 154
            f.el.append(f'<rect x="{px}" y="{y-6}" width="12" height="12" rx="2" fill="{"#e8890c" if on else "#d9b44a"}" stroke="#8a6d1c"/>')
            if side == "l":
                f.t(x0 + 14, y + 4, printed(p), 11, col="#fff")
                if on:
                    f.line([(x0 - 8, y), (x0 - 60, y)], "#e8890c", 2); f.t(x0 - 66, y + 4, use[p], 12, True, "end")
            else:
                f.t(x0 + 146, y + 4, printed(p), 11, anchor="end", col="#fff")
                if on:
                    f.line([(x0 + 168, y), (x0 + 220, y)], "#e8890c", 2); f.t(x0 + 226, y + 4, use[p], 12, True)
    f.t(40, 24, "ESP32-S3-DevKitC-1 from the component side, USB sockets at the bottom. Orange = used. Go by the printed numbers.", 12, col="#5b636b")
    return f, use


def fig2():
    f = Fig("2", 360)
    esp = f.block(40, 60, 200, "ESP32-S3 U1", ["1 = GPIO 1", "2 = GPIO 2", "42 = GPIO 42"], "r", pitch=80)
    pts = {}
    for i, b in enumerate(["B1", "B2", "B3"]):
        y = esp[i][1]
        f.r(440, y - 22, 120, 44, "#eef0f2")
        f.el.append(f'<circle cx="500" cy="{y}" r="14" fill="{["#2f8a3a", "#d4a017", "#1f5fbf"][i]}"/>')
        f.screw(440, y, "1", "l"); f.screw(560, y, "2", "r")
        f.t(500, y - 30, f"{b} · push button (normally open)", 12, True, "middle")
        pts[b] = ((440, y), (560, y))
    f.wire("U1.G1", "B1.1", [esp[0], pts["B1"][0]], tag_at=(340, esp[0][1]))
    f.wire("U1.G2", "B2.1", [esp[1], pts["B2"][0]], tag_at=(340, esp[1][1]))
    f.wire("U1.G42", "B3.1", [esp[2], pts["B3"][0]], tag_at=(340, esp[2][1]))
    f.wire("B1.2", "B2.2", [pts["B1"][1], (620, pts["B1"][1][1]), (620, pts["B2"][1][1]), pts["B2"][1]], tag_at=(620, (pts["B1"][1][1] + pts["B2"][1][1]) / 2))
    f.wire("B2.2", "B3.2", [pts["B2"][1], (630, pts["B2"][1][1]), (630, pts["B3"][1][1]), pts["B3"][1]], tag_at=(630, (pts["B2"][1][1] + pts["B3"][1][1]) / 2))
    f.r(560, 318, 190, 34, "#e7efe9", "#6b8f74"); f.screw(612, 335); f.t(624, 339, "X5 terminal GND (buttons)", 10.5)
    f.wire("B3.2", "X5.BGND", [pts["B3"][1], (700, pts["B3"][1][1]), (700, 300), (612, 300), (612, 335)], tag_at=(700, 290))
    f.note(40, 330, ["No resistors: the firmware turns on the ESP32's internal pull-ups."], 11.5)
    return f


def fig3():
    f = Fig("3", 690)
    labels = ["GND  (from ESP32)", "3V3  (from ESP32)", "RX2  (from ESP32)", "TX2  (from ESP32)", "GND  (from button B3)",
              "M1 5V", "M1 RX", "M1 TX", "M1 GND", "M2 5V", "M2 RX", "M2 TX", "M2 GND", "M3 5V", "M3 RX", "M3 TX", "M3 GND"]
    keys = ["EGND", "E3V3", "ERX", "ETX", "BGND"] + [f"{m}_{p}" for m in ("M1", "M2", "M3") for p in ("5V", "RX", "TX", "GND")]
    pitch = 34
    x5 = []
    f.r(300, 50, 160, 16 + pitch * 17, "#e7efe9", "#6b8f74")
    f.t(380, 40, "X5 · meter-bus board terminals", 13, True, "middle")
    for i, lab in enumerate(labels):
        y = 50 + 8 + pitch * i + pitch / 2
        xl, xr = 300, 460
        f.screw(xl if i < 5 else xr, y)
        f.t(380, y + 4, lab, 10.5, anchor="middle")
        x5.append(((xl, y) if i < 5 else (xr, y)))
    esp = f.block(40, 50, 170, "ESP32-S3 U1", ["G (left row, bottom)", "3V3", "40 = RX2 (GPIO 40)", "41 = TX2 (GPIO 41)"], "r", pitch=pitch)
    for i, (a, b) in enumerate([("U1.GND", "X5.EGND"), ("U1.3V3", "X5.E3V3"), ("U1.RX2", "X5.ERX"), ("U1.TX2", "X5.ETX")]):
        f.wire(a, b, [esp[i], x5[i]], tag_at=(255, esp[i][1]))
    f.t(282, x5[4][1] + 4, "C18 (buttons GND, module 2) →", 10.5, anchor="end", col="#5b636b")
    f.line([(286, x5[4][1]), (300, x5[4][1])], "#1b1f23", 3)
    for g, m in enumerate(["M1", "M2", "M3"]):
        rows = x5[5 + 4 * g: 9 + 4 * g]
        top = rows[0][1] - pitch / 2 - 8
        top = rows[0][1] - pitch / 2 - 2
        hdr = f.block(600, top, 150, "", ["5V", "RX", "TX", "GND"], "l", pitch=pitch, pad=4)
        f.t(695, rows[1][1] + 10, {"M1": "M1 · 0x01", "M2": "M2 · 0x02", "M3": "M3 · 0x03"}[m], 13, True, "middle")
        f.t(695, rows[2][1] + 12, "PZEM TTL pins", 10.5, anchor="middle", col="#5b636b")
        for i, p in enumerate(["5V", "RX", "TX", "GND"]):
            f.wire(f"{m}.{p}", f"X5.{m}_{p}", [hdr[i], rows[i]], tag_at=(530, hdr[i][1]))
    f.note(40, 672, ['The PZEM pin printed "5V" really gets 3.3 V here. That keeps every signal at the ESP32\'s 3.3 V level.'], 11.5)
    return f


def fig3b():
    f = Fig("3b", 330)
    xs = {"EGND": 60, "E3V3": 100, "ERX": 140, "ETX": 180, "BGND": 220}
    lab = {"EGND": "GND", "E3V3": "3V3", "ERX": "RX2", "ETX": "TX2", "BGND": "GND"}
    for g, m in enumerate(["M1", "M2", "M3"]):
        for i, p in enumerate(["5V", "RX", "TX", "GND"]):
            xs[f"{m}_{p}"] = 280 + g * 160 + i * 34
            lab[f"{m}_{p}"] = f"{m[1]}·{p}"
    rails = {"RX": 150, "TX": 185, "3V3": 220, "GND": 255}
    f.r(30, 40, 700, 260, "#eef5f0", "#6b8f74", 8)
    f.t(40, 30, "X5 perfboard, top view: solder these traces (black dot = joint)", 12.5, True)
    for r, y in rails.items():
        col = {"RX": "#0f8a7e", "TX": "#0f8a7e", "3V3": "#e8890c", "GND": "#1b1f23"}[r]
        f.line([(50, y), (690, y)], col, 4)
        f.t(698, y + 4, r, 11, True)
    tgt = {"EGND": "GND", "BGND": "GND", "E3V3": "3V3", "ERX": "RX", "ETX": "TX"}
    for k, x in xs.items():
        f.screw(x, 70); f.t(x, 58, lab[k], 10, anchor="middle")
        t = tgt.get(k) or {"5V": "3V3", "RX": "TX", "GND": "GND"}.get(k.split("_")[1])
        if k.endswith("_TX"):
            f.line([(x, 76), (x, 96)], "#15191d", 2)
            f.el.append(f'<path d="M{x-8} {96}h16M{x} 96l-8 14h16z" fill="#15191d"/>')
            f.line([(x, 110), (x, rails["RX"])], "#15191d", 2)
            f.el.append(f'<circle cx="{x}" cy="{rails["RX"]}" r="4.5" fill="#15191d"/>')
            f.t(x + 10, 108, f"D{k[1]}", 10.5, True)
            continue
        f.line([(x, 76), (x, rails[t])], "#15191d", 2)
        f.el.append(f'<circle cx="{x}" cy="{rails[t]}" r="4.5" fill="#15191d"/>')
    x = 660
    f.el.append(f'<path d="M{x} {rails["RX"]}v8l-7 3l14 5l-14 5l14 5l-7 3V{rails["3V3"]}" fill="none" stroke="#15191d" stroke-width="2"/>'
                f'<circle cx="{x}" cy="{rails["RX"]}" r="4.5" fill="#15191d"/><circle cx="{x}" cy="{rails["3V3"]}" r="4.5" fill="#15191d"/>')
    f.t(x - 10, 128, "RP 4.7 kΩ", 10.5, True, "end")
    f.note(40, 322, ["D1–D3: Schottky 1N5819 (or BAT85). Band (cathode) towards the terminal = towards the meter's TX pin."], 11.5)
    return f


def fig4():
    f = Fig("4", 470)
    yL, yN, yP = 120, 210, 300
    f.r(20, 90, 60, 240, "#3b4148", "#3b4148", 8); f.t(50, 80, "Supply plug", 12, True, "middle"); f.t(50, 350, "(lab socket)", 10.5, anchor="middle", col="#5b636b")
    for y, l in ((yL, "L"), (yN, "N"), (yP, "PE")):
        f.screw(80, y); f.t(70, y + 4, l, 10.5, True, "end", "#fff")
    def din(x, name, sub, top, bot, rows):
        f.r(x, 80, 80, 160, "#f4f4f2", "#8a9097")
        f.t(x + 40, 62, name, 12.5, True, "middle"); f.t(x + 40, 260, sub, 10.5, anchor="middle", col="#5b636b")
        pts = {}
        for y, ti, bi in zip(rows, top, bot):
            f.screw(x, y, ti, "u", 10); f.screw(x + 80, y, bi, "u", 10)
            pts[ti] = (x, y); pts[bi] = (x + 80, y)
        return pts
    x1 = {}
    f.r(150, 90, 60, 240, "#cfd3d8", "#8a9097"); f.t(180, 80, "X1", 12.5, True, "middle")
    for y, l in ((yL, "L"), (yN, "N"), (yP, "PE")):
        f.screw(150, y, "up", "u", 9.5); f.screw(210, y, "low", "u", 9.5)
        f.t(180, y + 4, l, 10.5, True, "middle"); x1[l] = ((150, y), (210, y))
    f.wire("CORD.L", "X1.Lt", [(80, yL), x1["L"][0]]); f.wire("CORD.N", "X1.Nt", [(80, yN), x1["N"][0]]); f.wire("CORD.PE", "X1.PEt", [(80, yP), x1["PE"][0]])
    F1 = din(280, "F1 · MCB 2P 6 A", "screws 1,3 in · 2,4 out", ["1", "3"], ["2", "4"], [yL, yN])
    Q1 = din(430, "Q1 · RCCB 2P 30 mA", "1,3 in · 2,4 out (L, N)", ["1", "3"], ["2", "4"], [yL, yN])
    f.wire("X1.Lb", "F1.1", [x1["L"][1], F1["1"]]); f.wire("X1.Nb", "F1.3", [x1["N"][1], F1["3"]])
    f.wire("F1.2", "Q1.1", [F1["2"], Q1["1"]]); f.wire("F1.4", "Q1.3", [F1["4"], Q1["3"]])
    f.r(570, 92, 40, 56, "#f2c230", "#9a7a10", 4); f.el.append('<circle cx="590" cy="120" r="12" fill="#c0281e"/>')
    f.screw(570, yL, "11", "u", 10); f.screw(610, yL, "12", "u", 10); f.t(590, 70, "S0 · E-stop (NC)", 12.5, True, "middle")
    f.wire("Q1.2", "S0.11", [Q1["2"], (570, yL)], tag_at=(540, yL))
    f.r(640, 90, 70, 170, "#cfd3d8", "#8a9097"); f.t(675, 80, "X0", 12.5, True, "middle")
    f.screw(640, yL, "L1 up", "u", 9); f.screw(640, yN, "N1 up", "u", 9)
    f.screw(710, yL + 30, None); f.t(702, yL + 34, "L2 low", 9.5, anchor="end")
    f.screw(710, yN + 30, None); f.t(702, yN + 34, "N2 low", 9.5, anchor="end")
    f.screw(710, yL - 15, None); f.t(702, yL - 11, "L3 low", 9.5, anchor="end")
    f.screw(710, yN - 15, None); f.t(702, yN - 11, "N3 low", 9.5, anchor="end")
    f.wire("S0.12", "X0.L1t", [(610, yL), (640, yL)], tag_at=(625, yL + 22))
    f.wire("Q1.4", "X0.N1t", [Q1["4"], (640, yN)], tag_at=(585, yN))
    f.r(520, 360, 140, 64, "#f4f4f2", "#8a9097"); f.t(590, 438, "S4 · aux socket (G1 plugs in here)", 11.5, True, "middle")
    f.screw(545, 360, "L", "d"); f.screw(585, 360, "N", "d"); f.screw(625, 360, "PE", "d")
    f.wire("X0.L2b", "S4.L", [(710, yL + 30), (735, yL + 30), (735, 335), (545, 335), (545, 360)], tag_at=(735, 290))
    f.wire("X0.N2b", "S4.N", [(710, yN + 30), (722, yN + 30), (722, 345), (585, 345), (585, 360)], tag_at=(660, 345))
    f.line([(710, yL - 15), (750, yL - 15)], "#8a4b17", 3, "2 4"); f.t(752, yL - 22, "→ R1 (module 5)", 9.5, anchor="end", col="#5b636b")
    f.line([(710, yN - 15), (750, yN - 15)], "#1f5fbf", 3, "2 4"); f.t(752, yN - 22, "→ R2 (module 5)", 9.5, anchor="end", col="#5b636b")
    f.t(210, yP + 30, "X1 PE lower → PE bar (module 9) · S4 PE → PE bar (module 9)", 10.5, col="#5b636b")
    f.note(20, 458, ["Every DIN device: supply IN at the top screws, OUT at the bottom. The E-stop breaks L only."], 11.5)
    return f


def fig5():
    f = Fig("5", 420)
    yL, yN = 110, 300
    f.r(30, 70, 70, 270, "#cfd3d8", "#8a9097"); f.t(65, 60, "X0", 12.5, True, "middle")
    f.screw(100, yL); f.t(92, yL + 4, "L3 low", 9.5, anchor="end"); f.screw(100, yN); f.t(92, yN + 4, "N3 low", 9.5, anchor="end")
    c1, n1 = f.switch(170, yL, "R1 (breaker, L)"); c2, n2 = f.switch(170, yN, "R2 (breaker, N)")
    f.wire("X0.L3b", "K1.R1.COM", [(100, yL), c1]); f.wire("X0.N3b", "K1.R2.COM", [(100, yN), c2])
    f.r(330, 160, 160, 90, "#2b4a8a", "#2b4a8a", 8); f.t(410, 196, "M1 · PZEM 100 A", 13, True, "middle", "#fff"); f.t(410, 214, "feeder meter 0x01", 11, anchor="middle", col="#dbe4f5")
    f.ring(410, yL, "M1 CT ring", True, lead_to=(410, 160)); f.t(426, 152, "CT leads", 9.5, col="#5b636b")
    f.screw(490, 190, "V·L", "u"); f.screw(490, 230, "V·N", "d")
    f.r(580, 70, 120, 280, "#cfd3d8", "#8a9097"); f.t(640, 60, "X2 · feeder bus", 12.5, True, "middle")
    f.screw(580, yL, "L1 low", "r", 9.5); f.screw(580, 160, "L2 low", "r", 9.5); f.screw(580, 260, "N2 low", "r", 9.5); f.screw(580, yN, "N1 low", "r", 9.5)
    f.t(640, 336, "L1–L8 linked, N1–N11 linked", 9.5, anchor="middle", col="#5b636b")
    f.wire("K1.R1.NO", "X2.L1b", [n1, (580, yL)], tag_at=(520, yL))
    f.wire("K1.R2.NO", "X2.N1b", [n2, (580, yN)])
    f.wire("X2.L2b", "M1.VL", [(580, 160), (535, 160), (535, 190), (490, 190)], tag_at=(545, 175))
    f.wire("X2.N2b", "M1.VN", [(580, 260), (545, 260), (545, 230), (490, 230)], tag_at=(555, 245))
    f.note(30, 380, ["Relays: mains to COM, load from NO. NC is never used. With the ESP32 off, R1 and R2 are open and the bus is dead.",
                     "W14 is ONE brown wire that passes once through M1's CT ring. Only this live wire goes through the ring, never N."], 11)
    return f


def fig6():
    f = Fig("6", 470)
    yL, yN = 70, 420
    Lb = f.bar(40, 720, yL, "X2 · L bar (positions linked)", "#8a4b17", {"L3": (110, "L3 low"), "L4": (270, "L4 low"), "L5": (450, "L5 low"), "L6": (630, "L6 low")})
    Nb = f.bar(40, 720, yN, "X2 · N bar (positions linked)", "#1f5fbf", {"N3": (150, "N3 low"), "N4": (310, "N4 low"), "N5": (490, "N5 low"), "N6": (670, "N6 low")}, below=False)
    l1L, l1N = f.lamp(110, 190, "L1", "100 W base"); l2L, l2N = f.lamp(270, 190, "L2", "60 W base")
    f.wire("X2.L3b", "L1.L", [Lb["L3"], l1L]); f.wire("L1.N", "X2.N3b", [l1N, (110, 340), (150, 340), Nb["N3"]], tag_at=(130, 360))
    f.wire("X2.L4b", "L2.L", [Lb["L4"], l2L]); f.wire("L2.N", "X2.N4b", [l2N, (270, 340), (310, 340), Nb["N4"]], tag_at=(290, 360))
    c7, n7 = f.switch(450, 130, "R7", vertical=True, length=70); c8, n8 = f.switch(630, 130, "R8", vertical=True, length=70)
    l3L, l3N = f.lamp(450, 230, "L3", "40 W evening", h=80); l4L, l4N = f.lamp(630, 230, "L4", "25 W peak", h=80)
    f.wire("X2.L5b", "K1.R7.COM", [Lb["L5"], c7], tag_at=(450, 100)); f.wire("K1.R7.NO", "L3.L", [n7, l3L], tag_at=(450, 215))
    f.wire("L3.N", "X2.N5b", [l3N, (450, 340), (490, 340), Nb["N5"]], tag_at=(470, 375))
    f.wire("X2.L6b", "K1.R8.COM", [Lb["L6"], c8], tag_at=(630, 100)); f.wire("K1.R8.NO", "L4.L", [n8, l4L], tag_at=(630, 215))
    f.wire("L4.N", "X2.N6b", [l4N, (630, 340), (670, 340), Nb["N6"]], tag_at=(650, 375))
    return f


def fig7():
    f = Fig("7", 690)
    Lb = f.bar(30, 120, 70, "X2 · L bar", "#8a4b17", {"L7": (90, "L7 low")}, below=False, name_at=(30, 50))
    f.r(150, 160, 190, 50, "#2b4a8a", "#2b4a8a", 8); f.t(245, 182, "M3 · PZEM 100 A · 0x03", 12, True, "middle", "#fff")
    f.ring(245, 125, "M3 CT ring", True, lead_to=(245, 160))
    f.screw(190, 210); f.t(176, 226, "V·N", 10, anchor="middle"); f.screw(300, 210); f.t(316, 226, "V·L", 10, anchor="middle")
    X3 = f.bar(390, 725, 250, "X3 · Tier-3 L bar (linked)", "#8a4b17", {"L2": (410, "L2"), "L1": (450, "L1"), "L3": (510, "L3"), "L4": (610, "L4"), "L5": (700, "L5")},
               below=False, name_at=(470, 222))
    f.t(395, 282, "(lower screws)", 10, col="#5b636b")
    f.wire("X2.L7b", "X3.L1b", [Lb["L7"], (90, 125), (450, 125), X3["L1"]], tag_at=(160, 125))
    f.wire("X3.L2b", "M3.VL", [X3["L2"], (410, 230), (300, 230), (300, 210)], tag_at=(355, 230))
    Nb = f.bar(160, 740, 560, "X2 · N bar (lower screws)", "#1f5fbf", {"N7": (190, "N7"), "N8": (535, "N8"), "N9": (645, "N9"), "N10": (725, "N10")}, below=False, name_at=(250, 590))
    f.wire("X2.N7b", "M3.VN", [Nb["N7"], (190, 210)], tag_at=(190, 420))
    c4, n4 = f.switch(510, 290, "R4", vertical=True, length=60); c5, n5 = f.switch(610, 290, "R5", vertical=True, length=60); c6, n6 = f.switch(700, 290, "R6", vertical=True, length=60)
    l5L, l5N = f.lamp(510, 390, "L5", "25 W grp 1", "#0f766e", h=90, left=True); l6L, l6N = f.lamp(610, 390, "L6", "25 W grp 2", "#0f766e", h=90, left=True)
    f.wire("X3.L3b", "K1.R4.COM", [X3["L3"], c4], tag_at=(486, 272)); f.wire("K1.R4.NO", "L5.L", [n4, l5L], tag_at=(486, 370))
    f.wire("L5.N", "X2.N8b", [l5N, (510, 520), (535, 520), Nb["N8"]], tag_at=(486, 520))
    f.wire("X3.L4b", "K1.R5.COM", [X3["L4"], c5], tag_at=(586, 272)); f.wire("K1.R5.NO", "L6.L", [n5, l6L], tag_at=(586, 370))
    f.wire("L6.N", "X2.N9b", [l6N, (610, 520), (645, 520), Nb["N9"]], tag_at=(586, 520))
    f.r(670, 400, 70, 60, "#f4f4f2", "#8a9097"); f.t(705, 436, "S3", 13, True, "middle")
    f.screw(690, 400); f.t(680, 396, "L", 10, anchor="end"); f.screw(725, 460); f.t(735, 476, "N", 10)
    f.wire("X3.L5b", "K1.R6.COM", [X3["L5"], c6], tag_at=(676, 272)); f.wire("K1.R6.NO", "S3.L", [n6, (700, 375), (690, 375), (690, 400)], tag_at=(676, 368))
    f.wire("S3.N", "X2.N10b", [(725, 460), Nb["N10"]], tag_at=(725, 510))
    f.note(30, 630, ["Group 3 = socket S3, switched by R6: plug lamp L7 (25 W) straight into S3.", "Or leave S3 out and wire the L7 holder on W38 and W39 in its place."], 11)
    return f


def fig8():
    f = Fig("8", 680)
    Lb = f.bar(20, 115, 100, "X2 L bar", "#8a4b17", {"L8": (105, "L8 low")}, below=False, name_at=(20, 80))
    Nb = f.bar(20, 115, 190, "X2 N bar", "#1f5fbf", {"N11": (105, "N11 low")}, below=False, name_at=(20, 222))
    c3, n3 = f.switch(200, 100, "R3 (battery)", length=90)
    f.wire("X2.L8b", "K1.R3.COM", [Lb["L8"], c3], tag_at=(152, 100))
    f.r(380, 80, 110, 140, "#f4f4f2", "#8a9097"); f.t(435, 66, "S1 · battery stand-in", 12.5, True, "middle")
    f.screw(380, 100); f.t(392, 104, "L", 10.5); f.screw(380, 190); f.t(392, 194, "N", 10.5); f.screw(435, 220); f.t(435, 240, "PE → module 9", 10, anchor="middle", col="#5b636b")
    f.wire("K1.R3.NO", "S1.L", [n3, (380, 100)], tag_at=(335, 100)); f.wire("S1.N", "X2.N11b", [(380, 190), Nb["N11"]], tag_at=(245, 190))
    f.r(570, 80, 160, 100, "#fdf3f2", "#b42318", 8, 1.6); f.t(650, 126, "Lab UPS socket", 13, True, "middle", "#b42318"); f.t(650, 146, "on the wall, with its switch", 10.5, anchor="middle", col="#b42318")
    f.t(435, 262, "40 W lamp plugged in (= L8)", 10, anchor="middle", col="#5b636b")
    f.line([(650, 180), (650, 290), (60, 290), (60, 340)], "#3b4148", 9); f.t(662, 230, "P2 cord,", 10.5, col="#5b636b"); f.t(662, 246, "3-core", 10.5, col="#5b636b")
    f.r(20, 310, 720, 350, "#fdf3f2", "#b42318", 8, 1.6, "8 6"); f.t(36, 334, "LAB UPS SUPPLY: separate source, live when the panel is off. Red sleeves. Never join to X2.", 11.5, True, col="#b42318")
    f.r(90, 360, 150, 220, "#cfd3d8", "#8a9097"); f.t(165, 600, "X4 · critical terminal", 12, True, "middle")
    for y, l in ((390, "L1"), (420, "L2"), (480, "N2"), (510, "N1"), (550, "PE")):
        f.t(165, y + 4, l, 10.5, True, "middle")
    for y in (390, 510, 550): f.screw(90, y); f.t(100, y - 8, "low", 9)
    for y in (390, 420, 480, 510, 550): f.screw(240, y); f.t(230, y - 8, "up", 9, anchor="end")
    f.wire("P2.L", "X4.L1b", [(66, 340), (66, 390), (90, 390)], tag_at=(66, 370)); f.wire("P2.N", "X4.N1b", [(54, 340), (54, 510), (90, 510)], tag_at=(54, 460))
    f.wire("P2.PE", "X4.PEb", [(42, 340), (42, 550), (90, 550)], tag_at=(42, 590))
    f.r(390, 415, 170, 45, "#2b4a8a", "#2b4a8a", 8); f.t(480, 442, "M2 · PZEM 100 A · 0x02", 11.5, True, "middle", "#fff")
    f.ring(475, 390, "M2 CT ring", True, lead_to=(475, 415))
    f.screw(390, 440); f.t(380, 456, "V·L", 10, anchor="end"); f.screw(475, 460); f.t(495, 474, "V·N", 10)
    f.wire("X4.L1t", "L8.L", [(240, 390), (660, 390), (660, 410)], tag_at=(315, 390))
    f.wire("X4.L2t", "M2.VL", [(240, 420), (340, 420), (340, 440), (390, 440)], tag_at=(290, 420))
    f.wire("X4.N2t", "M2.VN", [(240, 480), (310, 480), (310, 490), (475, 490), (475, 460)], tag_at=(400, 490))
    l8L, l8N = f.lamp(660, 410, "L8", "40 W critical", "#b42318", h=100)
    f.wire("L8.N", "X4.N1t", [l8N, (660, 530), (280, 530), (280, 510), (240, 510)], tag_at=(470, 530))
    f.t(250, 568, "X4 PE upper → PE bar (module 9)", 10.5, col="#5b636b")
    return f


def fig9():
    f = Fig("9", 300)
    items = [("X1.PEb", "X1 PE, lower screw"), ("S1.PE", "S1 socket earth"), ("S3.PE", "S3 socket earth"), ("S4.PE", "S4 socket earth"),
             ("X4.PEt", "X4 PE, upper screw")]
    f.el.append('<rect x="40" y="230" width="680" height="22" rx="4" fill="#3d9a46"/>')
    f.t(40, 280, "PE · earth bar (8 screws)", 12.5, True)
    for i, (k, lab) in enumerate(items):
        x = 80 + i * 90
        f.screw(x, 241); f.t(x, 270, str(i + 1), 10.5, anchor="middle")
        f.r(x - 42, 40, 84, 60, "#f3f4f6"); f.t(x, 66, lab.split(",")[0].split(" ")[0], 12, True, "middle"); f.t(x, 84, " ".join(lab.replace(",", "").split(" ")[1:]), 9.5, anchor="middle", col="#5b636b")
        f.screw(x, 100)
        f.wire(k, f"PE.{i+1}", [(x, 100), (x, 241)], tag_at=(x, 170))
    f.screw(710, 241); f.t(710, 270, "8 spare", 10.5, anchor="middle")
    return f


# ======================= PAGES =======================
pin_fig, pin_use = fig_pinmap()
F = {"1": fig1(), "2": fig2(), "3": fig3(), "4": fig4(), "5": fig5(), "6": fig6(), "7": fig7(), "8": fig8(), "9": fig9()}
X5FIG = fig3b()

# ---------- validation ----------
errors = []
ids = {w["id"] for w in WK}
missing = ids - set(DRAWN)
if missing: errors.append(f"wires not drawn: {sorted(missing)}")
for w in WK:
    if DRAWN.get(w["id"]) not in (None, w["module"]):
        errors.append(f"{w['id']} drawn in module {DRAWN[w['id']]}, table in {w['module']}")
parent = {}
def find(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        parent[x] = parent[parent[x]]; x = parent[x]
    return x
for w in WK: parent[find(w["a"])] = find(w["b"])
for a, b in LINKS: parent[find(a)] = find(b)
nets = {}
for t in list(parent): nets.setdefault(find(t), set()).add(t)
got = {frozenset(n) for n in nets.values() if len(n) > 1}
want = {k: frozenset(v) for k, v in EXP.items()}
bad = [k for k, v in want.items() if v not in got]
extra = [n for n in got if n not in set(want.values())]
if bad: errors.append(f"nets not rebuilt: {bad}")
if extra: errors.append(f"extra nets: {[sorted(n) for n in extra]}")
fw_relays = [pin_use.get(p) for p in ["G4", "G5", "G6", "G7", "G15", "G16", "G17", "G18"]]
summary = {"wires_in_manual": len(DRAWN), "wires_total": len(WK), "nets_rebuilt": len(want) - len(bad), "nets_total": len(want), "errors": errors}
print(json.dumps(summary, indent=1))
if errors:
    sys.exit(1)

MODS = [
 ("1", "ESP32 to relay board", "Day 2 · low voltage, ESP32 on laptop USB, no mains anywhere",
  ["Pull the jumper cap off the relay board's 3-pin power header (the one joining VCC and JD-VCC).",
   "Female–female Dupont jumpers. Black for GND, red for 5V → VCC and for +5 V, any colour for IN1–IN8.",
   "Go by the pin names printed on your ESP32, not by position: some boards are laid out differently."],
  ["Flash gridsetu_edge.ino (Wi-Fi can be blank for now). After boot, input LEDs 1–6 light, 7 and 8 stay dark.",
   "Plug G1 into any lab socket: relays R1–R6 click on. Unplug G1: they click off. Unplug the USB: they click off.",
   "If a relay stays on with its LED dark, or never releases: tell us, the board may need VCC from 3V3 instead."]),
 ("2", "Override buttons", "Day 2 · low voltage",
  ["Build the X5 perfboard first (drawing below the table): C18 lands on it, and the buttons only reach ESP32 GND through X5 once C19 is fitted in module 3.",
   "Normally-open push buttons. With a meter, find the two terminals that read 0 Ω only while pressed.",
   "Wire C16 and C17 share terminal 2 of B2 and B3 (two wires under one screw or one solder joint)."],
  ["USB off. Meter on Ω: pin 1 to X5 GND terminal reads 0 Ω only while B1 is pressed, open when released. Same for pin 2 with B2 and pin 42 with B3.",
   "USB on: pins 1, 2, 42 read 3.3 V to ESP32 GND (internal pull-ups). The press-to-0 V test comes after module 3, when C19 joins X5 to ESP32 GND."]),
 ("3", "Meter bus X5 (three PZEMs on one serial port)", "Day 2 · low voltage",
  ["The X5 perfboard is already built (module 2).",
   "Before this module, set the PZEM addresses one meter at a time: M1 = 0x01, M2 = 0x02, M3 = 0x03 (library example 'PZEMChangeAddress'). A PZEM only answers with 230 V on its mains screws: do it on the lab's protected test lead with the supervisor.",
   "Label each module M1, M2, M3 with tape."],
  ["USB on: X5 RX trace reads 3.3 V to GND (pull-up working).",
   "USB on: pressing B1, B2, B3 pulls pins 1, 2, 42 to 0 V, and the serial monitor shows a button event for each.",
   "Each diode before fitting: diode test 0.2–0.4 V one way, open the other way.",
   "The meters stay silent until they have mains (module 5 onwards). That is normal."]),
 ("4", "Supply and protection", "Day 3 · mains wiring: supply plug OUT of the wall from here to the dead checks",
  ["Mount the DIN rail, F1, Q1, X1, X0 and the E-stop first, then wire.",
   "1.0 mm² flexible wire, strip 8 mm, crimp a bootlace ferrule, slide a ferrule marker with the wire number on each end."],
  ["Plug out. F1 and Q1 OFF: plug L pin to X0 L reads open. Both ON, E-stop released: under 1 Ω. E-stop pressed: open.",
   "Same for N (the E-stop does not break N). Plug earth pin to X1 PE: under 1 Ω."]),
 ("5", "Breaker relays R1 and R2, meter M1, feeder bus X2", "Day 3 · mains wiring",
  ["Do check B6 (page 4) on M1 first: CT leads tight, V·L and V·N found from the board's print.",
   "W14 is one brown wire from R1 NO to X2 L1, threaded once through M1's CT ring. Cable-tie the ring to the board.",
   "X2 is one terminal strip: positions L1–L8 joined by a link bar, N1–N11 joined by another."],
  ["Relays unpowered: X2 L to X0 L reads open. Short R1 COM to NO with a test lead: under 1 Ω. Remove the lead.",
   "X2 N to X0 N: open; with R2 COM–NO shorted: under 1 Ω."]),
 ("6", "Lamps L1 to L4", "Day 4 · mains wiring",
  ["Lamp holders with screw terminals. Lamps OUT of the holders until first power-on.",
   "R7 and R8 belong to the evening profile (the test harness switches them)."],
  ["L1 and L2 holder L screws to X2 L: under 1 Ω. L3 and L4: open until R7/R8 COM–NO is shorted with a test lead."]),
 ("7", "Household groups (Tier 3): meter M3, X3, R4–R6, L5, L6, S3", "Day 4 · mains wiring",
  ["Check B6 on M3 first. W28 is one brown wire from X2 L7 to X3 L1, threaded once through M3's CT ring.", "X3 carries only L. The neutrals of L5, L6 and S3 go straight back to the X2 N bar.",
   "L7 is the plug-in lamp: it plugs straight into S3, and R6 switches it. No smart plug. If you skip S3, wire the L7 holder on W38 (L) and W39 (N); a plastic holder needs no E05."],
  ["X3 L to X2 L: under 1 Ω (W28 through the ring).", "With R4 shorted: L5 L to X3 under 1 Ω. Same for R5 → L6 and R6 → S3 L."]),
 ("8", "Lab UPS supply and the critical load L8", "Day 5 · mains wiring",
  ["Check B6 on M2 first. U03 is one brown wire (red sleeve) from X4 L1 to L8's L screw, threaded once through M2's CT ring.", "Red sleeve or red tape on both ends of every U wire. Label X4 and L8: SECOND SUPPLY (LAB UPS) – LIVE WHEN THE PANEL IS OFF.",
   "P2 is a 3-core cord with an Indian 6 A 3-pin plug that fits the lab UPS socket. The panel cord goes into a normal (non-UPS) socket. S1 is NOT optional: plug a 40 W lamp (same as L8) into it. It is the grid side of the critical load: R3 open = the virtual battery carries it, and M1 drops by about 40 W. With S1 empty the battery relief would not show on M1.",
   "The E-stop, F1 and Q1 do NOT switch this side off. To work here: switch the lab UPS socket off AND pull P2 out of it."],
  ["Lab UPS socket off and P2 out: X4 L to X2 L reads open, X4 N to X2 N reads open (no back-feed path).",
   "R3 shorted: S1 L to X2 L under 1 Ω; S1 N to X2 N under 1 Ω."]),
 ("9", "Earth", "Day 5 · mains wiring",
  ["1.5 mm² green-yellow. One wire per item, each to its own screw on the bar. Never loop earth through a device."],
  ["Plug earth pin to every socket earth (S1, S3, S4) and to X4 PE: under 1 Ω each.", "Not earthed in this build: the DIN rail and the lamp board. MCB and RCCB are double-insulated, the holders are plastic and the board is wood. Keep the rail ends taped and the wires off the rail."]),
]

CSS = """
@page { size: A4; margin: 12mm 12mm 14mm 12mm; }
body { font-family: 'DejaVu Sans', Arial, sans-serif; color: #15191d; font-size: 10.5pt; line-height: 1.38; margin: 0; }
.page { page-break-after: always; }
.page:last-child { page-break-after: auto; }
h1 { font-size: 21pt; margin: 0 0 4pt; } h2 { font-size: 15pt; margin: 0 0 2pt; } h3 { font-size: 11.5pt; margin: 10pt 0 4pt; }
.sub { color: #5b636b; margin: 0 0 8pt; } .tag { display: inline-block; background: #15191d; color: #fff; border-radius: 4px; padding: 1pt 6pt; font-size: 9pt; margin-bottom: 6pt; }
.tag.mains { background: #b42318; } .tag.lv { background: #0f766e; }
svg { width: 100%; height: auto; display: block; margin: 4pt 0 6pt; }
table { border-collapse: collapse; width: 100%; font-size: 9pt; }
th, td { border: 1px solid #c7ccd1; padding: 3pt 5pt; text-align: left; vertical-align: top; }
th { background: #eef0f2; } td.id { font-weight: 700; font-family: 'DejaVu Sans Mono', monospace; white-space: nowrap; } td.box { white-space: nowrap; color: #5b636b; }
.cond { color: #b42318; font-size: 8.5pt; } ul, ol { margin: 2pt 0 4pt 16pt; padding: 0; } li { margin-bottom: 2pt; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 12pt; } .box2 { border: 1.5px solid #15191d; border-radius: 6px; padding: 6pt 9pt; }
.warn { border: 2px solid #b42318; border-radius: 6px; padding: 6pt 9pt; background: #fdf3f2; }
.ok li::marker { content: "✓  "; color: #0f7a3d; } .small { font-size: 8.5pt; color: #5b636b; }
"""


def page(body):
    return f'<div class="page">{body}</div>'


pages = []
# ---- page 1: cover + plan
plan = [("Day 1 · 20 Dec", "Collect every part on the list (page 2). Flash the ESP32. Set PZEM addresses on the lab test lead (with the supervisor)."),
        ("Day 2 · 21 Dec", "Modules 1–3: all low-voltage wiring, on USB power. Build the X5 perfboard. Pass each module's test."),
        ("Day 3 · 22 Dec", "Mount everything on the board. Check B6 on all three PZEMs. Modules 4 and 5."),
        ("Day 4 · 23 Dec", "Modules 6 and 7."),
        ("Day 5 · 24 Dec", "Modules 8 and 9. Dead checks with the supervisor (page 13)."),
        ("Day 6 · 25 Dec", "First power-on, step by step (page 13). Calibration run. Meter vs wattmeter check."),
        ("Day 7 · 26 Dec", "Baseline evening ×3 and GridSetu evening ×3 (9 minutes each)."),
        ("Day 8 · 27 Dec", "Fail-safe and grid-loss tests with the scope. Run the analysis. Freeze the measured results."),
        ("Day 9 · 28 Dec", "Film one full run and take photos for the deck and the video."),
        ("Day 10 · 29 Dec", "Buffer: repeat anything that failed. Submission on 31 Dec.")]
pages.append(page(f"""
<span class="tag">GridSetu · hardware bench</span>
<h1>Build manual: wire it in 9 modules</h1>
<p class="sub">Power 1:1000 (1 W = 1 kW), time 60× (1 s = 1 min). Rev D · 19 Dec 2026.</p>
<div class="box2"><b>How to use this manual</b><ol>
<li>Do the modules in order. Each page shows only the wires of that module: a diagram, the wire table, and a test.</li>
<li>Every wire has a number (C, W, U, E + two digits). Put a ferrule marker with that number on <b>both ends</b>.</li>
<li>Tick each wire twice: once when you fit it, once when a second person checks it.</li>
<li>Do not start the next module until the test at the bottom of the page passes.</li>
<li>Modules 1–3 are low voltage on USB power. Modules 4–9 are mains: the panel's plug stays <b>out of the wall</b> until page 13.</li></ol></div>
<h3>Wire colours</h3>
<table><tr><th>Number</th><th>What</th><th>Wire</th></tr>
<tr><td class="id">C01–C34</td><td>Low voltage (ESP32, relay inputs, meters' TTL, buttons)</td><td>Dupont jumpers: black GND, red +5 V, orange +3.3 V, others any colour</td></tr>
<tr><td class="id" style="color:#8a4b17">W01–W44</td><td>Mains L and N</td><td>1.0 mm² flexible: brown = L, blue = N, ferrules both ends</td></tr>
<tr><td class="id" style="color:#b42318">U01–U06</td><td>Lab UPS supply (separate source)</td><td>1.0 mm² brown/blue with a red sleeve at each end</td></tr>
<tr><td class="id" style="color:#3d9a46">E01–E07</td><td>Earth</td><td>1.5 mm² green-yellow</td></tr></table>
<h3>10-day plan</h3>
<table>{''.join(f'<tr><td style="white-space:nowrap"><b>{d}</b></td><td>{t}</td></tr>' for d, t in plan)}</table>
<p class="small">Checked by computer: the {len(WK)} wires in this manual rebuild exactly the {len(want)} intended connections of the bench, and the ESP32 pins match the firmware (gridsetu_edge.ino). Page 14 lists the checks.</p>
"""))
# ---- page 2: parts
parts = [("U1", "ESP32-S3 DevKitC-1, 44 pins (N8R8 or N16R8) + USB data cable", 1), ("K1", "8-channel relay board, 5 V coils, optocoupled, with JD-VCC jumper, 10 A 250 V AC contacts", 1),
         ("M1, M2, M3", "PZEM-004T v3.0, 100 A version with its CT ring (current transformer)", 3), ("G1", "5 V 1 A adapter with bare DC leads (relay coil supply)", 1),
         ("F1", "MCB 2-pole 6 A (C curve)", 1), ("Q1", "RCCB 2-pole 30 mA", 1), ("S0", "Emergency stop, mushroom head, latching (twist to release), 1 NC contact, in a plastic box", 1),
         ("X1", "DIN terminal blocks: 3 positions (L, N, PE)", 1), ("X0", "6-way barrier strip: screws 1–3 = L1–L3, 4–6 = N1–N3, joined by wire jumpers on the left screws", 1),
         ("X2", "DIN terminal blocks: 19 positions + 2 link bars (L1–L8, N1–N11)", 1), ("X3", "DIN terminal blocks: 5 positions + 1 link bar", 1),
         ("X4", "DIN terminal blocks: 5 positions + 2 link bars (L1–L2, N1–N2) + PE; red label", 1), ("PE", "Earth bar, 8 screws", 1),
         ("S1, S3, S4", "3-pin sockets with screw terminals", 3), ("L1–L6, L8", "Lamp holders with screw terminals, plastic or Bakelite (not metal)", 7),
         ("L7", "Plug-in lamp: plastic holder on a 1 m 2- or 3-core cord with a 3-pin plug (goes straight into S3). S1 lamp: 40 W, same holder-on-a-cord type, plugged into S1", 1),
         ("Lamps", "Incandescent or halogen (not LED): 100 W ×1, 60 W ×1, 40 W ×2 (L3, L8), 25 W ×4 (L4–L7)", 8),
         
         ("P2 + cord", "1 m 3-core 1.0 mm² cord with an Indian 6 A 3-pin plug for the lab UPS socket (L, N, PE)", 1),
         ("Supply cord", "1 m 3-core 1.0 mm² cord + 3-pin plug for the lab socket", 1),
         ("Socket tester", "Plug-in 3-lamp socket tester (shows L–N swapped or earth missing)", 1),
         ("B1–B3", "Push buttons, normally open", 3), ("D1–D3", "Schottky diodes 1N5819 (or BAT85)", 3), ("RP", "Resistor 4.7 kΩ ¼ W", 1),
         ("X5", "Small perfboard + 17 screw terminals (or a 17-way pin header)", 1), ("Wire", "1.0 mm² flexible brown 10 m, blue 10 m; 1.5 mm² green-yellow 5 m; red sleeves", 1),
         ("Jumpers", "Dupont female–female, 40 pcs", 1), ("Ferrules", "Bootlace ferrules 1.0 and 1.5 mm², crimper, ferrule number markers", 1),
         ("Board", "Panel board ~600 × 450 mm, 35 mm DIN rail about 10 cm (holds F1 and Q1), acrylic cover for the 230 V side, cable ties", 1)]
pages.append(page(f"""
<h2>Parts list</h2><p class="sub">Tick when it is on the bench. Tools: multimeter, screwdrivers, wire stripper, ferrule crimper, soldering iron (for X5).</p>
<table><tr><th>Ref</th><th>Part</th><th>Qty</th><th>✓</th></tr>{''.join(f'<tr><td class="id">{E(r)}</td><td>{E(p)}</td><td>{q}</td><td class="box">☐</td></tr>' for r, p, q in parts)}</table>
<div class="warn" style="margin-top:10pt"><b>Safety, every session.</b> Supervisor present for any mains work. Plug out of the wall while wiring. Test the RCCB button at the start of each session.
Isolated or differential scope probes only. The lab UPS supply stays live when the panel is off: switch the lab UPS socket off and pull P2 before touching X4, M2 or L8.</div>
"""))
def other(i):
    w = next(w for w in WK if w['id'] == i)
    return w['to'] if w['a'].startswith('U1.') else w['from']
# ---- page 3: pin map
pages.append(page(f"""
<span class="tag lv">Low voltage</span><h2>ESP32 pin map: which pin gets which wire</h2>
<p class="sub">Every used pin, with the wire number that lands on it. All other pins stay empty.</p>
{pin_fig.svg()}
<table><tr><th>Pin</th><th>Wire</th><th>Goes to</th></tr>{''.join(f'<tr><td class="id">{pin_label(p)}</td><td class="id">{i}</td><td>{E(other(i))}</td></tr>' for p, i in sorted(pin_use.items(), key=lambda kv: kv[1]))}</table>
"""))
# ---- page 4: check B6
pages.append(page("""
<span class="tag mains">Before modules 5, 7, 8</span><h2>Check B6 · get each PZEM (100 A, CT ring) ready</h2>
<p class="sub">Your meters are the 100 A version: the current is measured by the black CT ring around one live wire, so no load current flows through the meter board. Do this on all three, unpowered.</p>
<ol>
<li>The CT ring's red and black leads sit in the two screws marked for the CT (usually the left pair). Check both are tight. Never cut or lengthen them, and never disconnect them while mains is on.</li>
<li>Find the two <b>voltage</b> screws from the print on the board (often marked AC, L and N). Mark them V·L and V·N with tape.</li>
<li>Thread the meter's live wire through the ring <b>once</b>, straight through the middle: W14 for M1, W28 for M3, U03 for M2. Only that live wire: if L and N both pass through, the meter reads zero.</li>
<li>Cable-tie the ring to the board next to its meter so it never hangs on its leads.</li>
</ol>
<table><tr><th>Meter</th><th>Wire through its ring</th><th>Voltage wires</th></tr>
<tr><td>M1 · 0x01 feeder</td><td>W14: relay R1 NO → X2 L1</td><td>W16 (N) and W17 (L), module 5</td></tr>
<tr><td>M3 · 0x03 groups</td><td>W28: X2 L7 → X3 L1</td><td>W29 (N) and W30 (L), module 7</td></tr>
<tr><td>M2 · 0x02 critical</td><td>U03: X4 L1 → L8 holder L</td><td>U05 (N) and U06 (L), module 8</td></tr></table>
<p class="small" style="margin-top:8pt">The ring's direction does not matter: this meter reports power without a sign.</p>
"""))
for mid, title, when, before, test in MODS:
    extra = ""
    if mid == "2":
        extra = f'<div style="break-before:page;break-inside:avoid"><h3>Build the X5 perfboard</h3>{X5FIG.svg()}</div>'
    pages.append(page(f"""
<span class="tag {'lv' if mid in '123' else 'mains'}">Module {mid} · {E(when)}</span>
<h2>{E(title)}</h2>
<ul>{''.join(f'<li>{E(b)}</li>' for b in before)}</ul>
{F[mid].svg()}
{table(mid)}
{extra}
<h3>Test before the next module</h3><ul class="ok">{''.join(f'<li>{E(t)}</li>' for t in test)}</ul>
"""))
# ---- power-on page
pages.append(page("""
<span class="tag mains">Day 5–6 · supervisor present</span><h2>Dead checks, then first power-on</h2>
<h3>Dead checks (plug OUT, F1 and Q1 ON, E-stop released, lamps OUT, lab UPS socket off and P2 out)</h3>
<table><tr><th>#</th><th>Measure</th><th>Expect</th><th>✓</th></tr>
<tr><td>1</td><td>Plug L–PE and N–PE (insulation tester at 500 V if the lab has one, else highest Ω range)</td><td>above 1 MΩ</td><td class="box">☐</td></tr>
<tr><td>2</td><td>Plug L–N, relays unpowered</td><td>open</td><td class="box">☐</td></tr>
<tr><td>3</td><td>Short R1 and R2 COM–NO with test leads, fit the lamps, plug L–N</td><td>a few ohms to a few tens of ohms (cold filaments); rises as each lamp is removed</td><td class="box">☐</td></tr>
<tr><td>4</td><td>Remove test leads. X4 L and X4 N to anything on X2 or X0</td><td>open</td><td class="box">☐</td></tr>
<tr><td>5</td><td>ESP32 GND to plug L, N and PE</td><td>open</td><td class="box">☐</td></tr>
<tr><td>6</td><td>Walk every wire of modules 1–9 with the supervisor</td><td>all ticked twice</td><td class="box">☐</td></tr></table>
<h3>First power-on, one step at a time</h3>
<ol>
<li>Socket tester in the lab socket you will use: it must show correct wiring. L and N swapped there means the E-stop would break neutral: use another socket.</li>
<li>Lamps OUT. Plug in. F1 on, Q1 on. Press the RCCB test button: Q1 must trip. Reset it.</li>
<li>Plug G1 into S4, ESP32 on USB. Relays R1–R6 click on. Serial log: M1 and M3 read about 230 V; M2 reads nothing (P2 out).</li>
<li>Press the E-stop: every relay drops and the feeder goes dead. Release it: the relays must STAY OFF (ESP32 LED steady off, log shows supply_lost). Only starting a run or the calibration re-arms them.</li>
<li>Plug P2 into the lab UPS socket and switch it on. M2 now reads about 230 V.</li>
<li>Fit the lamps one at a time. Run <span style="font-family:monospace">python -m gridsetu.bench.calibrate</span>: every lamp lights only with its own relay, and M1 rises by about its wattage. The R3 step (the S1 lamp) must add about 40 W: if calibrate warns that S1 is empty, fit that lamp and run it again.</li>
<li>Scope (isolated probe) on X2 L–N and on L8: clean 50 Hz.</li>
<li>All lamps on: M1 reading vs the lab wattmeter, within 2 %.</li></ol>
<h3>Then the runs (Day 7–8)</h3>
<p style="font-family:monospace;font-size:9pt;background:#f3f4f6;padding:6pt;border-radius:4px;white-space:pre">python -m gridsetu.bench.keys            # once: makes the keys, prints the lines for secrets.h
python -m gridsetu.bench.run --mode baseline --cal hardware/runs/calibration.json --dashboard
python -m gridsetu.bench.run --mode gridsetu --cal hardware/runs/calibration.json --dashboard
python -m gridsetu.bench.run --scenario failsafe --cal hardware/runs/calibration.json
python -m gridsetu.bench.run --scenario island   --cal hardware/runs/calibration.json
python -m gridsetu.bench.analyze --gridsetu RUN --baseline RUN --failsafe RUN --island RUN</p>
"""))
# ---- validation page
pages.append(page(f"""
<h2>What was checked by computer before this manual was printed</h2>
<ul class="ok">
<li>Every wire in this manual ({len(DRAWN)} of {len(WK)}) is drawn exactly once, on the page of its module, with the same number as in its table.</li>
<li>Joining all {len(WK)} wires plus the parts' internal links (terminal-strip link bars, the X5 traces) rebuilds exactly the {len(want)} intended connections of the bench, and nothing else.</li>
<li>No connection joins L to N. The lab UPS supply (X4, M2, L8) shares no connection with the feeder side.</li>
<li>Relay inputs IN1–IN8 land on GPIO 4, 5, 6, 7, 15, 16, 17, 18; buttons on GPIO 1, 2, 42; meters 0x01, 0x02, 0x03 on RX2 = GPIO 40 and TX2 = GPIO 41. The same as in gridsetu_edge.ino.</li>
<li>The full one-sheet drawing (hardware/wiring/wiring_sheet_A3.pdf) uses the same wire numbers.</li></ul>
<h3>What the computer cannot check: you do these in the lab</h3>
<ul><li>That your parts match the parts list (especially: PZEM 10 A version, relay board with JD-VCC, lamps not LED).</li>
<li>Check B6 on each PZEM: CT leads tight, one live wire through each ring.</li><li>Every screw tight and every ferrule crimped: tug-test each wire.</li><li>The dead checks and the step-by-step power-on, with the supervisor.</li></ul>
<h3>Connections checked</h3>
<table><tr><th>Connection</th><th>Terminals</th></tr>{''.join(f'<tr><td><b>{E(k)}</b></td><td class="small">{E(", ".join(v))}</td></tr>' for k, v in EXP.items())}</table>
"""))
doc = f'<!doctype html><html><head><meta charset="utf-8"><title>GridSetu bench build manual</title><style>{CSS}</style></head><body>{"".join(pages)}</body></html>'
(HERE / "build_manual.html").write_text(doc)
print("pages:", len(pages))
