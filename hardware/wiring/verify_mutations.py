"""Proves verify_electrical.py catches real mistakes: injects 12 deliberate faults one at a time into a
temporary copy and checks that each is reported. Writes verify_mutations.json."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = HERE.parents[1]
TMP = Path(tempfile.mkdtemp())
out = []
def by(a_, b_, **ch):
    return lambda w: w.update(**ch) if (w["a"], w["b"]) == (a_, b_) else None
muts = [
 ("neutral relay output to the L bar (L-N short)", by("K1.R2.NO", "X2.N1b", b="X2.L1b")),
 ("critical lamp L8 neutral to grid neutral (back-feed)", by("L8.N", "X4.N1t", b="X2.N3b")),
 ("lamp N to earth bar", by("L1.N", "X2.N3b", b="PE.8")),
 ("group feed bypasses M3's ring", by("X3.L3b", "K1.R4.COM", a="X2.L3b")),
 ("L3 wired to R8 output", by("K1.R7.NO", "L3.L", a="K1.R8.NO")),
 ("socket S3 earth missing", by("S3.PE", "PE.3", b="S3.PE")),
 ("relay IN3 on wrong GPIO", by("K1.IN3", "U1.G6", b="U1.G8")),
 ("PZEM 3V3 jumper to mains bus", by("M1.5V", "X5.M1_5V", a="X2.L4t")),
 ("E-stop bypassed", by("S0.12", "X0.L1t", a="Q1.2")),
 ("S1 feed before breaker relays", by("X2.L8b", "K1.R3.COM", a="X0.L1b")),
 ("blue wire used for L", by("X2.L3b", "L1.L", kind="N")),
 ("lamp L1 fed before M1's ring", by("X2.L3b", "L1.L", a="K1.R1.NO")),
]
for name, f in muts:
    d = TMP/'gs'; shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(src/'hardware', d/'hardware'); shutil.copytree(src/'src', d/'src')
    p = d/'hardware/wiring/wirekeys.json'; w = json.loads(p.read_text()); [f(x) for x in w]; p.write_text(json.dumps(w))
    r = subprocess.run([sys.executable, str(d/'hardware/wiring/verify_electrical.py')], capture_output=True, text=True)
    first = (r.stdout.splitlines()[1] if len(r.stdout.splitlines())>1 else '')[:110]
    out.append({"fault": name, "caught": r.returncode != 0, "report": first}); print(("CAUGHT " if r.returncode else "MISSED ") + name)
for name, old, newtxt in [("firmware trip opens only R1", 'setRelay(R2, false, 0, "breaker trip");', ''),
                          ("firmware: E-stop release restarts loads (interlock removed)", 'if (++m1Miss >= 3) latchSupplyLoss();', ''),
                          ("firmware: watchdog re-closes relays while latched", 'static void watchdog() {\n  if (supplyLatched) return;', 'static void watchdog() {')]:
    d = TMP/'gs'; shutil.rmtree(d, ignore_errors=True); shutil.copytree(src/'hardware', d/'hardware'); shutil.copytree(src/'src', d/'src')
    p = d/'hardware/firmware/gridsetu_edge/gridsetu_edge.ino'; t = p.read_text(); assert old in t, name; p.write_text(t.replace(old, newtxt, 1))
    r = subprocess.run([sys.executable, str(d/'hardware/wiring/verify_electrical.py')], capture_output=True, text=True)
    out.append({"fault": name, "caught": r.returncode != 0, "report": (r.stdout.splitlines()[1] if len(r.stdout.splitlines())>1 else "")[:110]})
    print(("CAUGHT " if r.returncode else "MISSED ") + name)
(HERE / "verify_mutations.json").write_text(json.dumps(out, indent=1))
shutil.rmtree(TMP, ignore_errors=True)
print(sum(o["caught"] for o in out), "of", len(out), "caught")
sys.exit(0 if all(o["caught"] for o in out) else 1)
