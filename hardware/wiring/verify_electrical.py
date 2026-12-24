"""Second and third validation passes for the bench wiring, independent of manual.py's net check.

Pass 2 (electrical behaviour): builds the circuit from wirekeys.json + links.json + a model of every
switching part, then tries every state of R1-R8, F1, Q1 and the E-stop (2048 states), for both
outcomes of check B6. In every state it checks: no L-N / L-PE / N-PE short, no path between the grid
and the UPS output, every load is live exactly when it should be, every grid load is metered by M1
(and the groups by M3, L8 by M2), and an open breaker (R1+R2) leaves the feeder dead on both poles.

Pass 3 (rules and cross-source): wire colour/size matches its net, at most 2 conductors per screw,
low-voltage terminals never on a mains net, every earth point reaches the supply earth, and the
relay roles in the wiring match src/gridsetu/bench/config.py and the firmware's pins, keys and
safe state.

Writes verify_electrical.json and exits 1 on any failure.
"""
import itertools, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WK = json.loads((HERE / "wirekeys.json").read_text())
LINKS = json.loads((HERE / "links.json").read_text())
INO = (HERE.parent / "firmware" / "gridsetu_edge" / "gridsetu_edge.ino").read_text()
CFG = (ROOT / "src" / "gridsetu" / "bench" / "config.py").read_text()

fails, notes = [], []
def fail(m):
    fails.append(m)


class DSU:
    def __init__(s): s.p = {}
    def f(s, x):
        s.p.setdefault(x, x)
        while s.p[x] != x:
            s.p[x] = s.p[s.p[x]]; x = s.p[x]
        return x
    def u(s, a, b): s.p[s.f(a)] = s.f(b)


RELAYS = [f"R{i}" for i in range(1, 9)]
# loads: (name, L terminal, N terminal) - impedances, never shorts
LOADS = [("L1", "L1.L", "L1.N"), ("L2", "L2.L", "L2.N"), ("L3", "L3.L", "L3.N"), ("L4", "L4.L", "L4.N"),
         ("L5", "L5.L", "L5.N"), ("L6", "L6.L", "L6.N"), ("S3 (P1 + L7)", "S3.L", "S3.N"),
         ("S1 (UPS input)", "S1.L", "S1.N"), ("S4 (G1 coil supply)", "S4.L", "S4.N"), ("L8", "L8.L", "L8.N")]
SHUNTS = {"M1": ("M1.Iin", "M1.Iout"), "M2": ("M2.Iin", "M2.Iout"), "M3": ("M3.Iin", "M3.Iout")}


def expected_live(st):
    up = st["F1"] and st["Q1"] and st["S0"]
    feed = up and st["R1"] and st["R2"]
    e = {"S4 (G1 coil supply)": up, "L1": feed, "L2": feed, "L3": feed and st["R7"], "L4": feed and st["R8"],
         "L5": feed and st["R4"], "L6": feed and st["R5"], "S3 (P1 + L7)": feed and st["R6"], "S1 (UPS input)": feed and st["R3"]}
    return e


def build(st, b6_joined, drop_shunt=None, include_shunt=True):
    d = DSU()
    for w in WK:
        if w["cond"] and b6_joined:
            continue                      # dashed V·L wire left out
        d.u(w["a"], w["b"])
    for a, b in LINKS:
        d.u(a, b)
    if b6_joined:                         # V·L joined to the shunt inside the PZEM
        for m in ("M1", "M2", "M3"):
            d.u(f"{m}.VL", f"{m}.Iin")
    if st["F1"]:
        d.u("F1.1", "F1.2"); d.u("F1.3", "F1.4")
    if st["Q1"]:
        d.u("Q1.1", "Q1.2"); d.u("Q1.3", "Q1.4")
    if st["S0"]:
        d.u("S0.11", "S0.12")
    for r in RELAYS:
        if st[r]:
            d.u(f"K1.{r}.COM", f"K1.{r}.NO")
    for m, (a, b) in SHUNTS.items():
        if m != drop_shunt:
            d.u(a, b)
    return d


