import { useState } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import { f0, f0Even, f1 } from "@/lib/format";
import { cn } from "@/lib/utils";
// Finished studies: python -m gridsetu full-year, python -m gridsetu battery-size
import yearData from "../../../outputs/full_year/full_year.json";
import sizeData from "../../../outputs/battery_size/battery_size.json";

type Stat = { mean: number; min: number; max: number };
type Case = "main" | "low" | "none";
type Variant = "baseline" | "battery_only" | "gridsetu";
type YearKey = "saidi_h" | "critical_outage_hours";
const Y = (yearData as unknown as { cases: Record<Case, { seeds: number; year: Record<Variant, Record<YearKey, Stat>> }> }).cases;
type SizeRow = Record<"saidi_h" | "critical_outage_hours" | "paused_home_hours", Stat> & { cost: { per_home_month: number } };
const S = (sizeData as unknown as { cases: { main: Record<string, SizeRow> } }).cases.main;

const hours = (v: number) => (v < 10 ? f1(v) : f0(v));
const NOTE: Record<Case, string> = {
  main: "Coal units break down as often as CEA recorded in 2010-11. The critical sites lose power mostly in one run of five, when both coal units are out together.",
  low: "Coal units break down as often as well-run plants do.",
  none: "The overloaded transformer is the only problem, and GridSetu nearly removes it.",
};

function Bars({ title, unit, rows }: { title: string; unit: string; rows: { label: string; v: number; text: string; on?: boolean }[] }) {
  const max = Math.max(...rows.map((r) => r.v), 1e-9);
  return (
    <div className="min-w-0">
      <div className="mb-2 flex items-baseline justify-between gap-3 text-[13px]">
        <span className="font-medium">{title}</span>
        <span className="shrink-0 text-[12px] text-muted-foreground">{unit}</span>
      </div>
      <div className="space-y-2">
        {rows.map((r) => (
          <div key={r.label} className="grid grid-cols-[84px_minmax(0,1fr)_56px] items-center gap-2 text-[12.5px]">
            <span className={r.on ? "font-medium" : "text-muted-foreground"}>{r.label}</span>
            <div className="h-2 overflow-hidden rounded-full bg-raised">
              <div className={cn("h-full rounded-full transition-[width] duration-300", r.on ? "bg-primary" : "bg-muted-foreground/60")}
                style={{ width: `${(100 * r.v) / max}%` }} />
            </div>
            <span className={cn("num text-right text-[14px]", r.on && "font-medium text-primary")}>{r.text}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function FullYearCard() {
  const [c, setC] = useState<Case>("main");
  const y = Y[c].year;
  const rows = (k: YearKey) => ([["baseline", "Today"], ["battery_only", "Battery only"], ["gridsetu", "GridSetu"]] as const)
    .map(([v, label]) => ({ label, v: y[v][k].mean, text: hours(y[v][k].mean), on: v === "gridsetu" }));
  const cut = Math.round(100 * (1 - y.gridsetu.saidi_h.mean / y.baseline.saidi_h.mean));
  return (
    <Card>
      <CardHeader className="flex-wrap">
        <div className="min-w-0 max-w-[70ch]">
          <CardTitle>A whole year on real weather</CardTitle>
          <CardDescription>
            52 weeks of 2025 weather, average of {Y[c].seeds} runs. Homes lose {cut >= 99.5 ? "almost no power" : `${cut}% fewer hours of power`} with GridSetu.
          </CardDescription>
        </div>
        <Segmented<Case> label="Power plant breakdowns" size="sm" value={c} onChange={setC} options={[
          { value: "main", label: "Frequent breakdowns", title: "8.72% of the year per coal unit" },
          { value: "low", label: "Fewer", title: "4% of the year per coal unit" },
          { value: "none", label: "None" },
        ]} />
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-6 @[47rem]:grid-cols-2">
          <Bars title="Without power, per home" unit="hours a year" rows={rows("saidi_h")} />
          <Bars title="Clinic, school and pump dark" unit="hours a year" rows={rows("critical_outage_hours")} />
        </div>
        <p className="text-[12.5px] leading-relaxed text-muted-foreground">
          {NOTE[c]} Simulated stress case: the transformer stays overloaded all year, so today's hours are above those measured in Tamil Nadu. Read the change, not the hours.
        </p>
      </CardContent>
    </Card>
  );
}

const SIZES = ["100", "150", "200", "300"];
export function BatterySizeCard() {
  const row = (get: (r: SizeRow) => number, fmt: (v: number) => string) =>
    SIZES.map((n) => ({ label: `${n} kWh`, v: get(S[n]), text: fmt(get(S[n])), on: n === "200" }));
  return (
    <Card>
      <CardHeader>
        <div className="min-w-0 max-w-[70ch]">
          <CardTitle>Why a 200 kWh battery?</CardTitle>
          <CardDescription>The same year with four battery sizes. Ours is highlighted.</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-6 @[38rem]:grid-cols-2 @[70rem]:grid-cols-4">
          <Bars title="Without power, per home" unit="hours a year" rows={row((r) => r.saidi_h.mean, f0)} />
          <Bars title="Critical sites dark" unit="hours a year" rows={row((r) => r.critical_outage_hours.mean, f0)} />
          <Bars title="Appliances paused" unit="1,000 home-hours" rows={row((r) => r.paused_home_hours.mean / 1000, f0)} />
          <Bars title="Cost per home" unit="₹ a month" rows={row((r) => r.cost.per_home_month, (v) => `₹${f0Even(v)}`)} />
        </div>
        <p className="text-[12.5px] leading-relaxed text-muted-foreground">
          100 kWh saves money by pausing appliances almost twice as long. 150 kWh is a sound lower-cost option, 20% cheaper for 30%
          more pauses, and it still holds up after ten years of ageing. Simulated, with frequent plant breakdowns.
        </p>
      </CardContent>
    </Card>
  );
}
