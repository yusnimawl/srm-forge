// @vitest-environment jsdom
import { act } from "react"
import { createRoot } from "react-dom/client"
import { expect, it } from "vitest"
import { ShapeDrives } from "./ShapeDrives"
import { ShapeView } from "./ShapeStudyPage"

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const base = { key:"a", name:"Open slot", geometry:{}, od:182, rotor:98, mass:9, status:"solved", options:[], notes:[], waveform:[] }
const point = { rpm:10342.8, stack_mm:85.22, mass_kg:9.53, bus_v:355, em_kw:33.68, covered_kw:30,
  nominal_shaft_kw:33.25, peak_a:169.95, j_rms:13.46, iron_w:400, ripple:.319, torque_nm:[25,23,27,24], on_deg:19, off_deg:53 }

const geometry = {stator:"M1 1", rotor:"M2 2", shaft:"M3 3", coils:[]}
const study = {state:"finished" as const, samples:24, updated:0, rpm:10342.8, rejected:[]}

it("shows a drive-only cut without changing the stack selector or solved count", async () => {
  const container = document.createElement("div")
  const root = createRoot(container)
  const stack = {stack_mm:78, mass_kg:8, torque_nm:25, dc_w:1500, iron_w:120, stress_factor:2,
    heat_flux:30, j_rms:15, ripple:.3, saliency:3, flux_wb:.12, excluded:[], front:true}
  const opened = {...base, geometry, drive:[point], options:[stack]}
  const cut = {key:"cut", name:"Field cut", drive:[{...point, em_kw:33.25, covered_kw:29.5}]}
  try {
    await act(async()=>root.render(<ShapeView study={{...study, sections:[opened], drive_only:[cut]}}/>))
    const panel = container.querySelector("details")!
    expect(panel.textContent).toContain("Field cut")
    expect(panel.textContent).toContain("29.50")
    expect(panel.querySelectorAll("polyline")).toHaveLength(2)
    expect(container.textContent).toContain("1 of 1 solved")
    expect(container.querySelectorAll("select option")).toHaveLength(1)
    expect(container.querySelector("select")?.value).toBe("78")
    expect(container.querySelector('[aria-label="Field cut cross-section"]')).toBeNull()
    expect(container.querySelectorAll("table")[1].textContent).not.toContain("Field cut")
  } finally { await act(async()=>root.unmount()) }
})

it("overlays the named Reference even after reordering and drops it when absent", async () => {
  const container = document.createElement("div")
  const root = createRoot(container)
  const opened = {...base, geometry}
  const reference = {...opened, key:"ref", name:"Reference", geometry:{...geometry, stator:"M4 4"}}
  const toggle = () => Array.from(container.querySelectorAll("label"))
    .find(label=>label.textContent?.includes("Overlay reference"))?.querySelector("input")
  const overlay = () => container.querySelector("g[stroke-dasharray] path")?.getAttribute("d")
  try {
    await act(async()=>root.render(<ShapeView study={{...study, sections:[opened, reference]}}/>))
    await act(async()=>toggle()!.click())
    expect(overlay()).toBe("M4 4")
    await act(async()=>root.render(<ShapeView study={{...study, sections:[opened]}}/>))
    expect(toggle()).toBeUndefined()
    expect(overlay()).toBeUndefined()
  } finally { await act(async()=>root.unmount()) }
})

it("keeps the drive comparison separate and never substitutes a missing speed", async () => {
  const container = document.createElement("div")
  const root = createRoot(container)
  try {
    await act(async()=>root.render(<ShapeDrives sections={[base]}/>))
    expect(container.innerHTML).toBe("")
    const sections = [
      {...base, drive:[{...point,rpm:15912,em_kw:44.96,torque_nm:[35,15,45,21]},point]},
      {...base, key:"b", name:"Field cut", drive:[{...point,em_kw:33.25,peak_a:169.83}]},
    ]
    await act(async()=>root.render(<ShapeDrives sections={sections}/>))
    expect(container.querySelectorAll("polyline")).toHaveLength(2)
    expect(container.textContent).toContain("169.83")
    expect(container.textContent).toContain("30.00")
    expect(container.textContent).toContain("3.53")
    expect(container.textContent).not.toContain("44.96")
    await act(async()=>container.querySelectorAll("button")[1].click())
    expect(container.querySelectorAll("polyline")).toHaveLength(1)
    expect(container.textContent).toContain("44.96")
    expect(container.textContent).not.toContain("Field cut")
    await act(async()=>root.render(<ShapeDrives sections={[sections[1]]}/>))
    expect(container.textContent).toContain("169.83")
    expect(container.innerHTML).not.toContain("NaN")
  } finally { await act(async()=>root.unmount()) }
})

