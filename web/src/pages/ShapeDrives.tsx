import { useState } from "react"
import type { components } from "@/api/schema"

type Section = Pick<components["schemas"]["ShapeSection"], "key" | "name" | "drive">
type Drive = components["schemas"]["ShapeDrivePoint"]
type Row = { section: Pick<Section, 'key' | 'name'>, point: Pick<Drive, 'torque_nm'>, color: string }

const colors = ["#e8b04a", "#9bd88a", "#eb917a", "#d5c3a1"]
const speed = (rpm: number) => rpm.toLocaleString("en-US", {maximumFractionDigits: 1})

export function TorqueChart({rows, target}: {rows: Row[], target?: number}) {
  const values = rows.flatMap(r => r.point.torque_nm)
  if (!values.length) return null
  if (target !== undefined) values.push(target)
  const bottom = Math.min(0, Math.floor(Math.min(...values) / 5) * 5)
  const top = Math.max(5, Math.ceil(Math.max(...values) / 5) * 5)
  const y = (v: number) => 150 - 132 * (v - bottom) / (top - bottom)
  const ticks = [bottom, (bottom + top)/2, top]
  return <figure className="min-w-0">
    <figcaption className="flex flex-wrap justify-between gap-1 text-xs text-muted-foreground">
      Electromagnetic torque · N·m
      {target !== undefined && <span className="text-foreground">Target ≈ {target.toFixed(1)} N·m</span>}
    </figcaption>
    <svg className="w-full" viewBox="0 0 440 180" role="img" aria-label="Torque over one rotor pitch on a shared scale">
      {ticks.map(v => <g key={v}>
        <line x1="36" x2="424" y1={y(v)} y2={y(v)} stroke="currentColor" opacity=".2"/>
        <text x="29" y={y(v)+4} fill="currentColor" textAnchor="end" fontSize="11">{v}</text>
      </g>)}
      {[0, 15, 30, 45, 60].map(v => <text key={v} x={36 + 388*v/60} y="171" fill="currentColor" fontSize="11" textAnchor="middle">{v}°</text>)}
      {target !== undefined && <line x1="36" x2="424" y1={y(target)} y2={y(target)}
        stroke="currentColor" strokeDasharray="2 3"><title>Required electromagnetic torque</title></line>}
      {rows.map(({point,section,color},i) => {
        const t = point.torque_nm
        if (!t.length) return null
        const points = [...t,t[0]].map((v,k)=>[36+388*k/t.length, y(v)].join(",")).join(" ")
        return <polyline key={section.key} fill="none" stroke={color} strokeWidth="2.25"
          strokeDasharray={i%2 ? "6 3" : undefined} points={points}><title>{section.name}</title></polyline>
      })}
    </svg>
  </figure>
}

export function ShapeDrives({sections}: {sections: Section[]}) {
  const [chosen,setChosen] = useState<number>()
  const speeds = [...new Set(sections.flatMap(s=>s.drive?.map(d=>d.rpm) ?? []))].sort((a,b)=>a-b)
  if (!speeds.length) return null
  const rpm = chosen !== undefined && speeds.includes(chosen) ? chosen : speeds[0]
  const rows = sections.filter(s=>s.drive?.length).flatMap((section,i) => {
    const point = section.drive?.find(d=>d.rpm===rpm)
    return point ? [{section, point, color:colors[i%colors.length]}] : []
  })
  const metrics: [string, (p:Drive)=>string][] = [
    ["Stack · mm", p=>p.stack_mm.toFixed(2)],
    ["Active mass · kg", p=>p.mass_kg.toFixed(3)],
    ["Bus · V", p=>p.bus_v.toFixed(0)],
    ["Turn on", p=>p.on_deg.toFixed(2)+"°"],
    ["Turn off", p=>p.off_deg.toFixed(2)+"°"],
    ["EM power · kW", p=>p.em_kw.toFixed(2)],
    ["EM · kW/kg active", p=>(p.em_kw/p.mass_kg).toFixed(2)],
    ["12% screen · kW", p=>p.covered_kw.toFixed(2)],
    ["Shaft estimate · kW", p=>p.nominal_shaft_kw.toFixed(2)],
    ["Torque ripple", p=>(100*p.ripple).toFixed(1)+"%"],
    ["Device peak · A", p=>p.peak_a.toFixed(2)],
    ["Winding RMS · A/mm²", p=>p.j_rms.toFixed(2)],
    ["Iron loss · W", p=>p.iron_w.toFixed(0)],
  ]
  return <details className="rounded-xl border bg-card p-4">
    <summary className="cursor-pointer text-sm font-semibold">Compare retuned controls <span className="ml-2 font-normal text-muted-foreground">Fixed stacks · coupled field solves</span></summary>
    <div className="mt-4 grid items-start gap-6 lg:grid-cols-2">
      <div className="space-y-3">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Drive speed">
          {speeds.map(v=><button type="button" key={v} aria-pressed={v===rpm} onClick={()=>setChosen(v)}
            className="rounded-md border px-3 py-2 font-mono text-xs hover:bg-accent aria-pressed:border-[#e8b04a] aria-pressed:bg-accent">{speed(v)} r/min</button>)}
        </div>
        <TorqueChart rows={rows}/>
        <div className="flex flex-wrap gap-4 text-xs">
          {rows.map(({section,color},i)=><span className="inline-flex items-center gap-2" key={section.key}>
            <span className="w-6 border-t-2" style={{borderColor:color,borderTopStyle:i%2?"dashed":"solid"}}/>{section.name}
          </span>)}
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full table-fixed text-right text-xs">
          <thead><tr><th className="w-[44%] pb-2 text-left">Refined mesh</th>
            {rows.map(({section,color})=><th className="px-1 pb-2" key={section.key} style={{color}}>{section.name}</th>)}
          </tr></thead>
          <tbody>{metrics.map(([name,format])=><tr className="border-t" key={name}>
            <th scope="row" className="py-1.5 pr-2 text-left font-normal text-muted-foreground">{name}</th>
            {rows.map(({section,point})=><td key={section.key} className="px-1 font-mono">{format(point)}</td>)}
          </tr>)}</tbody>
        </table>
      </div>
    </div>
    <p className="mt-3 text-xs leading-relaxed text-muted-foreground">The 12% screen shows the highest 0.25 kW step covered by these controls with a fixed allowance. Device peak includes estimated ripple. Check the small margin to 170 A and bus voltage before selecting a design. The shaft estimate subtracts modeled iron and mechanical losses. Iron loss is extrapolated. Neither figure establishes thermal capability.</p>
  </details>
}
