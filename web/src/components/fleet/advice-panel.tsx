import { useMemo, useState } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Segmented } from "@/components/ui/segmented";
import { useStepInt, useUI } from "@/lib/store";
import { stepDate } from "@/lib/format";
import type { AdviceRow, FleetPayload } from "@/lib/types";
import { cn } from "@/lib/utils";

const LEVEL = {
  act: { tone: "danger", label: "Act" },
  watch: { tone: "amber", label: "Watch" },
  ok: { tone: "neutral", label: "OK" },
} as const;
const TAG: Record<string, string> = { overload: "overload", shortage: "supply shortage", voltage: "low voltage" };
const DAY = new Intl.DateTimeFormat("en-IN", { weekday: "long", timeZone: "UTC" });
const SHOWN = 6;

/** Day-ahead advice for the control room: which feeders to act on, why, and what to do.
 *  The day follows the playhead; picking a day moves the playhead to 18:00 that evening. */
export function AdvicePanel({ fleet, adopted, selected, onSelect }: {
  fleet: FleetPayload; adopted: Set<number>; selected: number | null; onSelect: (g: number) => void;
}) {
  const step = useStepInt();
  const [all, setAll] = useState(false);
  const perDay = Math.round(1440 / fleet.dt_min);
  const days = fleet.advice!.days;
  const d = Math.min(days.length - 1, Math.floor(step / perDay));
  const day = days[d];
  const dayName = (i: number) => DAY.format(stepDate(fleet.t0, fleet.dt_min, i * perDay));
  const count = useMemo(() => ({
    act: day.feeders.filter((f) => f.level === "act").length,
    watch: day.feeders.filter((f) => f.level === "watch").length,
  }), [day]);
  const rows = all ? day.feeders : day.feeders.slice(0, SHOWN);
  const row = day.feeders.find((f) => f.group === selected) ?? day.feeders[0];
  const has = adopted.has(row.group);

  return (
    <Card>
      <CardHeader className="flex-wrap">
        <div className="min-w-0 max-w-[70ch]">
          <CardTitle>Day-ahead advice for the control room</CardTitle>
          <CardDescription>
            Written from the forecast and the day-ahead market only, before the day starts.
            {" "}{count.act} feeders need action and {count.watch} need watching on {dayName(d)}.
          </CardDescription>
        </div>
        <Segmented label="Day" size="sm" value={String(d)} onChange={(v) => useUI.getState().seek(Number(v) * perDay + Math.round(perDay * 0.75))}
          options={days.map((_, i) => ({ value: String(i), label: dayName(i).slice(0, 3) }))} />
      </CardHeader>
      <CardContent className="grid gap-5 @[47rem]:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        <div className="min-w-0">
          <ul className="divide-y divide-border/60 border-y">
            {rows.map((f) => (
              <li key={f.group}>
                <button type="button" onClick={() => onSelect(f.group)} aria-pressed={f.group === row.group}
                  className={cn("flex w-full items-center gap-3 px-2 py-2 text-left text-[13px] transition-colors duration-100 hover:bg-raised/60",
                    f.group === row.group && "bg-raised")}>
                  <span className="num w-9 font-medium">{f.id}</span>
                  <span className="w-14"><Badge tone={LEVEL[f.level].tone}>{LEVEL[f.level].label}</Badge></span>
                  <span className="min-w-0 flex-1 truncate text-muted-foreground">
                    {f.tags.length ? f.tags.map((t) => TAG[t] ?? t).join(", ") : "no stress expected"}
                  </span>
                  <span className="num whitespace-nowrap" title="Chance of a transformer trip that day without GridSetu">{f.trip_risk_pct}%</span>
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-2 flex items-center justify-between gap-3 text-[12px] text-muted-foreground">
            <button type="button" onClick={() => setAll(!all)} className="font-medium text-foreground underline-offset-2 hover:underline">
              {all ? "Show fewer" : `Show all ${day.feeders.length}`}
            </button>
            <span>% = chance of a transformer trip without GridSetu</span>
          </div>
        </div>
        <Detail row={row} has={has} />
        <p className="text-[12.5px] leading-relaxed text-muted-foreground @[47rem]:col-span-2">
          {day.shortage_happened && !day.market_short && (
            <span className="text-amber">A power plant broke down later on {dayName(d)}, which no day-ahead plan can see. The reserve GridSetu holds is there for this. </span>
          )}
          {day.shortage_happened && day.market_short && <>The shortage warned about for {dayName(d)} did happen. </>}
          Simulated. Voltage is checked for the pilot F07 only, the one feeder with a street-level network model.
        </p>
      </CardContent>
    </Card>
  );
}

function Detail({ row, has }: { row: AdviceRow; has: boolean }) {
  const quiet = row.level === "ok";
  return (
    <div className="min-w-0 space-y-3 text-[13px] leading-relaxed" aria-live="polite">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[15px] font-medium">{row.id}</span>
        <Badge tone={LEVEL[row.level].tone}>{LEVEL[row.level].label}</Badge>
        <span className="text-muted-foreground">up to {row.loading_pct}% of the transformer's rating</span>
      </div>
      {quiet ? <p className="text-muted-foreground">Nothing to do. The chance of a transformer trip is {row.trip_risk_pct}%.</p> : (<>
        <Lines title="Why" items={row.why} />
        <div className="grid gap-3 @[62rem]:grid-cols-2">
          <Lines title="Without GridSetu" items={row.without} active={!has} />
          <Lines title="With GridSetu" items={row.with} active={has} teal />
        </div>
      </>)}
      <p className="border-t pt-2 text-[12.5px] text-muted-foreground">
        Transformer trips in the simulation that day: {row.happened.baseline} without GridSetu, {row.happened.gridsetu} with it.
      </p>
    </div>
  );
}

function Lines({ title, items, active = false, teal = false }: { title: string; items: string[]; active?: boolean; teal?: boolean }) {
  return (
    <div className={cn("rounded-md", title !== "Why" && "border px-3 py-2.5", active && "bg-raised/50", active && teal && "border-primary/50")}>
      <div className={cn("mb-1 text-[12.5px] font-medium", teal ? "text-primary" : "text-foreground")}>{title}</div>
      <ul className="space-y-1.5 text-muted-foreground">
        {items.map((x) => <li key={x}>{x}</li>)}
      </ul>
    </div>
  );
}
