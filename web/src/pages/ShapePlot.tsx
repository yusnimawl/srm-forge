import { useState } from "react"
import type { Data, Layout } from "plotly.js-dist-min"
import { Plot, plotTheme, useColors } from "@/components/PlotlyPlot"
import type { components } from "@/api/schema"
import { searchFront } from "./shapeTradeoffs"

type Point = components["schemas"]["ShapePoint"]
type Entry = {p: Point; s: components["schemas"]["ShapeSection"]}
const metrics: Record<string, (p: Point) => number> = {
  "DC + iron loss (W)": p => p.dc_w + p.iron_w,
  "Torque ripple (%)": p => 100*p.ripple,
  "Saliency at 80 A": p => p.saliency,
  "Stress factor": p => p.stress_factor,
  "Loss per area (kW/m²)": p => p.heat_flux,
  "Aligned linkage (Wb·turn)": p => p.flux_wb,
}

export default function ShapePlot({rows, selected, pick}: {
  rows: Entry[]; selected: string; pick: (id: string) => void
}) {
  const [metric, setMetric] = useState(Object.keys(metrics)[0])
  const colors = useColors()
  const theme = plotTheme(colors)
  const front = searchFront(rows.map(r => r.p))
  const data: Data[] = [{
    type:"scatter", mode:"markers",
    x:rows.map(({p})=>p.mass_kg), y:rows.map(({p})=>metrics[metric](p)),
    customdata:rows.map(({s})=>s.key),
    text:rows.map(({s,p},i)=>s.name+" · "+(p.excluded.length?"Outside screen":front[i]?"Search front":"Dominated")),
    hovertemplate:"%{text}<br>%{x:.3f} kg · %{y:.2f}<extra></extra>",
    marker:{
      size:rows.map(({s})=>s.key===selected?17:12),
      symbol:rows.map(({s,p})=>p.excluded.length?"x":s.key===selected?"diamond":"circle"),
      color:rows.map(({s},i)=>s.key===selected?"#e8b04a":front[i]?"#9bd88a":colors.muted),
      line:{color:colors.raised,width:1},
    },
  }]
  const layout = {...theme, height:280, margin:{l:62,r:20,t:10,b:46},
    xaxis:{...theme.xaxis,title:{text:"Active mass (kg)"}},
    yaxis:{...theme.yaxis,title:{text:metric},automargin:true}}
  return <section className="space-y-2 rounded-xl border bg-card p-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-semibold">Equal torque · {front.filter(Boolean).length} on the search front</h2>
      <select className="rounded border bg-background p-1 text-sm" aria-label="Compare by" value={metric} onChange={e=>setMetric(e.target.value)}>
        {Object.keys(metrics).map(m=><option key={m}>{m}</option>)}
      </select>
    </div>
    <Plot data={data} layout={layout as Partial<Layout>} config={{responsive:true, displayModeBar:false}}
      onClick={e=>{const id = e.points[0]?.customdata; if (typeof id==="string") pick(id)}} />
    <p className="text-xs text-muted-foreground">Select a dot to inspect it above. Gold marks the selection. Green marks other designs on the four-objective front for mass, DC plus iron loss, ripple and saliency. Crosses fall outside the screens.</p>
  </section>
}
