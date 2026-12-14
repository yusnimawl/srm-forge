import { useId } from "react"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { GOAL_ROWS, bindingText, cardNumbers, designName, goalNotes, hasGoals, type Line } from "@/lib/study"
import { NOTE } from "./GalleryPlots"

export const COMPARE_MAX = 6

/** Up to 6 designs side by side: one column each, one row per card number. A goal row shows only when one of the
 *  designs has its value. */
export function CompareTable({ lines }: { lines: Line[] }) {
  const cap = useId()
  const nums = lines.map(cardNumbers)
  const goals = lines.some(hasGoals)
  const rows: [string, (i: number) => string][] = [
    ["OD×stack", (i) => `${nums[i].od_mm}×${nums[i].stack_mm} mm`], ["Mass", (i) => `${nums[i].mass_kg} kg`],
    [goals ? "Torque, uncoupled" : "Torque", (i) => `${nums[i].torque_nm} N·m`], [goals ? "Power, uncoupled" : "Power", (i) => `${nums[i].power_kw} kW`],
    ["Ripple", (i) => nums[i].ripple],
    ["Rated kW/kg", (i) => nums[i].rated], ["Binding", (i) => bindingText(lines[i])],
  ]
  for (const r of GOAL_ROWS) if (lines.some((l) => r.value(l) != null)) rows.push([r.label, (i) => r.value(lines[i]) ?? "–"])
  const notes = lines.map(goalNotes)
  if (notes.some((t) => t.length > 0)) rows.push(["Notes", (i) => (notes[i].length ? notes[i].join(" ") : "–")])
  return (
    <div className="flex flex-col gap-3">
      <div role="region" tabIndex={0} aria-labelledby={cap} className="overflow-x-auto rounded-[10px] border border-border outline-none focus-visible:ring-2 focus-visible:ring-ring">
        <Table>
          <TableCaption id={cap} className="sr-only">Compared designs</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col" className="sticky left-0 bg-card"><span className="sr-only">Number</span></TableHead>
              {lines.map((l) => <TableHead key={l.key} scope="col" className="num min-w-36 whitespace-normal">{designName(l)}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map(([label, value]) => (
              <TableRow key={label}>
                <TableHead scope="row" className="sticky left-0 bg-card font-medium">{label}</TableHead>
                {lines.map((l, i) => <TableCell key={l.key} className="num">{value(i)}</TableCell>)}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <p className="text-sm text-muted-foreground">{NOTE}</p>
    </div>
  )
}
