import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
// The numbers registry: every figure the README and docs quote, with its source. Bundled at build
// time, so the card shows exactly the registered value (no figure is computed or typed here).
import registry from "../../../outputs/numbers.json";

type Figure = { value: number | string; unit: string; display: string; source: string };
const FIG = (registry as unknown as { figures: Record<string, Figure> }).figures;

function fig(key: string): Figure | undefined {
  return FIG[key];
}

/** One stress indicator: baseline against GridSetu, each shown as registered, source on hover. */
function Row({ label, hint, base, gs, limit }: {
  label: string; hint: string; base?: Figure; gs?: Figure; limit?: { value: number; text: string };
}) {
  if (!base || !gs) return null;
  const over = (f: Figure) => limit !== undefined && typeof f.value === "number" && f.value > limit.value;
  return (
    <div className="min-w-0 rounded-lg border bg-background/40 p-3">
      <div className="text-[12.5px] text-muted-foreground" title={hint}>{label}</div>
      <div className="mt-2 grid grid-cols-2 gap-3">
        {([["Baseline", base], ["GridSetu", gs]] as const).map(([name, f]) => (
          <div key={name} title={`${f.source} (${f.unit})`}>
            <div className="text-[11.5px] text-muted-foreground">{name}</div>
            <div className={cn("num mt-0.5 whitespace-nowrap text-[20px] font-medium leading-none tracking-tight",
              name === "GridSetu" && "text-primary", over(f) && "text-amber")}>{f.display}</div>
          </div>
        ))}
      </div>
      {limit && <div className="mt-2 text-[11.5px] text-muted-foreground">{limit.text}</div>}
    </div>
  );
}

export function FeederStressCard({ week }: { week: "stress" | "representative" }) {
  const lv = (v: string, k: string) => fig(`lv.${week}.${v}.${k}`);
  return (
    <Card>
      <CardHeader className="flex-wrap">
        <div>
          <CardTitle>Feeder stress</CardTitle>
          <CardDescription>
            The distribution transformer, the street voltage and the hours homes spend without supply. LV figures are for
            the selected week; SAIDI is per home per month (3 normal weeks and 1 stress week).
          </CardDescription>
        </div>
        <Badge tone="neutral">Simulation · outputs/numbers.json</Badge>
      </CardHeader>
      <CardContent className="grid gap-3 @[46rem]:grid-cols-3">
        <Row label="Peak transformer loading" hint="Highest loading of the 315 kVA transformer in the week (MATLAB LV model)"
          base={lv("baseline", "peak_transformer_loading_pu")} gs={lv("gridsetu", "peak_transformer_loading_pu")}
          limit={{ value: 1, text: "Above 1.0 pu the transformer runs over its rating" }} />
        <Row label="Worst bus voltage" hint="Lowest voltage at any LV bus in the week (MATLAB LV model)"
          base={lv("baseline", "min_voltage_pu")} gs={lv("gridsetu", "min_voltage_pu")} />
        <Row label="SAIDI: hours without supply per home" hint="System Average Interruption Duration Index, per household per month"
          base={fig("reliability.baseline.saidi_h")} gs={fig("reliability.gridsetu.saidi_h")} />
        <Row label="Bus-hours outside ±6%" hint="LV buses times hours outside 0.94 to 1.06 pu in the week; the TNERC limit may be +6% / −10%, under which there are none (docs/TOPOLOGY.md)"
          base={lv("baseline", "voltage_violation_bus_hours")} gs={lv("gridsetu", "voltage_violation_bus_hours")} />
        <Row label="Transformer hot-spot, peak" hint="Highest hot-spot temperature in the week (IEC 60076-7 thermal model)"
          base={lv("baseline", "max_hotspot_c")} gs={lv("gridsetu", "max_hotspot_c")} />
        <Row label="Critical-load outage" hint="Clinic, school and pump, hours dark per month"
          base={fig("pilot.baseline.critical_outage_h")} gs={fig("pilot.gridsetu.critical_outage_h")} />
      </CardContent>
    </Card>
  );
}
