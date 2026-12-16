// @vitest-environment node
import { readFileSync } from "node:fs"
import { describe, expect, it } from "vitest"
import { bikeToStudy, capReady, checkForm, coolingText, formToSpec, specToForm } from "@/lib/studyForm"

// The bike search spec the full search runs (ratios, seeds and coolings as committed).
const BIKE = JSON.parse(readFileSync(new URL("../../../examples/bike_search.json", import.meta.url), "utf8")) as Record<string, unknown>

describe("study form coolings", () => {
  it("keeps every cooling of the full bike spec, with its setup and order, through the form unchanged", () => {
    const spec = bikeToStudy(BIKE, "full")
    const v = specToForm(spec, 1.232)
    expect(v.coolings).toEqual(["jacket", "spray_nozzle", "spray_shaft"])
    const out = formToSpec(v, spec, 1.232)
    expect(out.coolings).toEqual(BIKE.coolings)
    expect(Object.keys(out.coolings)).toEqual(Object.keys(BIKE.coolings as object))
    expect(out.speed?.ratios).toEqual(BIKE.ratios)
  })

  it("drops only the unticked coolings", () => {
    const spec = bikeToStudy(BIKE, "full")
    const out = formToSpec({ ...specToForm(spec, 1.232), coolings: ["spray_shaft", "jacket"] }, spec, 1.232)
    expect(Object.keys(out.coolings)).toEqual(["jacket", "spray_shaft"])   // spec order, not tick order
  })

  it("names a cooling from its setup", () => {
    expect(coolingText("jacket", {} as never)).toEqual({ label: "Water jacket", hint: undefined })
    expect(coolingText("s", { jacket: null, end_spray: { inlet_c: 60, flow_m3s: 1e-4, rig: "shaft_spray" } } as never))
      .toEqual({ label: "End spray, shaft rig", hint: "Spray only, no jacket: reads low against the real design." })
    expect(coolingText("both", { end_spray: { inlet_c: 60, flow_m3s: 1e-4, rig: "nozzle_hairpin" } } as never))
      .toEqual({ label: "Water jacket + end spray, nozzle rig", hint: undefined })
    expect(coolingText("bare", { jacket: null } as never)).toEqual({ label: "bare" })
  })
})

describe("magnetic only", () => {
  const spec = bikeToStudy(BIKE, "full")
  it("is off for a rated spec and on for the preset default or a spec with rate false", () => {
    expect(spec.rate).toBe(true)
    expect(specToForm(spec, 1.232).magneticOnly).toBe(false)
    expect(specToForm(spec, 1.232, true).magneticOnly).toBe(true)
    expect(specToForm(bikeToStudy({ ...BIKE, rate: false }, "m"), 1.232).magneticOnly).toBe(true)
  })
  it("has no default cap and reads one from the spec in A/mm²", () => {
    expect(specToForm(spec, 1.232, true).jLimit).toBe("")
    expect(specToForm({ ...spec, settings: { ...spec.settings, j_limit: 20e6 } }, 1.232).jLimit).toBe("20")
  })
  it("sends rate false and the cap in A/m², and leaves a rated spec as it was", () => {
    const v = specToForm(spec, 1.232, true)
    const out = formToSpec({ ...v, jLimit: "15" }, spec, 1.232)
    expect(out.rate).toBe(false)
    expect((out.settings as Record<string, unknown>).j_limit).toBe(15e6)
    expect(out.goals ?? null).toBeNull()
    // a rated spec goes through the form as it came, with only `rate` true added
    const rated = formToSpec(specToForm(spec, 1.232), spec, 1.232)
    expect(rated).toEqual({
      name: "full", requirements: BIKE.requirements, settings: BIKE.settings, coolings: BIKE.coolings, seeds: BIKE.seeds,
      finalists: BIKE.finalists, margin: null, rate: true,
      speed: { wheel_rpm: BIKE.wheel_rpm, base_share: BIKE.base_share, ratios: BIKE.ratios },
    })
    expect(rated.settings).not.toHaveProperty("j_limit")
    expect(rated).not.toHaveProperty("goals")
  })
  it("drops the goals of a magnetic-only base when the switch is turned off, and keeps them otherwise", () => {
    const goals = { stacks: 3, couple: "all", max_passes: 4, n_angles: 60 } as NonNullable<typeof spec.goals>
    const magnetic = { ...spec, rate: false, goals, settings: { ...spec.settings, j_limit: 20e6 } }
    const off = formToSpec({ ...specToForm(magnetic, 1.232), magneticOnly: false }, magnetic, 1.232)
    expect(off.rate).toBe(true)
    expect(off).not.toHaveProperty("goals")
    const on = formToSpec(specToForm(magnetic, 1.232), magnetic, 1.232)
    expect(on.rate).toBe(false)
    expect(on.goals).toEqual(goals)
    // a rated base keeps the goals it was given
    expect(formToSpec(specToForm({ ...spec, goals }, 1.232), { ...spec, goals }, 1.232).goals).toEqual(goals)
  })
  it("needs a positive cap only when on", () => {
    const v = specToForm(spec, 1.232, true)
    expect(capReady(v)).toBe(false)
    expect(checkForm(v).jLimit).toBe("Enter a positive number.")
    expect(capReady({ ...v, jLimit: "0" })).toBe(false)
    expect(capReady({ ...v, jLimit: "20" })).toBe(true)
    expect(capReady({ ...v, magneticOnly: false })).toBe(true)
    expect(checkForm({ ...v, magneticOnly: false }).jLimit).toBeUndefined()
  })
})

describe("single pulse only", () => {
  const spec = bikeToStudy(BIKE, "full")
  const magnetic = (v: ReturnType<typeof specToForm>) => ({ ...v, magneticOnly: true, jLimit: "15" })
  it("is on with the preset default or a spec whose goals ask for it", () => {
    expect(BIKE.single_pulse).toBe(true)   // the bike spec's default for the switch
    expect(specToForm(spec, 1.232).singlePulse).toBe(false)
    expect(specToForm(spec, 1.232, true, true).singlePulse).toBe(true)
    const goals = { stacks: 5, couple: "pareto", max_passes: 4, n_angles: 60, single_pulse: true } as NonNullable<typeof spec.goals>
    expect(specToForm({ ...spec, rate: false, goals }, 1.232).singlePulse).toBe(true)
  })
  it("sends goals.single_pulse with magnetic only and leaves the goals as they were without it", () => {
    const v = specToForm(spec, 1.232, true, true)
    const on = formToSpec(magnetic(v), spec, 1.232)
    expect(on.rate).toBe(false)
    expect(on.goals).toEqual({ single_pulse: true })   // the server fills the other goal settings
    const off = formToSpec(magnetic({ ...v, singlePulse: false }), spec, 1.232)
    expect(off).not.toHaveProperty("goals")
    // a rated study never carries it, even from a base that asked for it
    const goals = { stacks: 3, couple: "all", max_passes: 4, n_angles: 60, single_pulse: true } as NonNullable<typeof spec.goals>
    const rated = formToSpec({ ...v, magneticOnly: false }, { ...spec, goals }, 1.232)
    expect(rated.rate).toBe(true)
    expect(rated.goals).toEqual({ stacks: 3, couple: "all", max_passes: 4, n_angles: 60 })
    expect(formToSpec(magnetic(v), { ...spec, goals: { ...goals, single_pulse: false } }, 1.232).goals)
      .toEqual({ stacks: 3, couple: "all", max_passes: 4, n_angles: 60, single_pulse: true })
  })
})
