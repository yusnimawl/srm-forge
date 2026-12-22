import { lazy, Suspense, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { api } from "@/api/client"
import type { components } from "@/api/schema"
import type { Geometry } from "@/components/candidate/MotorDiagram"
import { atTorque, paretoAtTorque } from "./shapeTradeoffs"
import { LINE_COLORS } from "@/lib/analysis"
import { BikeGate } from "./BikeGate"
import { ShapeDrives } from "./ShapeDrives"

type Study = components["schemas"]["ShapeReport"]
type Section = components["schemas"]["ShapeSection"]
type Point = components["schemas"]["ShapePoint"]

const ShapePlot = lazy(() => import("./ShapePlot"))

const fmt = (v: number | undefined, n = 2) => v === undefined ? "—" : v.toFixed(n)

function Drawing({ section, size, overlay, small }: { section: Section; size: number; overlay?: Section; small?: boolean }) {
  const g = section.geometry as Geometry
  const ref = overlay?.geometry as Geometry | undefined
  const h = size/2
  return (
    <svg viewBox={[-h,-h,size,size].join(" ")} className={small ? "size-20" : "mx-auto w-full max-w-[440px]"} role="img" aria-label={section.name+" cross-section"}>
      <g fillRule="evenodd" strokeWidth=".32" stroke="var(--iron-edge)">
        <path d={g.stator} fill="#41413e" />
        <path d={g.rotor} fill="#52504b" stroke="#b6ae9d" />
        <path d={g.shaft} fill="var(--background)" />
      </g>
      {g.coils.map(c => <path key={c.name} d={c.d} fill={LINE_COLORS[c.phase.charCodeAt(0)-65]} opacity={c.sign==="+" ? .9 : .5} />)}
      {ref && <g fill="none" stroke="#e8b04a" strokeDasharray="1.5 1" strokeWidth=".45">
        <path d={ref.stator} /><path d={ref.rotor} />
      </g>}
    </svg>
  )
}

function Metrics({ point, section }: { point?: Point; section: Section }) {
  const pairs = [
    ["Active mass", fmt(point?.mass_kg ?? section.mass, 3), "kg"],
    ["Mean EM torque",fmt(point?.torque_nm),"N·m"],
    ["Torque ripple",fmt(point && 100*point.ripple,1),"%"],
    ["Saliency at 80 A",fmt(point?.saliency),"×"],
    ["Aligned linkage",fmt(point?.flux_wb,3),"Wb·turn"],
    ["Iron B, 99.9th percentile",fmt(section.peak_t ?? undefined),"T"],
    ["Iron loss",fmt(point?.iron_w,0),"W"],
    ["Winding DC loss",fmt(point?.dc_w,0),"W"],
    ["Peak RMS density",fmt(point?.j_rms),"A/mm²"],
    ["Loss per outer area",fmt(point?.heat_flux,1),"kW/m²"],
    ["Rotor stress at overspeed",fmt(section.peak_mpa ?? undefined,1),"MPa"],
    ["Stress factor",fmt(point?.stress_factor),"×"],
  ]
  return <dl className="grid grid-cols-2 gap-x-6 gap-y-3">{pairs.map(([title, value, unit]) =>
    <div key={title} className="border-b border-border pb-2">
      <dt className="text-xs text-muted-foreground">{title}</dt>
      <dd className="mt-1 font-mono text-base">{value} <span className="text-xs text-muted-foreground">{unit}</span></dd>
    </div>)}</dl>
}

function Wave({ data }: { data: number[] }) {
  const points = [...data, data[0]]
  const low = Math.min(...points,0), high = Math.max(...points,1)
  const y = (value: number) => 63 - (value-low)/(high-low)*60
  return <svg role="img" aria-label="EM torque over one pitch (N·m)" viewBox="0 0 300 68" className="w-full">
    <path d={"M0 "+y(0)+" h300"} stroke="var(--border-strong)" />
    <polyline fill="none" stroke="#e8b04a" strokeWidth="1.5" points={points.map((v,i)=>[300*i/data.length,y(v)].join(",")).join(" ")} />
  </svg>
}

export function ShapeView({study}: {study: Study}) {
  const [key, pick] = useState("")
  const [overlay, toggle] = useState(false)
  const [zoom, setZoom] = useState(false)
  const [stack, setStack] = useState(78.131)
  const [preferMatch, setMatch] = useState(true)
  const [front, setFront] = useState(false)
  const sections = study.sections
  const current = sections.find(s => s.key===key) ?? sections[0]
  if (!current) return <div><h1 className="text-2xl">Shape explorer</h1><p className="mt-3 text-muted-foreground">Waiting for geometry from the offline search.</p></div>
  const reference = sections.find(s=>s.name==="Reference")
  const base = reference?.status==="solved"
    ? reference.options.find(o=>Math.abs(o.stack_mm-78.131)<.01) : undefined
  const match = preferMatch && !!base
  const matched = sections.flatMap(s => {
    const p = base && atTorque(s.options,base.torque_nm,s.od)
    return p ? [{s,p}] : []
  })
  const adjusted = paretoAtTorque(matched.map(({p})=>p))
  const rows = match ? matched.map(({s},i)=>({s,p:adjusted[i]})).sort((a,b)=>a.p.mass_kg-b.p.mass_kg)
    : sections.flatMap(s => s.options.map(p => ({s,p})))
  const point = match ? rows.find(({s})=>s===current)?.p : current.options.reduce<Point|undefined>((prev,p)=>!prev || Math.abs(stack-p.stack_mm)<Math.abs(stack-prev.stack_mm) ? p : prev,undefined)
  const completed = sections.filter(s=>s.status==="solved").length
  const size = 1.07*Math.max(...sections.map(s=>s.od))
  return <div className="mx-auto max-w-[1340px] space-y-5">
    <header className="flex flex-wrap items-start justify-between gap-3">
      <div><p className="text-xs tracking-widest text-muted-foreground">STUDY H / 8 STATOR · 6 ROTOR</p>
        <h1 className="mt-1 text-2xl font-semibold">Shape explorer</h1>
        <p className="mt-1 text-sm text-muted-foreground">Stack sweep at {study.rpm.toLocaleString("en-US")} r/min with the same four phase currents. Thermal capability remains unverified.</p>
      </div>
      <div className="rounded-md border px-4 py-2 text-sm"><span className="text-[#9bd88a]">{study.state}</span> · {completed} of {sections.length} solved</div>
    </header>
    <BikeGate pairs={study.bike_gate} />
    <ShapeDrives sections={[...sections, ...(study.drive_only ?? [])]} />
    <div className="flex gap-2 overflow-x-auto pb-2">
      {sections.map(s=><button key={s.key} aria-pressed={s===current} onClick={()=>pick(s.key)}
        className="flex min-w-[126px] flex-1 flex-col items-center gap-1 rounded-lg border bg-card p-2 text-sm hover:bg-accent aria-pressed:border-[#e8b04a]">
        <Drawing section={s} size={size} small />{s.name}<span className="text-xs text-muted-foreground">{s.status}</span>
      </button>)}
    </div>
    {base && <div className="flex flex-wrap items-center gap-3 rounded-lg border bg-card p-3 text-sm">
      <label className="flex items-center gap-2 font-medium"><input type="checkbox" checked={match} onChange={e=>setMatch(e.target.checked)} />
        Match reference torque · {fmt(base.torque_nm)} N·m</label>
      <span className="text-xs text-muted-foreground">{match ? "Adjusted stack lengths within the sweep. Compare active mass and losses at matched electromagnetic torque." : "Select a stack length or match all solved shapes to the reference."}</span>
    </div>}
    <div className="grid gap-4 xl:grid-cols-[1.2fr_1fr]">
      <div className="rounded-xl border bg-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-medium">{current.name}</h2>
          <div className="flex gap-4 text-xs">
            {reference && <label><input type="checkbox" checked={overlay} onChange={e=>toggle(e.target.checked)} /> Overlay reference</label>}
            <label><input type="checkbox" checked={zoom} onChange={e=>setZoom(e.target.checked)} /> Zoom rotor</label>
          </div>
        </div>
        <div className="my-4 overflow-hidden rounded-lg bg-background py-3">
          <Drawing section={current} size={zoom ? current.rotor*1.15 : size} overlay={overlay?reference:undefined} />
        </div>
        <div className="flex flex-wrap justify-between gap-3 font-mono text-xs text-muted-foreground">
          <span>Stator Ø {fmt(current.od,1)} mm</span><span>Rotor Ø {fmt(current.rotor,1)} mm</span>
          <span>Stack {fmt(point?.stack_mm ?? 78.131,1)} mm</span>
        </div>
      </div>
      <section className="space-y-4 rounded-xl border bg-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold">Screening results</h2>
          {point && !match && <label className="text-sm">Stack <select className="rounded border bg-background p-1" value={point.stack_mm} onChange={e=>setStack(+e.target.value)}>
            {current.options.map(o=><option key={o.stack_mm} value={o.stack_mm}>{fmt(o.stack_mm,1)} mm</option>)}
          </select></label>}
        </div>
        {match && !point && current.status==="solved" && <p className="text-sm text-warn">Target outside the stack range. Showing the original geometry.</p>}
        {match && point && base && <p className="text-sm text-muted-foreground">At matched torque · {fmt(point.mass_kg-base.mass_kg,3)} kg and {fmt(point.dc_w+point.iron_w-base.dc_w-base.iron_w,0)} W loss change from reference</p>}
        <Metrics section={current} point={point} />
        {current.waveform.length>0 && <div><div className="flex justify-between text-xs text-muted-foreground"><span>EM torque over one pitch (N·m)</span><span>{fmt(Math.min(...current.waveform)*(point?.stack_mm ?? 78.131)/78.131,1)} – {fmt(Math.max(...current.waveform)*(point?.stack_mm ?? 78.131)/78.131,1)} · {study.samples} samples</span></div><Wave data={current.waveform.map(t=>t*(point?.stack_mm ?? 78.131)/78.131)} /></div>}
        {[...current.notes,...(point?.excluded ?? [])].map(n=><p className="text-xs text-warn" key={n}>{n}</p>)}
      </section>
    </div>
    {match && rows.length>1 && <Suspense fallback={<p>Loading tradeoffs…</p>}><ShapePlot rows={rows} selected={current.key} pick={pick} /></Suspense>}
    {rows.length>0 && <section>
      <div className="mb-3 flex justify-between"><h2 className="font-semibold">Stack comparison</h2>
        <label className="text-sm"><input type="checkbox" checked={front} onChange={e=>setFront(e.target.checked)} /> Pareto front only</label></div>
      <div className="max-h-96 overflow-auto rounded-lg border">
        <table className="w-full whitespace-nowrap text-right font-mono text-xs">
          <thead className="sticky top-0 bg-card text-muted-foreground"><tr>{["Section", "Stack mm","kg","EM N·m","N·m/kg","Ripple %","Iron W","DC W","Stress factor","Screen"].map(k=><th className="p-3" key={k}>{k}</th>)}</tr></thead>
          <tbody>{rows.filter(({p})=>!front||p.front).map(({p,s})=>
            <tr key={s.key+p.stack_mm} className={p===point?"bg-accent":"border-t hover:bg-accent"}>
              <td className="p-2"><button className="underline" onClick={()=>{pick(s.key);if (!match) setStack(p.stack_mm)}}>{s.name}</button></td>
              {[fmt(p.stack_mm,1),fmt(p.mass_kg),fmt(p.torque_nm),fmt(p.torque_nm/p.mass_kg),fmt(100*p.ripple,1),fmt(p.iron_w,0),fmt(p.dc_w,0),fmt(p.stress_factor),p.excluded.length?"Outside":p.front?"Front":"Dominated"].map((v,i)=><td className="px-3" key={i}>{v}</td>)}
            </tr>)}</tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-muted-foreground">The table uses a broader Pareto front with separate iron and DC losses, heat per area, stress, torque, mass, ripple and saliency. Only sampled designs are compared. Temperature, shaft power and fatigue still need separate checks.</p>
    </section>}
    {study.rejected.map(n=><p key={n} className="text-sm text-warn">{n}</p>)}
  </div>
}

export function ShapeStudyPage() {
  const query = useQuery({queryKey:["shape-study"],queryFn:()=>api<Study>("/api/shape-study"),refetchInterval:query=>query.state.data?.state==="finished"?30000:5000})
  if (query.isError) return <p role="alert">The shape report is unavailable. Retrying…</p>
  return query.data ? <ShapeView study={query.data} /> : <p aria-busy="true">Loading the shape comparison…</p>
}