SRC = {"grid L": "CORD.L", "grid N": "CORD.N", "earth": "CORD.PE", "UPS L": "P2.L", "UPS N": "P2.N"}
states = 0
for bits in itertools.product([0, 1], repeat=11):
    st = dict(zip(RELAYS + ["F1", "Q1", "S0"], map(bool, bits)))
    exp = expected_live(st)
    for b6 in (True, False):
        states += 1
        d = build(st, b6)
        roots = {k: d.f(v) for k, v in SRC.items()}
        names = list(roots)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                if roots[names[i]] == roots[names[j]]:
                    fail(f"SHORT {names[i]} = {names[j]} in state {st} (B6 joined={b6})")
        for name, lt, nt in LOADS:
            gl = d.f(lt) == roots["grid L"] and d.f(nt) == roots["grid N"]
            ul = d.f(lt) == roots["UPS L"] and d.f(nt) == roots["UPS N"]
            if name == "L8":
                if not ul or gl:
                    fail(f"L8 not fed by the UPS only, state {st}")
                continue
            if ul:
                fail(f"{name} fed from the UPS output, state {st}")
            if gl != exp[name]:
                fail(f"{name} live={gl}, expected {exp[name]}, state {st}")
            # half-live: one pole connected while the load should be off
            if not exp[name] and (d.f(lt) == roots["grid L"]) and name not in ("S4 (G1 coil supply)",):
                if st["F1"] and st["Q1"] and st["S0"] and not st["R1"] and not st["R2"]:
                    fail(f"{name} L pole still live with the breaker relays open, state {st}")
        # breaker open: both poles of the feeder dead
        if not (st["R1"] or st["R2"]):
            for tp in ("X2.L1t", "X2.N1t", "S1.L", "S1.N"):
                if d.f(tp) in (roots["grid L"], roots["grid N"]):
                    fail(f"{tp} still connected to the grid with R1 and R2 open, state {st}")
        # metering: remove a shunt and the loads it should carry must go dead
        if b6 is False and any(exp.values()):
            for m, carried in (("M1", ["L1", "L2", "L3", "L4", "L5", "L6", "S3 (P1 + L7)", "S1 (UPS input)"]),
                               ("M3", ["L5", "L6", "S3 (P1 + L7)"])):
                d2 = build(st, b6, drop_shunt=m)
                r2L = d2.f("CORD.L")
                for name, lt, nt in LOADS:
                    if name in carried and exp.get(name) and d2.f(lt) == r2L:
                        fail(f"{name} bypasses {m}'s shunt, state {st}")
                    if m == "M1" and name == "S4 (G1 coil supply)" and d2.f(lt) != r2L and exp[name]:
                        fail("G1 supply passes through M1 (it must not be metered)")
                    if m == "M3" and name in ("L1", "L2", "L3", "L4", "S1 (UPS input)") and exp.get(name) and d2.f(lt) != r2L:
                        fail(f"{name} wrongly passes through M3")
    # end b6

# L8 through M2
for b6 in (True, False):
    st = {k: True for k in RELAYS + ["F1", "Q1", "S0"]}
    d2 = build(st, b6, drop_shunt="M2")
    if d2.f("L8.L") == d2.f("P2.L"):
        fail("L8 bypasses M2's shunt")

# meter voltage inputs see the right supply (all closed)
st = {k: True for k in RELAYS + ["F1", "Q1", "S0"]}
for b6 in (True, False):
    d = build(st, b6)
    for m, (L, N) in {"M1": ("CORD.L", "CORD.N"), "M3": ("CORD.L", "CORD.N"), "M2": ("P2.L", "P2.N")}.items():
        if d.f(f"{m}.VL") != d.f(L) or d.f(f"{m}.VN") != d.f(N):
            fail(f"{m} voltage inputs not across its supply (B6 joined={b6})")

# ---------------- pass 3: rules ----------------
d = build(st, False)
grid_L, grid_N, pe, ups_L, ups_N = (d.f(SRC[k]) for k in ("grid L", "grid N", "earth", "UPS L", "UPS N"))
# mains-side nets: anything reachable from the grid or UPS with every switch closed
mains_roots = {grid_L, grid_N, ups_L, ups_N, pe}
dd = DSU()
for w in WK: dd.u(w["a"], w["b"])
for a, b in LINKS: dd.u(a, b)
for x in ["F1.1|F1.2", "F1.3|F1.4", "Q1.1|Q1.2", "Q1.3|Q1.4", "S0.11|S0.12"] + [f"K1.R{i}.COM|K1.R{i}.NO" for i in range(1, 9)] + \
         [f"{m}.Iin|{m}.Iout" for m in ("M1", "M2", "M3")] + [f"{m}.VL|{m}.Iin" for m in ("M1", "M2", "M3")]:
    a, b = x.split("|"); dd.u(a, b)
