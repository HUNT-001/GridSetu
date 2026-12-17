import { useEffect, useMemo, useRef, useState } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Icon } from "@/components/icon";
import { IS_DEMO } from "@/lib/api";
import { cn } from "@/lib/utils";

/** The 1:1000 hardware bench: live watts from the three meters, an event timeline and the
 *  emulated prediction next to the measurement. Live reads the controller on this laptop;
 *  replay plays a recorded run (web/public/bench/*.json, written by `python -m gridsetu.bench.replay`). */

interface BenchEvent { t: number; sim: string; kind: string; tone: "ok" | "info" | "warn" | "bad"; text: string }
interface Replay {
  run_id: string; mode: string; scenario: string; source: string; label: string; limit_w: number; live: boolean;
  t: number[]; sim: string[]; p1: number[]; p2: number[]; p3: number[]; target: number[]; soc: number[];
  trips: number[]; rej: number[]; paused: string[]; events: BenchEvent[];
  predicted_p1?: (number | null)[]; predicted_run?: string;
}

const files = import.meta.glob<Replay>("../../public/bench/*.json", { eager: true, import: "default" });
const REPLAYS = Object.entries(files)
  .filter(([p]) => !p.endsWith("index.json"))
  .map(([p, doc]) => ({ key: p.split("/").pop() ?? p, doc }))
  .sort((a, b) => (a.doc.source === b.doc.source ? a.doc.mode.localeCompare(b.doc.mode) : a.doc.source === "bench" ? -1 : 1));
const LIVE_URL = "http://127.0.0.1:8765/run.json";
const TONE: Record<string, string> = { ok: "bg-emerald-500", info: "bg-sky-500", warn: "bg-amber-500", bad: "bg-red-500" };
const TONE_HEX: Record<string, string> = { ok: "#10b981", info: "#0ea5e9", warn: "#f59e0b", bad: "#ef4444" };

const name = (d: Replay) =>
  `${d.source === "bench" ? "Measured" : "Emulated"} · ${d.scenario} · ${d.mode === "gridsetu" ? "GridSetu" : "no coordination"}`;
const isMeasured = (d: Replay) => d.source === "bench" || d.label.startsWith("MEASURED");

interface Line { label: string; x: number[]; y: (number | null)[]; color: string; dash?: string; width?: number }

function LineChart({ lines, xMax, yMax, limit, cursor, events, onSeek, clock, height = 280, label }: {
  lines: Line[]; xMax: number; yMax: number; limit?: number; cursor: number; events?: BenchEvent[];
  onSeek?: (t: number) => void; clock: (t: number) => string; height?: number; label: string;
}) {
  const W = 1000, pl = 46, pr = 12, pt = 10, pb = 26;
  const sx = (v: number) => pl + (v / xMax) * (W - pl - pr);
  const sy = (v: number) => height - pb - (Math.min(v, yMax) / yMax) * (height - pt - pb);
  const ref = useRef<SVGSVGElement>(null);
  const step = xMax > 200 ? 60 : 10;
  const xt: number[] = [];
  for (let t = 0; t <= xMax; t += step) xt.push(t);
  const yt = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round((f * yMax) / 10) * 10);
  const path = (l: Line) => {
    let d = "", pen = false;
    l.x.forEach((x, i) => {
      const y = l.y[i];
      if (x > cursor || y == null) { pen = false; return; }
      d += `${pen ? "L" : "M"}${sx(x).toFixed(1)},${sy(y).toFixed(1)}`;
      pen = true;
    });
    return d;
  };
  const seek = (e: React.MouseEvent) => {
    if (!onSeek || !ref.current) return;
    const r = ref.current.getBoundingClientRect();
    const v = (((e.clientX - r.left) / r.width) * W - pl) / (W - pl - pr) * xMax;
    onSeek(Math.max(0, Math.min(xMax, v)));
  };
  return (
    <svg ref={ref} viewBox={`0 0 ${W} ${height}`} role="img" aria-label={label} onClick={seek}
      className={cn("w-full select-none", onSeek && "cursor-pointer")}>
      {yt.map((v) => (
        <g key={v}>
          <line x1={pl} x2={W - pr} y1={sy(v)} y2={sy(v)} stroke="currentColor" strokeOpacity={0.1} />
          <text x={pl - 6} y={sy(v) + 4} textAnchor="end" fontSize={11} fill="currentColor" opacity={0.55}>{v}</text>
        </g>
      ))}
      {xt.map((t) => (
        <text key={t} x={sx(t)} y={height - 8} textAnchor="middle" fontSize={11} fill="currentColor" opacity={0.55}>{clock(t)}</text>
      ))}
      {limit !== undefined && (
        <g>
          <line x1={pl} x2={W - pr} y1={sy(limit)} y2={sy(limit)} stroke="#ef4444" strokeDasharray="6 5" strokeWidth={1.5} />
          <text x={W - pr - 4} y={sy(limit) - 5} textAnchor="end" fontSize={11} fill="#ef4444">{limit} W limit</text>
        </g>
      )}
      {lines.map((l) => (
        <path key={l.label} d={path(l)} fill="none" stroke={l.color} strokeWidth={l.width ?? 2} strokeDasharray={l.dash}
          strokeLinejoin="round" strokeLinecap="round" />
      ))}
      {events?.filter((e) => e.t <= cursor).map((e, i) => (
        <g key={i}>
          <title>{`${e.sim} · ${e.text}`}</title>
          <line x1={sx(e.t)} x2={sx(e.t)} y1={height - pb - 9} y2={height - pb} stroke={TONE_HEX[e.tone]} strokeWidth={3} />
        </g>
      ))}
      <line x1={sx(cursor)} x2={sx(cursor)} y1={pt} y2={height - pb} stroke="currentColor" strokeOpacity={0.45} />
    </svg>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "bad" | "ok" }) {
  return (
    <div className="min-w-0">
      <div className="truncate text-[12.5px] text-muted-foreground">{label}</div>
      <div className={cn("num mt-1 text-[24px] font-medium leading-none tracking-tight",
        tone === "bad" && "text-red-500", tone === "ok" && "text-emerald-500")}>{value}</div>
    </div>
  );
}

