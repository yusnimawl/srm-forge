// @vitest-environment jsdom
import { act } from "react"
import { createRoot } from "react-dom/client"
import { expect, it } from "vitest"
import { ShapeDrives } from "./ShapeDrives"

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const base = { key:"a", name:"Open slot", geometry:{}, od:182, rotor:98, mass:9, status:"solved", options:[], notes:[], waveform:[] }
const point = { rpm:10342.8, stack_mm:85.22, mass_kg:9.53, bus_v:355, em_kw:33.68, covered_kw:30,
  nominal_shaft_kw:33.25, peak_a:169.95, j_rms:13.46, iron_w:400, ripple:.319, torque_nm:[25,23,27,24], on_deg:19, off_deg:53 }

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