for n, lt, nt in LOADS:
    dd.u(lt, nt)              # through the load: a whole mains island
mains = {dd.f("CORD.L"), dd.f("CORD.PE"), dd.f("P2.L"), dd.f("P2.PE")}
LV_PREFIX = ("U1.", "X5.", "B1.", "B2.", "B3.", "G1.")
LV_TERMS = {t for w in WK for t in (w["a"], w["b"])
            if t.startswith(LV_PREFIX) or re.match(r"K1\.(IN\d|VCC|GND|JD)", t) or re.match(r"M\d\.(5V|RX|TX|GND)$", t)}
for t in LV_TERMS:
    if dd.f(t) in mains:
        fail(f"low-voltage terminal {t} is on a mains net")

KIND_OK = {"L": {"L"}, "N": {"N"}, "PE": {"PE"}, "UL": {"UL"}, "UN": {"UN"}}
for w in WK:
    k = w["kind"]
    if k in ("G", "V5", "V3", "S"):
        if w["a"] not in LV_TERMS or w["b"] not in LV_TERMS:
            fail(f"{w['id']} is a jumper but lands on a mains terminal")
        continue
    a = d.f(w["a"])
    side = ("PE" if a == pe else "UL" if a == ups_L else "UN" if a == ups_N else None)
    if side is None:                       # grid side or a switched/segment net: judge by pole
        # find pole with all switches closed
        side = "L" if a == grid_L else "N" if a == grid_N else None
    if side is None:
        fail(f"{w['id']} on no known net"); continue
    if k not in KIND_OK[side]:
        fail(f"{w['id']} kind {k} on the {side} net")

count = {}
for w in WK:
    for t in (w["a"], w["b"]):
        count[t] = count.get(t, 0) + 1
for t, n in count.items():
    if n > 2:
        fail(f"{t} has {n} conductors under one screw")
two = sorted(t for t, n in count.items() if n == 2)
notes.append("Two conductors under one screw (allowed, use a twin ferrule or two ferrules): " + ", ".join(two))

for t in ["X1.PEt", "S1.PE", "S3.PE", "S4.PE", "X4.PEt", "DIN.E", "SHELF.E", "P2.PE"]:
    if d.f(t) != pe:
        fail(f"earth point {t} does not reach the supply earth")

# cross-source: config.py roles
roles = dict(re.findall(r'"(G\d)": "(R\d)"', CFG.split("GROUP_RELAY")[1].split("\n")[0]))
lamp = dict(re.findall(r'"(G\d)": "(L\d)"', CFG.split("GROUP_LAMP")[1].split("\n")[0]))
batt = re.search(r'BATTERY_RELAY = "(R\d)"', CFG).group(1)
prof = dict(re.findall(r'"(L\d)": "(R\d)"', CFG.split("PROFILE_RELAYS")[1].split("\n")[0]))
LOAD_OF = {"L5": "L5", "L6": "L6", "L7": "S3 (P1 + L7)", "L3": "L3", "L4": "L4"}
def relay_controls(r, load_name):
    st0 = {k: True for k in RELAYS + ["F1", "Q1", "S0"]}
    on, off = dict(st0), dict(st0); off[r] = False
    lt = next(l for l in LOADS if l[0] == load_name)
    a, b = build(on, False), build(off, False)
    return a.f(lt[1]) == a.f("CORD.L") and b.f(lt[1]) != b.f("CORD.L")
for g, r in roles.items():
    if not relay_controls(r, LOAD_OF[lamp[g]]):
        fail(f"config.py says {g} ({lamp[g]}) is switched by {r}, the wiring disagrees")
for l, r in prof.items():
    if not relay_controls(r, LOAD_OF[l]):
        fail(f"config.py says {l} is switched by {r}, the wiring disagrees")
if not relay_controls(batt, "S1 (UPS input)"):
    fail(f"config.py BATTERY_RELAY {batt} does not switch the UPS input")