export default function BenchPage() {
  const first = REPLAYS.find((r) => r.doc.mode === "gridsetu") ?? REPLAYS[0];
  const [mode, setMode] = useState<"replay" | "live">("replay");
  const [key, setKey] = useState(first?.key ?? "");
  const [cursor, setCursor] = useState(first ? (first.doc.t[first.doc.t.length - 1] ?? 0) : 0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(10);
  const [showBase, setShowBase] = useState(true);
  const [showPred, setShowPred] = useState(true);
  const [liveDoc, setLiveDoc] = useState<Replay | null>(null);
  const [liveErr, setLiveErr] = useState<string | null>(null);
  const cur = useRef(cursor);

  const replay = REPLAYS.find((r) => r.key === key)?.doc;
  const doc = mode === "live" ? liveDoc : replay ?? null;
  const end = doc ? (doc.t[doc.t.length - 1] ?? 0) : 0;
  const xMax = doc ? Math.max(end, doc.scenario === "evening" || doc.scenario === "" ? 540 : 60) : 540;
  const at = mode === "live" ? end : cursor;

  const seek = (t: number) => { cur.current = t; setCursor(t); };

  useEffect(() => {
    if (mode !== "live") return;
    let stop = false, timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const d = (await (await fetch(LIVE_URL, { cache: "no-store" })).json()) as Replay;
        if (!stop) { setLiveDoc(d); setLiveErr(null); }
      } catch {
        if (!stop) setLiveErr("No bench controller found on this computer (port 8765). Start a run with --dashboard, then retry.");
      }
      if (!stop) timer = setTimeout(tick, 1000);
    };
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [mode]);

  useEffect(() => {
    if (!playing || mode !== "replay") return;
    let raf = 0, last = performance.now();
    const loop = (now: number) => {
      const n = Math.min(end, cur.current + ((now - last) / 1000) * speed);
      last = now;
      seek(n);
      if (n >= end) { setPlaying(false); return; }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [playing, speed, mode, end]);

  const idx = useMemo(() => {
    if (!doc) return 0;
    let i = 0;
    while (i + 1 < doc.t.length && (doc.t[i + 1] ?? Infinity) <= at) i++;
    return i;
  }, [doc, at]);

  // Overlays: the no-coordination run of the same scenario and source, and the emulated prediction.
  const base = useMemo(() => {
    if (!doc || doc.mode !== "gridsetu") return null;
    return REPLAYS.find((r) => r.doc.mode === "baseline" && r.doc.scenario === doc.scenario
      && isMeasured(r.doc) === isMeasured(doc))?.doc ?? null;
  }, [doc]);
  const pred = useMemo(() => {
    if (!doc || doc.mode !== "gridsetu" || !isMeasured(doc)) return null;
    if (doc.predicted_p1) return { x: doc.t, y: doc.predicted_p1 };
    const e = REPLAYS.find((r) => r.doc.mode === "gridsetu" && r.doc.scenario === doc.scenario && !isMeasured(r.doc))?.doc;
    return e ? { x: e.t, y: e.p1 } : null;
  }, [doc]);

  if (!doc) {
    return (
      <Card><CardHeader><div>
        <CardTitle>Hardware bench</CardTitle>
        <CardDescription>{mode === "live"
          ? (liveErr ?? "Connecting to the bench controller...")
          : "No recorded run yet. Record one, then export it with python -m gridsetu.bench.replay export."}</CardDescription>
      </div></CardHeader>
        <CardContent>
          {!IS_DEMO && <Button onClick={() => setMode(mode === "live" ? "replay" : "live")}>
            {mode === "live" ? "Back to replay" : "Try live"}</Button>}
        </CardContent></Card>
    );
  }

  const clock = (t: number) => doc.sim[Math.min(Math.max(Math.round(t), 0), doc.sim.length - 1)] ?? "";
  const measured = isMeasured(doc);
  const lines: Line[] = [];
  if (showBase && base) lines.push({ label: "No coordination", x: base.t, y: base.p1, color: "var(--series-baseline)", width: 2 });
  if (showPred && pred) lines.push({ label: "Emulated prediction", x: pred.x, y: pred.y, color: "#f59e0b", dash: "5 4", width: 1.75 });
  lines.push({ label: "Feeder M1", x: doc.t, y: doc.p1, color: "var(--series-gridsetu)", width: 2.5 });
  const shown = doc.events.filter((e) => e.t <= at);
  const list = [...shown].reverse();
  const m1 = doc.p1[idx] ?? 0;
  const trips = doc.trips[idx] ?? 0;
  const baseTrips = base ? (base.trips[Math.min(idx, base.trips.length - 1)] ?? 0) : null;

  return (
    <div className="space-y-4">
      <div className={cn("flex flex-wrap items-center justify-between gap-3 rounded-lg border px-4 py-3 text-[13px]",
        measured ? "border-emerald-500/40 bg-emerald-500/10" : "border-amber-500/50 bg-amber-500/10")}>
        <div>
          <span className="num font-medium tracking-wide">{doc.label}</span>
          <span className="ml-3 text-muted-foreground">
            {measured
              ? "300 W here stands for 300 kW on the pilot feeder. 1 bench second = 1 simulated minute."
              : "Rehearsal on an emulated device. Nothing on this page is measured."}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {!IS_DEMO && (
            <div className="flex overflow-hidden rounded-md border text-[12.5px]">
              {(["replay", "live"] as const).map((m) => (
                <button key={m} onClick={() => { setMode(m); setPlaying(false); }}
                  className={cn("px-3 py-1.5", mode === m ? "bg-primary text-primary-foreground" : "hover:bg-raised")}>
                  {m === "live" ? "Live" : "Replay"}</button>
              ))}
            </div>
          )}
          {mode === "replay" && REPLAYS.length > 1 && (
            <select value={key} onChange={(e) => { setKey(e.target.value); setPlaying(false); seek(0); }}
              className="h-8 rounded-md border bg-background px-2 text-[12.5px]" aria-label="Run">
              {REPLAYS.map((r) => <option key={r.key} value={r.key}>{name(r.doc)}</option>)}
            </select>
          )}
        </div>
      </div>

      <Card>
        <CardContent className="grid grid-cols-2 gap-x-6 gap-y-4 pt-5 md:grid-cols-4 xl:grid-cols-7">
          <Stat label="Simulated time" value={doc.sim[idx] ?? "-"} />
          <Stat label="Feeder (M1)" value={`${Math.round(m1)} W`} tone={m1 > doc.limit_w ? "bad" : undefined} />
          <Stat label="Critical circuit (M2)" value={`${Math.round(doc.p2[idx] ?? 0)} W`} />
          <Stat label="Battery (virtual)" value={`${Math.round(doc.soc[idx] ?? 0)} Wh`} />
          <Stat label="Breaker trips" value={`${trips}${baseTrips !== null ? ` (baseline ${baseTrips})` : ""}`}
            tone={trips > 0 ? "bad" : "ok"} />
          <Stat label="Rejected commands" value={`${doc.rej[idx] ?? 0}`} />
          <Stat label="Paused groups" value={doc.paused[idx] ? (doc.paused[idx] ?? "").replace(/\|/g, ", ") : "none"} />
        </CardContent>
      </Card>

      <div className="grid gap-4 @[62rem]:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-4">
          <Card>
            <CardHeader><div>
              <CardTitle>Feeder power, M1</CardTitle>
              <CardDescription>
                Transformer-side meter. {measured ? "Measured." : "Emulated."}
                {mode === "replay" && " Click the chart to jump."}
              </CardDescription>
            </div></CardHeader>
            <CardContent>
              <LineChart lines={lines} xMax={xMax} yMax={400} limit={doc.limit_w} cursor={at} events={doc.events}
                onSeek={mode === "replay" ? seek : undefined} clock={clock} label="Feeder power over the evening" />
              <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-[12.5px] text-muted-foreground">
                <span className="flex items-center gap-1.5"><i className="inline-block h-0.5 w-5" style={{ background: "var(--series-gridsetu)" }} />
                  {doc.mode === "gridsetu" ? "With GridSetu" : "No coordination"}</span>
                {base && <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={showBase} onChange={(e) => setShowBase(e.target.checked)} />
                  <i className="inline-block h-0.5 w-5" style={{ background: "var(--series-baseline)" }} />No coordination</label>}
                {pred && <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={showPred} onChange={(e) => setShowPred(e.target.checked)} />
                  <i className="inline-block h-0.5 w-5 border-t-2 border-dashed border-amber-500" />Emulated prediction</label>}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><div>
              <CardTitle>Critical circuit, M2</CardTitle>
              <CardDescription>The clinic load on the UPS island. It should stay flat through every event.</CardDescription>
            </div></CardHeader>
            <CardContent>
              <LineChart lines={[{ label: "Critical M2", x: doc.t, y: doc.p2, color: "#0ea5e9", width: 2 }]} xMax={xMax} yMax={100}
                cursor={at} clock={clock} height={150} onSeek={mode === "replay" ? seek : undefined}
                label="Critical circuit power" />
            </CardContent>
          </Card>
          {mode === "replay" && (
            <div className="flex items-center gap-3">
              <Button onClick={() => { if (!playing && cur.current >= end) seek(0); setPlaying(!playing); }} aria-label={playing ? "Pause" : "Play"}>
                <Icon name={playing ? "pause" : "play"} />{playing ? "Pause" : "Play"}
              </Button>
              <Button variant="outline" onClick={() => { setPlaying(false); seek(0); }} aria-label="Restart"><Icon name="skip-back" /></Button>
              <input type="range" min={0} max={end} step={1} value={Math.round(cursor)} className="flex-1"
                aria-label="Position in the run" onChange={(e) => { setPlaying(false); seek(Number(e.target.value)); }} />
              <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}
                className="h-8 rounded-md border bg-background px-2 text-[12.5px]" aria-label="Speed">
                {[1, 5, 10, 30].map((s) => <option key={s} value={s}>{s}×</option>)}
              </select>
            </div>
          )}
          {mode === "live" && (
            <p className="text-[12.5px] text-muted-foreground">
              {liveErr ?? (doc.live ? "Live: updating every second from the bench controller on this computer." : "This run has ended.")}
            </p>
          )}
        </div>

        <Card className="self-start">
          <CardHeader><div>
            <CardTitle>Events</CardTitle>
            <CardDescription>Calls, blocked attacks, relief, pauses, trips and overrides, newest first.</CardDescription>
          </div></CardHeader>
          <CardContent>
            <ul className="max-h-[560px] space-y-2 overflow-y-auto pr-1">
              {list.length === 0 && <li className="text-[13px] text-muted-foreground">Nothing yet.</li>}
              {list.map((e, i) => (
                <li key={`${e.t}-${i}`}>
                  <button disabled={mode !== "replay"} onClick={() => { setPlaying(false); seek(e.t); }}
                    className="grid w-full grid-cols-[10px_52px_1fr] items-baseline gap-2 text-left text-[13px] leading-snug">
                    <i className={cn("mt-1.5 h-2 w-2 rounded-full", TONE[e.tone])} />
                    <span className="num text-muted-foreground">{e.sim}</span>
                    <span>{e.text}</span>
                  </button>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
