import { expect, it } from "vitest"
import { renderToStaticMarkup } from "react-dom/server"
import { ShapeView } from "./ShapeStudyPage"

it("keeps pending sections visible without inventing field results", () => {
  const g = { view_box: [-80,-80,160,160], stator:"M0 0", rotor:"M0 0", shaft:"M0 0", coils:[] }
  const section = { key:"test", name:"Curved poles", od:160, rotor:90, geometry:g, mass:8, status:"pending", options:[] }
  const html = renderToStaticMarkup(<ShapeView study={{state:"ready", sections:[{...section, notes:[], waveform:[]}], samples:24, updated:0, rejected:[], rpm:10342.8}} />)
  expect(html).toContain("Curved poles")
  expect(html).toContain("pending")
  expect(html).toContain("<svg")
  expect(html).not.toContain("NaN")
})

import { atTorque, paretoAtTorque, searchFront } from "./shapeTradeoffs"
import type { components } from "@/api/schema"

const base: components["schemas"]["ShapePoint"] = { stack_mm: 60, mass_kg: 6, torque_nm: 20, dc_w: 1500, iron_w: 120,
  stress_factor: 2, heat_flux: 30, j_rms: 15, ripple: .3, saliency: 3, flux_wb: .12, excluded: [], front: true }

it("matches torque by interpolating the 2D stack and retaining the fixed end turns", () => {
  const longer = {...base, stack_mm:120, torque_nm:40, mass_kg:11, dc_w:2500, iron_w:240, flux_wb:.24}
  const match = atTorque([base,longer],30,180)!
  expect(match.stack_mm).toBe(90)
  expect(match.mass_kg).toBe(8.5)
  expect(match.dc_w).toBe(2000)
  expect(match.iron_w).toBe(180)
  expect(match.heat_flux).toBeCloseTo(2180/(.18*.09*Math.PI)/1000)
  expect(atTorque([base,longer],45,180)).toBeUndefined()
})

it("separates matched torque tradeoffs and excludes points outside the screens", () => {
  const options=[base,{...base, mass_kg:7},{...base, mass_kg:7, dc_w:1200},{...base, mass_kg:4, excluded:["stress"]}]
  expect(paretoAtTorque(options).map(o=>o.front)).toEqual([true,false,true,false])
})

it("shows the objectives driving the search independently of the broader screening table", () => {
  const options=[base,{...base,mass_kg:6.1, dc_w:1530, iron_w:115, stress_factor:3}, {...base, mass_kg:7, ripple:.2}]
  expect(searchFront(options)).toEqual([true,false,true])
  expect(paretoAtTorque(options).map(o=>o.front)).toEqual([true,true,true])
  expect(searchFront([{...base,excluded:["stress"]},options[1]])).toEqual([false,true])
})

it("shows an exact match even when a custom sweep contains just one stack", () => {
  expect(atTorque([base], base.torque_nm, 180)).toEqual(base)
  expect(atTorque([base], base.torque_nm + 1, 180)).toBeUndefined()
})

it("keeps Open slot stack results visible when Reference was rejected", () => {
  const geometry = { view_box: [-80,-80,160,160], stator:"M0 0", rotor:"M0 0", shaft:"M0 0", coils:[] }
  const common = { geometry, od:160, rotor:90, mass:8, waveform:[], notes:[] }
  const html = renderToStaticMarkup(<ShapeView study={{state:"finished", samples:24, updated:0, rejected:[], rpm:10342.8,
    sections:[
      {...common, key:"ref", name:"Reference", status:"rejected", options:[]},
      {...common, key:"alt", name:"Open slot", status:"solved", options:[base]},
    ]}} />)
  expect(html).not.toContain("Match reference torque")
  expect(html).toContain("Stack comparison")
  expect(html).toContain("20.00")
  expect(html).toContain("1500")
})