# firmware: pins, addresses, safe states, trip opens both poles
pins = [int(x) for x in re.search(r"RELAY_PIN\[8\]\s*=\s*\{([^}]*)\}", INO).group(1).split(",")]
gpio_of = {f"K1.IN{i+1}": p for i, p in enumerate(pins)}
for w in WK:
    if w["a"] in gpio_of and w["b"] != f"U1.D{gpio_of[w['a']]}":
        fail(f"{w['id']}: {w['a']} goes to {w['b']}, firmware drives it from GPIO {gpio_of[w['a']]}")
btn = [int(x) for x in re.search(r"BTN_PIN\[3\]\s*=\s*\{([^}]*)\}", INO).group(1).split(",")]
for i, p in enumerate(btn):
    if not any(w["a"] == f"U1.D{p}" and w["b"] == f"B{i+1}.1" for w in WK):
        fail(f"button B{i+1} not on GPIO {p}")
for m, a in (("m1", "0x01"), ("m2", "0x02"), ("m3", "0x03")):
    if not re.search(rf"PZEM004Tv30 {m}\(Serial2, PZEM_RX, PZEM_TX, {a}\)", INO):
        fail(f"firmware address for {m} is not {a}")
if "digitalWrite(RELAY_PIN[r], on ? LOW : HIGH)" not in INO:
    fail("firmware relay drive is not active-low")
if not re.search(r"digitalWrite\(RELAY_PIN\[r\], HIGH\);\s*pinMode\(RELAY_PIN\[r\], OUTPUT\)", INO):
    fail("relay pins are not set HIGH (off) before becoming outputs: relays could chatter at boot")
for ev in ("breaker trip", "breaker reclose", "harness grid loss"):
    if len(re.findall(rf'setRelay\(R1, [^;]*"{ev}"\)', INO)) != 1 or len(re.findall(rf'setRelay\(R2, [^;]*"{ev}"\)', INO)) != 1:
        fail(f"firmware '{ev}' does not switch R1 and R2 together")
if not re.search(r"for \(int r = R3; r <= R6; \+\+r\) setRelay\(r, true, 0, \"watchdog\"\)", INO):
    fail("watchdog safe state is not R3..R6 on")
for pat, msg in [(r"if \(\+\+m1Miss >= 3\) latchSupplyLoss\(\)", "supply-loss interlock missing"),
                 (r"for \(int r = R1; r <= R8; \+\+r\) setRelay\(r, false, 0, \"supply lost\"\)", "interlock does not open every relay"),
                 (r"if \(supplyLatched && !\(strcmp\(cmd, \"reset\"\) == 0 && isHar\)\)", "latched state does not block commands"),
                 (r"static void watchdog\(\) \{\n  if \(supplyLatched\) return;", "watchdog can re-close relays while latched"),
                 (r"static void buttons\(\) \{\n  static uint32_t lastPress\[3\] = \{0, 0, 0\};\n  if \(supplyLatched\) return;", "buttons can re-close relays while latched"),
                 (r"void protection\(\) \{\n  uint32_t ms = millis\(\);\n  if \(supplyLatched\) return;", "breaker reclose can re-close relays while latched")]:
    if not re.search(pat, INO):
        fail("firmware: " + msg)
ok = not fails
res = {"states_checked": states, "pass": ok, "failures": fails[:50], "n_failures": len(fails), "notes": notes,
       "checks": ["no L-N, L-PE, N-PE short", "grid and UPS output never joined", "every load live exactly when expected",
                  "breaker relays open leave X2 and S1 dead on both poles", "M1 meters every grid load, M3 the groups, M2 L8",
                  "meter voltage inputs across their supply", "jumpers never on mains terminals", "wire colour matches its net",
                  "max 2 conductors per screw", "every earth point reaches supply earth", "relay roles match config.py",
                  "relay pins, buttons, meter addresses, active-low drive, safe boot, two-pole trip, watchdog state match the firmware",
                  "supply-loss interlock: E-stop, MCB or RCCB reset never restarts loads by itself"]}
(HERE / "verify_electrical.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
print(json.dumps({k: res[k] for k in ("states_checked", "pass", "n_failures")}), *fails[:10], sep="\n")
sys.exit(0 if ok else 1)
