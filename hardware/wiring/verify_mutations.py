"""Proves verify_electrical.py catches real mistakes: injects 12 deliberate faults one at a time into a
temporary copy and checks that each is reported. Writes verify_mutations.json."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
src = HERE.parents[1]
TMP = Path(tempfile.mkdtemp())
out = []
muts = [
 ("W16 neutral relay to L bar (L-N short)", lambda w: w.update(b="X2.L1b") if w["id"]=="W16" else None),
 ("UPS lamp neutral to grid neutral (back-feed)", lambda w: w.update(b="X2.N3b") if w["id"]=="U05" else None),
 ("lamp N to earth bar", lambda w: w.update(b="PE.8") if w["id"]=="W20" else None),
 ("L5 fed before M3 (bypass)", lambda w: w.update(a="X2.L3b") if w["id"]=="W33" else None),
 ("L3 wired to R8 output", lambda w: w.update(a="K1.R8.NO") if w["id"]=="W24" else None),
 ("socket S3 earth missing", lambda w: w.update(b="S3.PE") if w["id"]=="E05" else None),
 ("relay IN3 on wrong GPIO", lambda w: w.update(b="U1.D27") if w["id"]=="C04" else None),
 ("PZEM 3V3 jumper to mains bus", lambda w: w.update(a="X2.L4t") if w["id"]=="C23" else None),
 ("E-stop bypassed", lambda w: w.update(a="Q1.2") if w["id"]=="W08" else None),
 ("UPS input before breaker relays", lambda w: w.update(a="X0.L1b") if w["id"]=="W42" else None),
 ("blue wire used for L", lambda w: w.update(kind="N") if w["id"]=="W19" else None),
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
