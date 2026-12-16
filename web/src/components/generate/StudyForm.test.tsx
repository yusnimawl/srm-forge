// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act } from "react"
import { createRoot } from "react-dom/client"
import { MemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"
import { GeneratePage } from "@/pages/GeneratePage"

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const json = (status: number, body: unknown) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }))

const PRESET = {
  spec: {
    name: "bike 2026-12-07",
    requirements: {
      peak_power_w: 30000, bus_voltage_v: 300, max_bus_voltage_v: 420, max_outer_diameter_m: 0.2, max_length_m: 0.18,
      phase_current_a: 170, switching_frequency_hz: 20000, continuous_power_w: 12000,
    },
    speed: { wheel_rpm: 1326, base_share: 1 / 3, ratios: [8, 12, 15] },
    coolings: {
      jacket: {},
      spray_nozzle: { jacket: null, end_spray: { inlet_c: 60, flow_m3s: 6.67e-5, rig: "nozzle_hairpin" } },
      spray_shaft: { jacket: null, end_spray: { inlet_c: 60, flow_m3s: 6.67e-5, rig: "shaft_spray" } },
    },
    seeds: [0, 1],
    settings: { preset: "screening", stack_solve: true, n_candidates: 200, shortlist: 12, per_pole_set: 3 },
    margin: null,
    finalists: 5,
    preset_name: "bike",
  },
  stack_target: 1.232,
  resolved_margin: 1.05,
  design_seconds: 768,
  rating_seconds: 9334,
  single_pulse: true,
}

type Reply = (init?: RequestInit) => Promise<Response>
let routes: Record<string, Reply> = {}
const calls: { url: string; method: string; body: any }[] = []
const roots: { unmount: () => void }[] = []

/** The form with the Bike preset; `magnetic` false switches Magnetic only off, so the rated form shows. */
async function mount({ magnetic = false }: { magnetic?: boolean } = {}) {
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    calls.push({ url, method: init?.method ?? "GET", body: init?.body ? JSON.parse(init.body as string) : undefined })
    const r = routes[`${init?.method ?? "GET"} ${url}`]
    return r ? r(init) : json(200, {})
  })
  routes["GET /api/studies/presets/bike"] = () => json(200, PRESET)
  routes["GET /api/materials"] = () => json(200, [{ name: "10JNEX900", grade: "C", thickness_mm: 0.1, js: 2 }])
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const host = document.createElement("div")
  document.body.append(host)
  const root = createRoot(host)
  roots.push(root)
  await act(async () => {
    root.render(<QueryClientProvider client={client}><MemoryRouter><GeneratePage /></MemoryRouter></QueryClientProvider>)
  })
  await act(async () => { await new Promise((r) => setTimeout(r, 30)) })
  if (!magnetic) await act(async () => { (document.getElementById("magnetic-only") as HTMLElement).click() })
}

afterEach(async () => {
  await act(async () => { roots.splice(0).forEach((r) => r.unmount()) })
  document.body.innerHTML = ""
  routes = {}
  calls.length = 0
  vi.unstubAllGlobals()
})

const $ = (id: string) => document.getElementById(id) as HTMLInputElement
const button = (text: string) => Array.from(document.body.querySelectorAll("button")).find((b) => b.textContent?.includes(text)) as HTMLButtonElement
const setValue = async (el: HTMLInputElement, value: string) => {
  await act(async () => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(el, value)
    el.dispatchEvent(new Event("input", { bubbles: true }))
  })
}
/** The visible checkbox that a hidden input (which carries the id) stands for. */
const box = (id: string) => document.querySelector(`[role="checkbox"][aria-labelledby="${id}-label"]`) as HTMLElement
const click = (el: HTMLElement) => act(async () => { el.click() })
const slider = () => document.querySelector('input[type="range"]') as HTMLInputElement
const submit = async () => {
  await click(button("Generate"))
  await act(async () => { await new Promise((r) => setTimeout(r, 30)) })
}
const post = () => calls.find((c) => c.url === "/api/studies" && c.method === "POST")

