import { useState } from "react"
import type { components } from "@/api/schema"
import { TorqueChart } from "./ShapeDrives"

type Gate = components["schemas"]["ShapeReport"]["bike_gate"]
type Point = components["schemas"]["BikeGatePoint"]
const kw = (watts: number) => (watts / 1000).toFixed(3)

const metrics: [string, (p: Point) => string][] = [
  ["Shaft estimate · kW", p => kw(p.shaft_w)],
  ["Power spread · W", p => p.spread_w.toFixed(1)],
  ["Mean error · N·m", p => p.mean_error_nm.toFixed(3)],
  ["RMS variation · N·m", p => p.rms_ac_nm.toFixed(3)],
  ["Peak-to-peak ripple", p => (100 * p.ripple).toFixed(1) + "%"],
  ["Device peak · A", p => p.peak_a.toFixed(2)],
  ["Phase RMS · A/mm²", p => p.j_rms.toFixed(2)],
]
const losses: typeof metrics = [
  ["DC winding loss · W", p => p.dc_w.toFixed(1)],
  ["Iron loss · W", p => p.iron_w.toFixed(1)],
  ["Drag · W", p => p.mechanical_w.toFixed(1)],
  ["Modeled loss · W", p => (p.dc_w + p.iron_w + p.mechanical_w).toFixed(1)],
]

export function BikeGate({pairs}: {pairs: Gate}) {
  const [selection, select] = useState("")
  if (!pairs?.length) return null
  const id = (p: typeof pairs[number]) => [p.bus_v, p.target_w, p.matched].join("/")
  const pair = pairs.find(p => id(p) === selection) ?? pairs[0]
  const rows = [
    {section:{key:"open",name:"Open slot"}, point:pair.open_slot, color:"#e8b04a"},
    {section:{key:"cut",name:"Field cut"}, point:pair.field_cut, color:"#9bd88a"},
  ]
  const misses = rows.filter(r => r.point.shaft_w < pair.target_w)
  const gap = Math.abs(pair.open_slot.shaft_w - pair.field_cut.shaft_w)
  const matched = pair.matched && gap <= 50 && rows.every(({point}) =>
    point.shaft_w >= pair.target_w && point.shaft_w <= pair.target_w + 50)
  const shown = matched ? [...metrics, ...losses] : metrics
  const omega = 5304 * Math.PI / 30
  const targets = rows.map(({point:p}) => (pair.target_w + p.iron_w + p.mechanical_w) / omega)
  // Share a guide only when both independently calculated targets agree at display precision.
  const guide = targets[0].toFixed(1) === targets[1].toFixed(1) ? targets[0] : undefined
  return <section aria-label="Bike base speed" className="rounded-xl border bg-card p-4">
    <h2 className="text-sm font-semibold">Bike base speed · 5,304 r/min
      <span className="ml-2 text-xs font-normal text-muted-foreground">85.22 mm stack · 12:1 gearing</span>
    </h2>
    <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Loaded bus and shaft target">
      {pairs.map(p => <button type="button" key={id(p)} aria-pressed={p === pair} onClick={() => select(id(p))}
        className="rounded-md border px-3 py-2 font-mono text-xs hover:bg-accent aria-pressed:border-[#e8b04a] aria-pressed:bg-accent">
        {p.bus_v} V · {p.matched ? (p.target_w/1000).toFixed(2)+" kW loss match" : "30 kW full current"}
      </button>)}
    </div>
    <div className="mt-4 grid items-start gap-6 lg:grid-cols-2">
      <div className="space-y-3">
        <p className="text-sm" aria-live="polite">
          {pair.matched ? "Matched output" : pair.bus_v === 300 ? "Bike gate" : "Voltage reference"} · {misses.length
            ? misses.map(r => r.section.name+" short by "+kw(pair.target_w-r.point.shaft_w)+" kW").join(" · ")
            : "Both designs meet the target."}
          <span className="block text-xs text-muted-foreground">
            Outputs are {gap.toLocaleString("en-US", {maximumFractionDigits:2})} W apart.
            {matched ? " Matched for loss comparison." : " Loss comparison withheld."}
          </span>
        </p>
        <TorqueChart rows={rows} target={guide}/>
        <p className="text-xs text-muted-foreground">Solid gold shows Open slot. Dashed green shows Field cut.
          Mean error measures the gap to required torque. RMS variation measures how uneven the torque is over 52 angles.</p>
      </div>
      <table className="w-full text-right text-xs">
        <thead><tr><th className="pb-2 text-left">Four-phase drive</th>
          {rows.map(r => <th key={r.section.key} style={{color:r.color}}>{r.section.name}</th>)}
        </tr></thead>
        <tbody>{shown.map(([name, format]) => <tr key={name} className="border-t">
          <th scope="row" className="py-1 text-left font-normal">{name}</th>
          {rows.map(r => <td className="font-mono" key={r.section.key}>{format(r.point)}</td>)}
        </tr>)}</tbody>
      </table>
    </div>
    <p className="mt-3 text-xs text-muted-foreground">Power spread compares field torque with two flux-loop estimates.
      Loss comparisons require both designs’ estimates to fall from the target to 50 W above it.
      Iron loss is extrapolated. AC winding and inverter losses are excluded. No thermal rating.</p>
  </section>
}
