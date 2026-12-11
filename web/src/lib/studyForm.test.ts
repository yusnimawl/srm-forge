// @vitest-environment node
import { readFileSync } from "node:fs"
import { describe, expect, it } from "vitest"
import { bikeToStudy, coolingText, formToSpec, specToForm } from "@/lib/studyForm"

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
