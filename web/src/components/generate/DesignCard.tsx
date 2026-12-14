import { CircleCheck, CircleX } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { MAGNETIC_CHIP, bindingText, boostText, cardNumbers, designName, hasGoals, type BoostSpec, type Line } from "@/lib/study"
import { cn } from "@/lib/utils"

export const outlineUrl = (studyId: string, key: string) => `/api/studies/${studyId}/designs/${encodeURIComponent(key)}/outline.svg`

/** One design of the gallery. The title button's hit area covers the card; the Compare box sits above it. */
export function DesignCard({ studyId, line, boost, selected, onSelect, onOpen }: {
  studyId: string; line: Line; boost?: BoostSpec; selected: boolean; onSelect: (on: boolean) => void; onOpen: () => void
}) {
  const n = cardNumbers(line)
  const name = designName(line)
  // a line with the stage-2 goals shows them on coupled strokes; a magnetic-only line has no rated value
  const rated: [string, string][] = line.magnetic_only ? [] : [["Rated kW/kg", n.rated]]
  const rows: [string, string][] = hasGoals(line)
    ? [
        ["OD×stack", `${n.od_mm}×${n.stack_mm} mm`], ["Mass", `${n.mass_kg} kg`], ["Torque at base", `${n.torque_base_nm} N·m`],
        ["Power at top", `${n.power_top_kw} kW`], ["Ripple", n.ripple], ["Coupling change", n.coupling], ...rated,
      ]
    : [
        ["OD×stack", `${n.od_mm}×${n.stack_mm} mm`], ["Mass", `${n.mass_kg} kg`], ["Torque", `${n.torque_nm} N·m`],
        ["Power", `${n.power_kw} kW`], ["Ripple", n.ripple], ...rated,
      ]
  return (
    <li className="@container [contain-intrinsic-size:auto_360px] [content-visibility:auto] motion-safe:animate-in motion-safe:fade-in motion-safe:duration-150">
      <Card className={cn("relative h-full border @[20rem]:grid @[20rem]:grid-cols-[auto_1fr] @[20rem]:gap-x-4", selected ? "border-primary" : "border-border")}>
        <CardHeader>
          <img loading="lazy" decoding="async" width={96} height={96} src={outlineUrl(studyId, line.key)} alt={`${line.pole_set ?? "unknown"} lamination`} className="size-24 object-contain" />
          <h3 className="num text-sm font-medium">
            <button type="button" onClick={onOpen} className="text-left outline-none after:absolute after:inset-0 focus-visible:after:rounded-[10px] focus-visible:after:ring-2 focus-visible:after:ring-ring">
              {name}
            </button>
          </h3>
        </CardHeader>
        <CardContent className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={line.feasible ? "ok" : "outline"}>
              {line.feasible ? <CircleCheck data-icon="inline-start" /> : <CircleX data-icon="inline-start" />}
              {line.feasible ? "Feasible" : "Infeasible"}
            </Badge>
            {line.magnetic_only && <Badge variant="outline">{MAGNETIC_CHIP}</Badge>}
            <span className="text-xs text-muted-foreground">{bindingText(line)}</span>
          </div>
          <dl className="num grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-sm">
            {rows.map(([k, v]) => (
              <div key={k} className="contents"><dt className="text-muted-foreground">{k}</dt><dd>{v}</dd></div>
            ))}
          </dl>
          {boostText(line, boost) !== "–" && <p className="num text-xs">{boostText(line, boost)}</p>}
          {line.cooling_note ? <p className="text-xs text-muted-foreground">{line.cooling_note}</p> : null}
        </CardContent>
        <CardFooter className="relative z-10 @[20rem]:col-span-2">
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <Checkbox checked={selected} onCheckedChange={(v) => onSelect(v === true)} aria-label={`Compare ${name}`} />
            Compare
          </label>
        </CardFooter>
      </Card>
    </li>
  )
}
