"""Drawing primitives for the one-sheet wiring diagram. Every component registers its body
rectangle and its terminals (x, y, dir) so the validator can check geometry and connectivity."""
from html import escape as esc

class Sheet:
    def __init__(s, W, H):
        s.W, s.H = W, H
        s.svg = []          # component layer
        s.top = []          # labels above wires
        s.T = {}            # terminal -> (x, y, dir, comp)
        s.bodies = {}       # comp -> (x, y, w, h)
        s.links = []        # internal connections (same node inside a part)
        s.desc = {}         # terminal -> human text

    def reg(s, comp, name, x, y, d, text=None):
        k = f"{comp}.{name}"
        assert k not in s.T, k
        s.T[k] = (x, y, d, comp)
        s.desc[k] = text or k

    def body(s, comp, x, y, w, h):
        s.bodies[comp] = (x, y, w, h)

    def tx(s, x, y, t, a="start", f=12, w=False, c="#15191d", layer=None, rot=None):
        r = f' transform="rotate({rot} {x} {y})"' if rot else ""
        (layer if layer is not None else s.svg).append(
            f'<text x="{x}" y="{y}" text-anchor="{a}" font-size="{f}" fill="{c}"{" font-weight=\'600\'" if w else ""}{r}>{esc(str(t))}</text>')

    def screw(s, x, y):
        s.svg.append(f'<circle cx="{x}" cy="{y}" r="6" fill="#d8dbdf" stroke="#4d535a" stroke-width="1.3"/>'
                     f'<path d="M{x-3.6} {y+3.6}L{x+3.6} {y-3.6}" stroke="#4d535a" stroke-width="1.5"/>')

    def pin(s, x, y):
        s.svg.append(f'<rect x="{x-4.5}" y="{y-4.5}" width="9" height="9" rx="1.5" fill="#d9b44a" stroke="#8a6d1c"/>')

    def rect(s, x, y, w, h, fill, stroke="none", rx=5, extra=""):
        s.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" {extra}/>')

    # ---------------- parts ----------------
    def strip(s, cid, x, y, pos, label, links=(), lab_side="up", name=None):
        w = 34 * len(pos)
        s.body(cid, x, y, w, 60)
        s.rect(x, y, w, 60, "#cfd3d8", "#8a9097", 3)
        for i, p in enumerate(pos):
            cx = x + 17 + i * 34
            if i:
                s.svg.append(f'<line x1="{cx-17}" y1="{y}" x2="{cx-17}" y2="{y+60}" stroke="#8a9097"/>')
            s.screw(cx, y + 12); s.screw(cx, y + 48)
            s.tx(cx, y + 34, p, "middle", 10, True)
            s.reg(cid, p + "t", cx, y + 12, "u", f"{name or cid} {p}, upper screw")
            s.reg(cid, p + "b", cx, y + 48, "d", f"{name or cid} {p}, lower screw")
            s.links.append((f"{cid}.{p}t", f"{cid}.{p}b"))
        for a, b, col in links:
            i, j = pos.index(a), pos.index(b)
            s.rect(x + 9 + i * 34, y + 21, (j - i) * 34 + 16, 4, col, rx=2)
            for k in range(i, j):
                s.links.append((f"{cid}.{pos[k]}t", f"{cid}.{pos[k+1]}t"))
        if lab_side == "up":
            s.tx(x, y - 8, label, "start", 12, True)
        elif lab_side == "right":
            s.tx(x + w + 10, y + 35, label, "start", 12, True)
        elif lab_side == "down":
            s.tx(x, y + 76, label, "start", 12, True)
        else:
            s.tx(x - 10, y + 35, label, "end", 12, True)

    def din(s, cid, x, y, label, top, bot, sub="", sp=34):
        s.body(cid, x, y, 80, 110)
        s.rect(x, y, 80, 110, "#f4f4f2", "#9aa0a6", 4)
        s.rect(x + 27, y + 44, 20, 24, "#2f3338", rx=3)
        for i, (n, t) in enumerate(top):
            sx = x + 20 + i * sp; s.screw(sx, y + 12); s.tx(sx, y + 34, n, "middle", 10)
            s.reg(cid, n, sx, y + 12, "u", f"{label}, top screw {n} ({t})")
        for i, (n, t) in enumerate(bot):
            sx = x + 20 + i * sp; s.screw(sx, y + 98); s.tx(sx, y + 86, n, "middle", 10)
            s.reg(cid, n, sx, y + 98, "d", f"{label}, bottom screw {n} ({t})")
        s.tx(x + 92, y + 52, label, "start", 12, True)
        if sub: s.tx(x + 92, y + 68, sub, "start", 11, c="#5b636b")

    def estop(s, cid, x, y):
        s.body(cid, x, y, 36, 80)
        s.rect(x, y, 36, 80, "#f2c230", "#9a7a10", 4)
        s.svg.append(f'<circle cx="{x+18}" cy="{y+40}" r="13" fill="#c0281e"/>')
        s.screw(x + 18, y); s.screw(x + 18, y + 80)
        s.tx(x + 28, y + 14, "11", "start", 10); s.tx(x + 28, y + 74, "12", "start", 10)
        s.reg(cid, "11", x + 18, y, "u", "E-stop S0, NC contact 11")
        s.reg(cid, "12", x + 18, y + 80, "d", "E-stop S0, NC contact 12")
        s.tx(x + 72, y + 38, "S0 · E-stop", "start", 12, True); s.tx(x + 72, y + 54, "NC contact 11–12", "start", 11, c="#5b636b")

    def pzem(s, cid, x, y, addr, role, ttl_up=False):
        W, H = 270, 150
        s.body(cid, x, y, W, H)
        s.rect(x, y, W, H, "#2b4a8a", rx=6)
        mains_y = y + 140
        s.rect(x + 8, y + 126, 140, 24, "#2f7d3a", rx=2)
        for i, (k, l) in enumerate([("CT1", "CT"), ("CT2", "CT"), ("VL", "V·L"), ("VN", "V·N")]):
            xx = x + 25 + i * 35; s.screw(xx, mains_y); s.tx(xx, y + 118, l, "middle", 10, c="#fff")
            if k in ("VL", "VN"):
                s.reg(cid, k, xx, mains_y, "d", f"{cid} PZEM, voltage screw {l}")
        s.tx(x + 42, y + 104, "CT ring leads", "middle", 9, c="#ffd7d2")
        ty = y if ttl_up else y + H
        for i, k in enumerate(["5V", "RX", "TX", "GND"]):
            xx = x + 175 + i * 25; s.pin(xx, ty); s.tx(xx, (y + 20) if ttl_up else (y + H - 10), k, "middle", 9.5, c="#fff")
            s.reg(cid, k, xx, ty, "u" if ttl_up else "d", f"{cid} PZEM, TTL pin {k}")
        s.tx(x + 14, y + 30 + (14 if ttl_up else 0), f"{cid} · PZEM-004T v3, 100 A + CT", "start", 13, True, "#fff")
        s.tx(x + 14, y + 48 + (14 if ttl_up else 0), f"address {addr} · {role}", "start", 11, c="#dbe4f5")
        s.tx(x + 14, y + 66 + (14 if ttl_up else 0), "V·L / V·N as printed on your board", "start", 10, c="#b9c8e8")

    def lamp_down(s, cid, x, y, watts, col="#3b4148"):
        s.body(cid, x, y, 60, 34)
        s.svg.append(f'<circle cx="{x+30}" cy="{y-20}" r="19" fill="#fff1c9" stroke="#d9b44a"/>')
        s.rect(x, y, 60, 34, col, rx=4)
        s.screw(x + 15, y + 34); s.screw(x + 45, y + 34)
        s.tx(x + 15, y + 22, "L", "middle", 10, c="#fff"); s.tx(x + 45, y + 22, "N", "middle", 10, c="#fff")
        s.tx(x + 30, y - 46, f"{cid}", "middle", 12, True); s.tx(x + 30, y - 60, watts, "middle", 11, c="#5b636b")
        s.reg(cid, "L", x + 15, y + 34, "d", f"lamp {cid} holder, L screw")
        s.reg(cid, "N", x + 45, y + 34, "d", f"lamp {cid} holder, N screw")

    def lamp_up(s, cid, x, y, watts, col):
        s.body(cid, x, y, 60, 34)
        s.rect(x, y, 60, 34, col, rx=4)
        s.svg.append(f'<circle cx="{x+30}" cy="{y+56}" r="19" fill="#fff1c9" stroke="#d9b44a"/>')
        s.screw(x + 15, y); s.screw(x + 45, y)
        s.tx(x + 15, y + 24, "L", "middle", 10, c="#fff"); s.tx(x + 45, y + 24, "N", "middle", 10, c="#fff")
        s.tx(x + 30, y + 94, f"{cid} · {watts}", "middle", 12, True)
        s.reg(cid, "L", x + 15, y, "u", f"lamp {cid} holder, L screw")
        s.reg(cid, "N", x + 45, y, "u", f"lamp {cid} holder, N screw")

    def socket(s, cid, x, y, label, face="d"):
        s.body(cid, x, y, 140, 60)
        s.rect(x, y, 140, 60, "#f4f4f2", "#9aa0a6", 5)
        yy = y + 60 if face == "d" else y
        for n, dx in (("L", 25), ("N", 65), ("PE", 105)):
            s.screw(x + dx, yy); s.tx(x + dx, (y + 46) if face == "d" else (y + 24), n, "middle", 10)
            s.reg(cid, n, x + dx, yy, face, f"{label}, {n} screw")
        s.tx(x + 70, (y + 24) if face == "d" else (y + 48), label, "middle", 11.5, True)

    def pebar(s, cid, x, y, names, sp=40, face="u"):
        w = len(names) * sp + 10
        s.body(cid, x, y, w, 22)
        s.rect(x, y, w, 22, "#3d9a46", rx=3)
        for i, n in enumerate(names):
            cx = x + 5 + sp // 2 + i * sp
            s.screw(cx, y + 11)
            s.reg(cid, str(i + 1), cx, y + 11, face, f"earth bar PE, screw {i+1} ({n})")
            s.tx(cx, y + (44 if face == "u" else -10), str(i + 1), "middle", 10)
        for i in range(len(names) - 1):
            s.links.append((f"{cid}.{i+1}", f"{cid}.{i+2}"))
        s.tx(x, y + (60 if face == "u" else -26), "PE · earth bar (1.5 mm² green-yellow to each item)", "start", 12, True)

    def box(s, cid, x, y, w, h, label, sub="", fill="#eceef0", fg="#15191d", stroke="#9aa0a6"):
        s.body(cid, x, y, w, h)
        s.rect(x, y, w, h, fill, stroke, 6)
        s.tx(x + w / 2, y + h / 2 - (3 if sub else -4), label, "middle", 13, True, fg)
        if sub: s.tx(x + w / 2, y + h / 2 + 15, sub, "middle", 11, c=fg if fg != "#15191d" else "#5b636b")

    def relay8(s, cid, x, y):
        s.body(cid, x, y, 520, 180)
        s.rect(x, y, 520, 180, "#1e6b3a", rx=6)
        for i in range(8):
            bx = x + 12 + i * 58
            s.rect(bx, y + 6, 52, 26, "#1f5fbf", rx=2)
            s.rect(bx + 4, y + 58, 44, 40, "#2a62c9", "#173d80", 3)
            s.tx(bx + 26, y + 83, f"R{i+1}", "middle", 13, True, "#fff")
            for j, n in enumerate(["NO", "COM", "NC"]):
                sx = bx + 9 + j * 17
                s.screw(sx, y + 19); s.tx(sx, y + 46, n, "middle", 7.5, c="#fff")
                s.reg(cid, f"R{i+1}.{n}", sx, y + 19, "u", f"relay board K1, relay R{i+1}, {n} screw")
        for k, p in enumerate(["GND", "IN1", "IN2", "IN3", "IN4", "IN5", "IN6", "IN7", "IN8", "VCC"]):
            yy = y + 14 + k * 16
            s.pin(x + 512, yy); s.tx(x + 502, yy + 4, p, "end", 9.5, c="#fff")
            s.reg(cid, p, x + 512, yy, "r", f"relay board K1, input header pin {p}")
        for p, dx, lab in (("JDGND", 360, "GND"), ("JDVCC", 430, "JD-VCC")):
            s.pin(x + dx, y + 170); s.tx(x + dx, y + 158, lab, "middle", 9, c="#fff")
            s.reg(cid, p, x + dx, y + 170, "d", f"relay board K1, power header pin {lab}{' (next to JD-VCC)' if lab=='GND' else ''}")
        s.pin(x + 395, y + 170); s.tx(x + 395, y + 158, "VCC", "middle", 9, c="#fff")
        s.tx(x + 345, y + 196, "jumper VCC–JD-VCC removed", "end", 10.5, True, "#b42318")
        s.tx(x + 16, y + 126, "K1 · 8-channel relay board, 5 V coils, optocoupled", "start", 12.5, True, "#fff")
        s.tx(x + 16, y + 142, "contacts 10 A 250 V AC · inputs active low", "start", 11, c="#cfe8d6")

    def esp32(s, cid, x, y):
        # ESP32-S3-DevKitC-1, component side up, USB at the bottom. Real header order, 22 pins a side.
        # Terminal ids stay functional (VIN = the 5V pin, RX2/TX2 = the meter-bus UART pins, GND/GND2 = two G pins).
        L = ["3V3", "3V3B", "RST", "G4", "G5", "G6", "G7", "G15", "G16", "G17", "G18", "G8", "G3", "G46", "G9", "G10",
             "G11", "G12", "G13", "G14", "VIN", "GND"]
        R = ["GND2", "TX", "RX", "G1", "G2", "G42", "G41_TX2", "G40_RX2", "G39", "G38", "G37", "G36", "G35", "G0", "G45",
             "G48", "G47", "G21", "G20", "G19", "GNDB", "GNDC"]
        ren = {"G41_TX2": "TX2", "G40_RX2": "RX2"}
        printed = lambda p: {"VIN": "5V", "GND": "G", "GND2": "G", "GNDB": "G", "GNDC": "G", "3V3B": "3V3", "TX2": "41", "RX2": "40"}.get(p, p[1:] if p[:1] == "G" and p[1:].isdigit() else p)
        G = {}
        for p in L + R:
            q = ren.get(p, p)
            if q[:1] == "G" and q[1:].isdigit(): G[q] = int(q[1:])
        G["TX2"], G["RX2"] = 41, 40
        pitch, top = 15, 30
        h = top + 21 * pitch + 22
        s.body(cid, x + 8, y, 134, h)
        s.rect(x + 8, y, 134, h, "#1d2126", rx=6)
        s.rect(x + 38, y + 6, 74, 40, "#aab0b6", rx=3); s.rect(x + 58, y + h - 10, 34, 16, "#8e959c", rx=3)
        s.tx(x + 75, y + 30, "ESP32-S3", "middle", 12, True, "#15191d")
        def desc(q):
            pr = printed(q)
            extra = {"VIN": " (5 V)", "GND": " (left row, bottom)", "GND2": " (right row, top)"}.get(q, "")
            return f"ESP32-S3 U1, pin {pr}" + (f" (GPIO {G[q]})" if q in G else "") + extra
        for i, p in enumerate(L):
            q = ren.get(p, p); yy = y + top + i * pitch; s.pin(x, yy); s.tx(x + 14, yy + 4, printed(q), "start", 9.5, c="#fff")
            s.reg(cid, q, x, yy, "l", desc(q))
        for i, p in enumerate(R):
            q = ren.get(p, p); yy = y + top + i * pitch; s.pin(x + 150, yy); s.tx(x + 136, yy + 4, printed(q), "end", 9.5, c="#fff")
            s.reg(cid, q, x + 150, yy, "r", desc(q))
        s.tx(x, y + h + 18, "U1 · ESP32-S3 DevKitC-1 (44 pins)", "start", 12.5, True)
        s.tx(x, y + h + 33, "USB (UART port) from the lab laptop", "start", 11, c="#5b636b")
        return G

    def button(s, cid, x, y, col, gpio):
        s.body(cid, x, y, 74, 40)
        s.rect(x, y, 74, 40, "#e6e8ea", "#9aa0a6", 6)
        s.svg.append(f'<circle cx="{x+37}" cy="{y+20}" r="13" fill="{col}"/>')
        s.pin(x, y + 20); s.pin(x + 74, y + 20)
        s.tx(x + 8, y + 36, "1", "start", 9); s.tx(x + 66, y + 36, "2", "end", 9)
        s.tx(x, y - 5, f"{cid} · override, GPIO {gpio}", "start", 10.5, True)
        s.reg(cid, "1", x, y + 20, "l", f"button {cid}, terminal 1"); s.reg(cid, "2", x + 74, y + 20, "r", f"button {cid}, terminal 2")