describe("StudyForm", () => {
  it("fills the form from the Bike preset", async () => {
    await mount()
    expect($("peak-kw").value).toBe("30")
    expect($("ratios").value).toBe("8, 12, 15")
    expect(document.title).toBe("Generate · SRM designer")
  })

  it("gives every input a label, and the peak power label names its unit", async () => {
    await mount()
    const inputs = Array.from(document.querySelectorAll<HTMLInputElement>("form input")).filter((i) => i.type !== "hidden" && !i.hasAttribute("aria-hidden"))
    expect(inputs.length).toBeGreaterThan(8)
    for (const i of inputs) expect(i.labels?.length || i.getAttribute("aria-labelledby"), i.id || i.name).toBeTruthy()
    expect($("peak-kw").labels![0].textContent).toContain("kW")
    expect(document.querySelector("form")!.getAttribute("aria-labelledby")).toBe(document.querySelector("h1")!.id)
  })

  it("folds the budget into a summary line that opens on tap", async () => {
    await mount()
    const toggle = button("200 designs per run, seeds 0 and 1, screening, rate top 5")
    expect(toggle.getAttribute("aria-expanded")).toBe("false")
    expect($("seeds") === null || $("seeds").closest("[hidden]") !== null).toBe(true)
    await click(toggle)
    expect(toggle.getAttribute("aria-expanded")).toBe("true")
    expect($("seeds").value).toBe("0, 1")
  })

  it("names the slider Margin, floors it at the resolved margin and shows 3 decimals", async () => {
    await mount()
    const s = slider()
    const label = document.getElementById(s.getAttribute("aria-labelledby")!)
    expect(label?.textContent).toBe("Margin")
    expect(s.getAttribute("aria-valuetext")).toBe("1.232")
    expect(s.min).toBe("1.05")
    expect(s.max).toBe("1.3")
  })

  it("warns below the target in the status line and resets", async () => {
    await mount()
    const status = document.querySelector('[role="status"]')!
    expect(status.textContent).toBe("")
    expect(button("Reset margin")).toBeUndefined()
    await setValue(slider(), "1.2")
    expect(status.textContent).toContain("1.232")
    expect(document.getElementById("margin-value")!.textContent).toBe("1.200")
    await click(button("Reset margin to 1.232"))
    expect(document.getElementById("margin-value")!.textContent).toBe("1.232")
    expect(status.textContent).toBe("")
  })

  it("sends the margin as null at the preset value and as a number otherwise", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount()
    await submit()
    expect(post()!.body.margin).toBeNull()
    expect(post()!.body.requirements.peak_power_w).toBe(30000)
    expect(post()!.body.speed).toEqual({ wheel_rpm: 1326, base_share: 1 / 3, ratios: [8, 12, 15] })
    calls.length = 0
    await setValue(slider(), "1.2")
    await submit()
    expect(post()!.body.margin).toBeCloseTo(1.2)
  })

  it("shows a 422 under its field, marks it invalid, links the message and moves focus", async () => {
    routes["POST /api/studies"] = () => json(422, { detail: [{ loc: ["body", "seeds"], msg: "Value error, seeds must be non-empty", type: "value_error" }] })
    await mount()
    await submit()
    const seeds = $("seeds")
    expect(seeds.getAttribute("aria-invalid")).toBe("true")
    const err = document.getElementById(seeds.getAttribute("aria-describedby")!.split(" ")[0])!
    expect(err.textContent).toBe("seeds must be non-empty")
    expect(document.activeElement).toBe(seeds)
    expect(button("200 designs")!.getAttribute("aria-expanded")).toBe("true")
    await setValue(seeds, "0")
    expect(seeds.getAttribute("aria-invalid")).toBeNull()
  })

  it("keeps Generate enabled for invalid input", async () => {
    await mount()
    await setValue($("peak-kw"), "abc")
    expect(button("Generate").disabled).toBe(false)
  })

  it("checks the numbers before it posts: an empty or non-numeric field gets an error and focus", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount()
    await setValue($("bus-v"), "abc")
    await setValue($("od-mm"), "")
    await submit()
    expect(post()).toBeUndefined()
    const bus = $("bus-v")
    expect(bus.getAttribute("aria-invalid")).toBe("true")
    expect(document.getElementById(bus.getAttribute("aria-describedby")!.split(" ")[0])!.textContent).toBe("Enter a number or leave it empty.")
    expect($("od-mm").getAttribute("aria-invalid")).toBeNull()   // optional: empty is allowed
    expect(document.activeElement).toBe(bus)
    await setValue(bus, "300")
    expect(bus.getAttribute("aria-invalid")).toBeNull()
  })

  it("checks the budget numbers and opens the section", async () => {
    await mount()
    await click(button("200 designs"))
    await setValue($("shortlist"), "twelve")
    await click(button("200 designs"))   // fold it again
    await submit()
    expect(post()).toBeUndefined()
    expect($("shortlist").getAttribute("aria-invalid")).toBe("true")
    expect(document.activeElement).toBe($("shortlist"))
  })

  it("links a margin error to the slider", async () => {
    routes["POST /api/studies"] = () => json(422, { detail: [{ loc: ["body", "margin"], msg: "Value error, margin 1.060 is below the feasibility margin 1.050", type: "value_error" }] })
    await mount()
    await submit()
    const s = slider()
    const err = document.getElementById(s.getAttribute("aria-describedby")!)!
    expect(err.textContent).toContain("below the feasibility margin")
    expect(document.activeElement).toBe(s)
  })

  it("shows a message no field owns in the action bar", async () => {
    routes["POST /api/studies"] = () => json(422, { detail: [{ loc: ["body"], msg: "Value error, requirements.bus_voltage_v must be a finite number", type: "value_error" }] })
    await mount()
    await submit()
    expect(document.body.textContent).toContain("requirements.bus_voltage_v must be a finite number")
  })

  it("lets optional fields stay empty and drops their keys, but still refuses text in them", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount()
    for (const id of ["cont-kw", "phase-a", "max-bus-v", "od-mm", "length-mm"]) await setValue($(id), "")
    expect($("phase-a").getAttribute("aria-describedby")).toContain("phase-a-hint")
    await submit()
    const req = post()!.body.requirements
    expect(req).not.toHaveProperty("phase_current_a")
    expect(req).not.toHaveProperty("continuous_power_w")
    await setValue($("phase-a"), "abc")
    calls.length = 0
    await submit()
    expect(post()).toBeUndefined()
    expect(document.getElementById($("phase-a").getAttribute("aria-describedby")!.split(" ")[0])!.textContent).toBe("Enter a number or leave it empty.")
  })

  it("needs at least one pole set", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount()
    for (const n of [0, 1, 2, 3]) await click($(`pole-${n}`))
    await submit()
    expect(post()).toBeUndefined()
    expect(document.querySelectorAll('[role="checkbox"][aria-invalid="true"][aria-describedby="pole-sets-error"]').length).toBe(4)
    expect(document.getElementById("pole-sets-error")!.textContent).toBe("Tick at least one pole set.")
    await click($("pole-1"))
    await submit()
    expect(post()!.body.settings.pole_sets).toEqual([[8, 6, 4]])
  })

  it("still needs the peak power", async () => {
    await mount()
    await setValue($("peak-kw"), "")
    await submit()
    expect(post()).toBeUndefined()
    expect($("peak-kw").getAttribute("aria-invalid")).toBe("true")
  })
  it("offers every cooling of the preset, ticked, and sends them all with their setups", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount()
    const boxes = ["cooling-0", "cooling-1", "cooling-2"].map($)
    for (const b of boxes) {
      expect(b.checked).toBe(true)
      expect(b.disabled).toBe(false)
    }
    expect(boxes[0].labels![0].textContent).toBe("Water jacket")
    expect(boxes[1].labels![0].textContent).toBe("End spray, nozzle rig")
    expect(boxes[2].labels![0].textContent).toBe("End spray, shaft rig")
    expect(document.getElementById(box("cooling-1").getAttribute("aria-describedby")!)!.textContent).toContain("no jacket")
    expect(box("cooling-0").hasAttribute("aria-describedby")).toBe(false)
    expect(document.body.textContent).not.toContain("Refused: no oil data")
    await submit()
    expect(post()!.body.coolings).toEqual(PRESET.spec.coolings)
    expect(Object.keys(post()!.body.coolings)).toEqual(["jacket", "spray_nozzle", "spray_shaft"])
  })

  it("leaves out a cooling that is unticked and keeps the spec order", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount()
    await click($("cooling-0"))
    await submit()
    expect(post()!.body.coolings).toEqual({ spray_nozzle: PRESET.spec.coolings.spray_nozzle, spray_shaft: PRESET.spec.coolings.spray_shaft })
    calls.length = 0
    await click($("cooling-0"))
    await click($("cooling-2"))
    await submit()
    expect(Object.keys(post()!.body.coolings)).toEqual(["jacket", "spray_nozzle"])
  })

  it("needs at least one cooling", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount()
    for (const n of [0, 1, 2]) await click($(`cooling-${n}`))
    await submit()
    expect(post()).toBeUndefined()
    expect(document.getElementById("coolings-error")!.textContent).toBe("Tick at least one cooling.")
    for (const n of [0, 1, 2]) expect(box(`cooling-${n}`).getAttribute("aria-invalid")).toBe("true")
    expect(box("cooling-1").getAttribute("aria-describedby")).toBe("coolings-error cooling-1-hint")
  })

  it("shows a 422 on the coolings under the cooling section", async () => {
    routes["POST /api/studies"] = () => json(422, { detail: [{ loc: ["body", "coolings", "spray_nozzle", "end_spray"], msg: "Value error, bad spray", type: "value_error" }] })
    await mount()
    await submit()
    expect(document.getElementById("coolings-error")!.textContent).toBe("bad spray")
  })

  it("counts one search per ratio and seed and one rating per finalist and cooling in the estimate", async () => {
    await mount()
    // 3 ratios x 2 seeds = 6 searches of 12 designs at 768 s; 3 ratios x 3 coolings x 5 finalists at 9334 s = 16.5 nights, rounded to 17
    expect(document.body.textContent).toContain("6 runs of up to 12 designs, about 17 nights")
    await click($("cooling-1"))
    await click($("cooling-2"))
    // one cooling: 55296 s + 15 x 9334 s = 6.8 nights
    expect(document.body.textContent).toContain("6 runs of up to 12 designs, about 7 nights")
  })

  it("starts magnetic only for the Bike preset, with an empty cap and Generate disabled until a positive cap", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount({ magnetic: true })
    expect($("magnetic-only").checked).toBe(true)
    expect(document.querySelector('[role="switch"]')!.getAttribute("aria-checked")).toBe("true")
    const cap = $("j-limit")
    expect(cap.value).toBe("")
    expect(cap.labels![0].textContent).toContain("Current-density cap (A/mm², RMS)")
    const gen = button("Generate")
    expect(gen.disabled).toBe(true)
    expect(document.getElementById(gen.getAttribute("aria-describedby")!)!.textContent).toBe("Enter the current-density cap to generate.")
    for (const t of ["0", "-5", "abc"]) {
      await setValue(cap, t)
      expect(button("Generate").disabled).toBe(true)
    }
    await setValue(cap, "12.5")
    expect(button("Generate").disabled).toBe(false)
    expect(button("Generate").hasAttribute("aria-describedby")).toBe(false)
    await submit()
    const body = post()!.body
    expect(body.rate).toBe(false)
    expect(body.goals).toEqual({ single_pulse: true })   // the preset starts single pulse; the server fills the rest
    expect(body.settings.j_limit).toBe(12.5e6)
  })

  it("starts single pulse only for the Bike preset and sends no goals when it is switched off", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount({ magnetic: true })
    expect($("single-pulse").checked).toBe(true)
    expect($("single-pulse").labels![0].textContent).toContain("Single pulse only")
    await setValue($("j-limit"), "20")
    await click($("single-pulse"))
    expect($("single-pulse").checked).toBe(false)
    await submit()
    expect(post()!.body.rate).toBe(false)
    expect(post()!.body.goals ?? null).toBeNull()   // null with rate false: the default goals
  })

  it("hides single pulse only for a rated study", async () => {
    await mount()
    expect($("single-pulse")).toBeNull()
  })

  it("names the finalists, counts no rating in the estimate and goes back to the rated form when switched off", async () => {
    routes["POST /api/studies"] = () => json(201, { study_id: "s1", job_id: "j1" })
    await mount({ magnetic: true })
    expect(button("200 designs per run, seeds 0 and 1, screening, 5 finalists")).toBeDefined()
    // 3 ratios x 2 seeds = 6 searches of 12 designs at 768 s and no rating: 1.6 nights, rounded to 2; a lower bound,
    // since the stack sweep and the coupled solves are not in the stage-1 design time
    expect(document.body.textContent).toContain("6 runs of up to 12 designs, at least about 2 nights")
    await click($("magnetic-only"))
    expect($("j-limit")).toBeNull()
    expect(button("Generate").disabled).toBe(false)
    expect(button("rate top 5")).toBeDefined()
    await submit()
    expect(post()!.body.rate).toBe(true)
    expect(post()!.body.settings).not.toHaveProperty("j_limit")
  })

  it("follows the rate of an imported spec and keeps its cap", async () => {
    await mount({ magnetic: true })
    const file = (body: object) => new File([JSON.stringify(body)], "mine.json", { type: "application/json" })
    const input = document.querySelector('input[type="file"]') as HTMLInputElement
    const pick = async (f: File) => {
      Object.defineProperty(input, "files", { value: [f], configurable: true })
      await act(async () => { input.dispatchEvent(new Event("change", { bubbles: true })) })
      await act(async () => { await new Promise((r) => setTimeout(r, 30)) })
    }
    await pick(file({ ...PRESET.spec, name: "rated one", rate: true }))
    expect($("magnetic-only").checked).toBe(false)
    await pick(file({ ...PRESET.spec, name: "magnetic one", rate: false, settings: { ...PRESET.spec.settings, j_limit: 18e6 } }))
    expect($("magnetic-only").checked).toBe(true)
    expect($("j-limit").value).toBe("18")
  })
})
