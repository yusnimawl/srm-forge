import { TriangleAlert } from "lucide-react"
import { useId } from "react"
import { Button } from "@/components/ui/button"
import { FieldDescription } from "@/components/ui/field"
import { Slider } from "@/components/ui/slider"
import { MARGIN_MAX } from "@/lib/studyForm"
import { marginWarning } from "@/lib/study"

/** The torque margin each stack is sized for. `min` is the lowest margin the preset allows (its feasibility margin);
 *  a tick marks `stackTarget`. */
export function MarginSlider({ value, onChange, stackTarget, min, errorId }: {
  value: number; onChange: (v: number) => void; stackTarget: number; min: number; errorId?: string
}) {
  const label = useId()
  const target = stackTarget.toFixed(3)
  const shown = value.toFixed(3)
  const warning = marginWarning(value, stackTarget)
  const tick = ((stackTarget - min) / (MARGIN_MAX - min)) * 100
  return (
    <div className="flex flex-col gap-2">
      <div className="flex min-h-11 items-center justify-between gap-3">
        <span id={label} className="text-sm font-medium">Margin</span>
        <span className="flex items-center gap-3">
          <span id="margin-value" className="num text-sm">{shown}</span>
          {shown !== target && (
            <Button type="button" variant="outline" size="sm" onClick={() => onChange(stackTarget)}>
              Reset margin to {target}
            </Button>
          )}
        </span>
      </div>
      <Slider
        value={[value]} min={min} max={MARGIN_MAX} step={0.01} largeStep={0.05}
        format={{ minimumFractionDigits: 3, maximumFractionDigits: 3 }} aria-labelledby={label}
        thumbProps={{ "aria-describedby": errorId }}
        onValueChange={(v) => onChange(Array.isArray(v) ? v[0] : v)}
      />
      <div aria-hidden className="relative h-5 text-xs text-muted-foreground">
        <span className="absolute top-0 flex -translate-x-1/2 flex-col items-center" style={{ left: `${tick}%` }}>
          <span className="h-1.5 w-px bg-muted-foreground" />
          <span className="num">{target}</span>
        </span>
      </div>
      <FieldDescription>Sets the torque each stack is sized for. Feasibility does not change.</FieldDescription>
      <p role="status" className="flex min-h-5 items-start gap-1.5 text-sm text-warn">
        {warning && <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />}
        {warning}
      </p>
    </div>
  )
}
