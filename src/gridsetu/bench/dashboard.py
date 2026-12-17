"""Lab dashboard: a local page on http://localhost:8765 for the jury during a live bench run.
It polls /state.json once a second; /run.json feeds the main dashboard's Bench page. No internet, no external scripts."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>GridSetu bench</title>
<style>body{font:15px system-ui,sans-serif;background:#111;color:#eee;margin:20px}
.k{display:inline-block;margin:0 22px 12px 0}.k b{display:block;font-size:30px}
.tag{background:#333;padding:3px 8px;border-radius:4px;font-size:12px;letter-spacing:.05em}
canvas{background:#1b1b1b;width:100%;height:320px}.bad{color:#ff6b5b}.ok{color:#5bd68a}</style></head>
<body><h2>GridSetu bench <span class="tag" id="label"></span></h2>
<div><span class="k">Sim time<b id="clock">-</b></span><span class="k">Feeder (M1)<b id="p1">-</b></span>
<span class="k">Net of solar<b id="net">-</b></span><span class="k">Critical (M2)<b id="p2">-</b></span>
<span class="k">Battery SoC (VIRTUAL)<b id="soc">-</b></span><span class="k">Trips<b id="trips">-</b></span>
<span class="k">Paused groups<b id="paused">-</b></span><span class="k">Rejected cmds<b id="rej">-</b></span></div>
<canvas id="c" width="1200" height="320"></canvas>
<p style="opacity:.7">Solar is EMULATED from the simulator's peak-day profile. Limit 300 W = 300 kW at 1:1000.
1 bench second = 1 simulated minute.</p>
<script>
const c=document.getElementById('c'),g=c.getContext('2d');
function line(h,key,col,ymax){g.strokeStyle=col;g.lineWidth=2;g.beginPath();
 h.forEach((r,i)=>{const x=i/(Math.max(h.length-1,1))*c.width,y=c.height-(r[key]/ymax)*c.height;i?g.lineTo(x,y):g.moveTo(x,y)});g.stroke();}
async function tick(){try{const s=await (await fetch('state.json')).json();
 document.getElementById('label').textContent=s.label||'';
 for(const k of ['clock','p1','net','p2','soc','trips','paused','rej']){const e=document.getElementById(k);if(!e)continue;
  const v={clock:s.sim_time,p1:s.p1+' W',net:s.net_w+' W',p2:s.p2+' W',soc:s.soc_wh+' Wh',trips:s.trips,
   paused:s.paused||'none',rej:s.rej}[k];e.textContent=v;}
 document.getElementById('trips').className=s.trips>0?'bad':'ok';
 g.clearRect(0,0,c.width,c.height);const ymax=400;
 g.strokeStyle='#ff6b5b';g.setLineDash([6,6]);g.beginPath();g.moveTo(0,c.height-300/ymax*c.height);
 g.lineTo(c.width,c.height-300/ymax*c.height);g.stroke();g.setLineDash([]);
 line(s.history||[],'p1','#7fb3ff',ymax);line(s.history||[],'net_w','#f5c542',ymax);
}catch(e){} setTimeout(tick,1000);} tick();
</script></body></html>"""


def serve(ctl, port: int = 8765):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.startswith("/run.json"):          # same shape as a recorded replay
                from .replay import build
                try:
                    doc = build(ctl.run_dir)
                except (OSError, ValueError, KeyError):    # files not ready yet
                    doc = None
                if doc:
                    label = getattr(ctl, "label", "") or doc["label"]
                    doc.update(label=label, source="bench" if label.startswith("MEASURED") else "emulated")
                body = json.dumps(doc).encode()
                ctype = "application/json"
            elif self.path.startswith("/state.json"):
                body = json.dumps({**ctl.state, "history": ctl.history[-540:],
                                   "label": getattr(ctl, "label", "")}).encode()
                ctype = "application/json"
            else:
                body, ctype = PAGE.encode(), "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")      # the dashboard page reads this
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"dashboard on http://localhost:{port}")
    return srv
