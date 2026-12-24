import { useState } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/segmented";
import { AnimatedNumber } from "@/components/kpi";
import { f0, f1 } from "@/lib/format";
import { cn } from "@/lib/utils";
// Every setting is a finished run of the simulator (python -m gridsetu whatif); nothing is interpolated here.
import data from "../../../outputs/whatif/whatif.json";

type Knob = "battery_kwh" | "transformer_kw" | "community_solar_kwp" | "breakdown" | "message_loss_pct";
type Setting = Record<Knob, number | boolean>;
type Metrics = Record<"saidi_h" | "critical_outage_hours" | "overload_trips" | "evening_window_unserved_kwh"
  | "total_unserved_kwh" | "lifeline_home_hours" | "feeder_peak_import_kw", number>;
const W = data as unknown as {
  options: Record<Knob, (number | boolean)[]>; default: Setting; order: Knob[];
  cases: Record<string, { baseline: Metrics; gridsetu: Metrics }>;
};
const keyOf = (s: Setting) => W.order.map((k) => String(Number(s[k]))).join("|");

const KNOBS: { key: Knob; label: string; help: string; fmt: (v: number | boolean) => string }[] = [
  { key: "battery_kwh", label: "Shared battery", help: "Two-hour battery: 200 kWh gives 100 kW", fmt: (v) => `${v} kWh` },
  { key: "transformer_kw", label: "Transformer", help: "Above this load the fuse can blow", fmt: (v) => `${v} kW` },
  { key: "community_solar_kwp", label: "Shared solar", help: "With our 200 kWh battery, 110 kWp makes it carbon-neutral", fmt: (v) => `${v} kWp` },
  { key: "breakdown", label: "Coal plant breaks down", help: "One 125 MW unit fails in the stress week", fmt: (v) => (v ? "Yes" : "No") },
  { key: "message_loss_pct", label: "Control messages lost", help: "At 60% there are no retries either", fmt: (v) => `${v}%` },
];
const RESULTS: { key: keyof Metrics; label: string; unit: string; fmt: (v: number) => string }[] = [
  { key: "saidi_h", label: "Hours without power, per home", unit: "h a month", fmt: f1 },
  { key: "critical_outage_hours", label: "Clinic, school and pump dark", unit: "h a month", fmt: f1 },
  { key: "overload_trips", label: "Transformer trips", unit: "a month", fmt: f1 },
  { key: "evening_window_unserved_kwh", label: "Energy missing, 17:30 to 19:30", unit: "kWh a month", fmt: f0 },
];

export function WhatIfCard() {
  const [s, setS] = useState<Setting>(W.default);
  const c = W.cases[keyOf(s)];
  if (!c) return null;
  const changed = keyOf(s) !== keyOf(W.default);
  return (
    <Card>
      <CardHeader className="flex-wrap">
        <div>
          <CardTitle>Try it: change the feeder</CardTitle>
          <CardDescription>
            Pick a setting and compare the same month with and without GridSetu. All {Object.keys(W.cases).length} settings
            were run in the simulator beforehand, three runs each.
          </CardDescription>
        </div>
        <Badge tone="neutral">Simulation · outputs/whatif/whatif.json</Badge>
      </CardHeader>
      <CardContent className="grid gap-6 @[58rem]:grid-cols-[minmax(0,400px)_minmax(0,1fr)]">
        <div className="space-y-4">
          {KNOBS.map((k) => (
            <div key={k.key}>
              <div className="mb-1.5 text-[13px] font-medium">{k.label}</div>
              <Segmented label={k.label} value={String(Number(s[k.key]))} className="max-w-full"
                options={W.options[k.key].map((v) => ({ value: String(Number(v)), label: k.fmt(v) }))}
                onChange={(v) => setS({ ...s, [k.key]: W.options[k.key].find((o) => String(Number(o)) === v)! })} />
              <p className="mt-1 text-[12px] text-faint">{k.help}</p>
            </div>
          ))}
          <Button variant="ghost" size="sm" disabled={!changed} onClick={() => setS(W.default)}>Back to our design</Button>
        </div>
        <div className="min-w-0 space-y-3" aria-live="polite">
          {RESULTS.map((r) => {
            const b = c.baseline[r.key], g = c.gridsetu[r.key], max = Math.max(b, g, 1e-9);
            return (
              <div key={r.key} className="rounded-lg border bg-background/40 p-3">
                <div className="flex items-baseline justify-between gap-3 text-[13px]">
                  <span className="font-medium">{r.label}</span>
                  <span className="shrink-0 text-[12px] text-muted-foreground">{r.unit}</span>
                </div>
                {([["Today", b, false], ["GridSetu", g, true]] as const).map(([name, v, gs]) => (
                  <div key={name} className="mt-2 grid grid-cols-[64px_minmax(0,1fr)_64px] items-center gap-2 text-[12.5px]">
                    <span className="text-muted-foreground">{name}</span>
                    <div className="h-2 overflow-hidden rounded-full bg-raised">
                      <div className={cn("h-full rounded-full transition-[width] duration-300", gs ? "bg-primary" : "bg-muted-foreground/60")}
                        style={{ width: `${(100 * v) / max}%` }} />
                    </div>
                    <AnimatedNumber value={v} format={r.fmt} className={cn("text-right text-[15px] font-medium", gs && "text-primary")} />
                  </div>
                ))}
              </div>
            );
          })}
          <p className="text-[13px] text-muted-foreground">{verdict(c)}</p>
        </div>
      </CardContent>
    </Card>
  );
}

/** One plain sentence on what this setting shows, from the same numbers. */
function verdict({ baseline: b, gridsetu: g }: { baseline: Metrics; gridsetu: Metrics }): string {
  const cut = b.saidi_h > 0 ? Math.round(100 * (1 - g.saidi_h / b.saidi_h)) : 0;
  const homes = b.saidi_h < 0.05 ? "Homes barely lose power here even without GridSetu"
    : cut >= 0 ? `Homes lose ${cut}% fewer hours of power with GridSetu` : `Homes lose ${-cut}% more hours of power with GridSetu`;
  const crit = g.critical_outage_hours < 0.05 ? "the clinic, school and pump stay on all month"
    : `the clinic, school and pump still go dark for ${f1(g.critical_outage_hours)} h`;
  return `${homes}, and ${crit}.`;
}