it("keeps the low-speed gate and equal-output checks separate from stack and speed selectors", async () => {
  const container = document.createElement("div")
  const root = createRoot(container)
  const p = {shaft_w:18117, spread_w:17, dc_w:2968, iron_w:98, mechanical_w:2, peak_a:169.95,
    j_rms:13.4, ripple:.32, rms_ac_nm:3.215, mean_error_nm:-21.39, torque_nm:[28,35,32,33]}
  const m = {...p, shaft_w:17766, mean_error_nm:.03}
  const pairs = [
    {bus_v:300 as const, target_w:30000, matched:false, open_slot:p, field_cut:{...p,shaft_w:17916}},
    {bus_v:300 as const, target_w:17750, matched:true, open_slot:m, field_cut:{...m,shaft_w:17787}},
    {bus_v:355 as const, target_w:30000, matched:false, open_slot:{...p,shaft_w:18312}, field_cut:p},
  ]
  await act(async () => root.render(<ShapeView study={{...study, sections:[{...base,geometry}], bike_gate:pairs}} />))
  const panel = container.querySelector('[aria-label="Bike base speed"]')!
  expect(panel.textContent).toContain("18.117")
  expect(panel.textContent).toContain("17.916")
  expect(panel.textContent).toContain("3.215")
  expect(panel.textContent).toContain("Target ≈ 54.2 N·m")
  expect(panel.querySelectorAll("polyline")).toHaveLength(2)
  const buttons = panel.querySelectorAll("button")
  await act(async () => buttons[1].click())
  expect(panel.textContent).toContain("17.766")
  expect(panel.textContent).toContain("Target ≈ 32.1 N·m")
  expect(panel.textContent).toContain("17.787")
  expect(panel.textContent).toContain("Modeled loss")
  expect(panel.textContent).not.toContain("18.117")
  await act(async () => buttons[2].click())
  expect(panel.textContent).toContain("18.312")
  expect(panel.textContent).not.toContain("Modeled loss")
  expect(container.textContent).toContain("1 of 1 solved")
  await act(async () => root.unmount())
})

it("withholds the loss comparison when both exceed 30 kW but differ by 180 W", async () => {
  const container = document.createElement("div")
  const root = createRoot(container)
  const p = {shaft_w:30120, spread_w:17, dc_w:2968, iron_w:98, mechanical_w:2, peak_a:169.95,
    j_rms:13.4, ripple:.32, rms_ac_nm:3.215, mean_error_nm:.216, torque_nm:[50,56,59,52]}
  const pair = {bus_v:300 as const, target_w:30000, matched:false, open_slot:p, field_cut:{...p,shaft_w:30300}}
  await act(async () => root.render(<ShapeView study={{...study,sections:[{...base,geometry}],bike_gate:[pair]}} />))
  const panel = container.querySelector('[aria-label="Bike base speed"]')!
  expect(panel.textContent).toContain("Both designs meet the target")
  expect(panel.textContent).toContain("180 W apart")
  expect(panel.textContent).not.toContain("within 50 W")
  expect(panel.textContent).not.toContain("Modeled loss")
  expect(panel.textContent).not.toContain("DC winding loss")
  expect(container.textContent).toContain("1 of 1 solved")
  await act(async () => root.unmount())
})

it("switches between the full-current gate and a loss match at the same 30 kW target", async () => {
  const container = document.createElement("div")
  const root = createRoot(container)
  const p = {shaft_w:30120, spread_w:17, dc_w:2968, iron_w:98, mechanical_w:2, peak_a:169.95,
    j_rms:13.4, ripple:.32, rms_ac_nm:3.215, mean_error_nm:.216, torque_nm:[50,56,59,52]}
  const gate = {bus_v:300 as const, target_w:30000, matched:false, open_slot:p, field_cut:{...p,shaft_w:30300}}
  const match = {...gate,matched:true,open_slot:{...p,shaft_w:30020},field_cut:{...p,shaft_w:30040}}
  try {
    await act(async () => root.render(<ShapeView study={{...study,sections:[{...base,geometry}],bike_gate:[gate,match]}} />))
    const panel = container.querySelector('[aria-label="Bike base speed"]')!
    const [request, compare] = Array.from(panel.querySelectorAll("button"))
    expect(request.textContent).not.toEqual(compare.textContent)
    expect(panel.textContent).toContain("30.120")
    expect(panel.textContent).not.toContain("Modeled loss")
    await act(async () => compare.click())
    expect(panel.textContent).toContain("30.020")
    expect(panel.textContent).toContain("30.040")
    expect(panel.textContent).toContain("Modeled loss")
    await act(async () => request.click())
    expect(panel.textContent).toContain("30.300")
    expect(panel.textContent).not.toContain("Modeled loss")
  } finally { await act(async () => root.unmount()) }
})
