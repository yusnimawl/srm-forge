import { Meter } from "@base-ui/react/meter"
import type { Level } from "@/lib/monitor"
import { cn } from "@/lib/utils"

const FILL: Record<Level, string> = { ok: "bg-primary", warn: "bg-warn", critical: "bg-destructive" }

/** A value against a scale with limit ticks. The track is faint, so the scale ends and the value are text. */
export function LimitMeter({ label, value, max, ticks, level, valueText }: {
  label: string
  value: number
  max: number
  ticks: { at: number; label: string }[]
  level: Level
  valueText: string
}) {
  return (
    <Meter.Root value={Math.min(value, max)} min={0} max={max} getAriaValueText={() => valueText} className="flex flex-col gap-1.5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <Meter.Label className="text-[13px] text-muted-foreground">{label}</Meter.Label>
        <span className="num text-sm">{valueText}</span>
      </div>
      <Meter.Track className="relative h-1.5 w-full rounded-full bg-border-strong">
        <Meter.Indicator className={cn("h-full rounded-full motion-safe:transition-[width] motion-safe:duration-500", FILL[level])} />
        {ticks.map((t) => (
          <span
            key={t.label}
            aria-hidden="true"
            data-tick={t.label}
            className="absolute -top-1 h-3.5 w-0.5 -translate-x-1/2 bg-foreground"
            style={{ left: `${Math.min(100, (100 * t.at) / max)}%` }}
          />
        ))}
      </Meter.Track>
      {ticks.length > 0 && (
        <div className="num flex flex-wrap gap-x-3 text-xs text-muted-foreground">
          {ticks.map((t) => <span key={t.label}>{t.label}</span>)}
        </div>
      )}
    </Meter.Root>
  )
}
