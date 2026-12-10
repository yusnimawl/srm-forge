import { describe, expect, it } from "vitest"
import type { Evaluation } from "@/api/types"
import { boostCell, curveSpec, tabState, tempText, tornadoHeading, tornadoSpec, type Rating, type ShareRow } from "./thermal"

const ev = (o: object) => o as Evaluation
const sp = (rpm: number) => ({ rpm, nominal_continuous_nm: 10, nominal_peak_nm: 20, rated_continuous_nm: 8, rated_peak_nm: 18 })

describe("tabState", () => {
  it("names the four shapes", () => {
    expect(tabState(ev({}))).toBe("unrated")
    expect(tabState(ev({ thermal_check: { holds: false } }))).toBe("check-only")
    expect(tabState(ev({ rating: { shares: [] } }))).toBe("summary-only")
    expect(tabState(ev({ rating: { shares: [], stress: {} } }))).toBe("full")   // a rating with no shares is still R5d
    expect(tabState(ev({ rating: { shares: [{}], stress: {} }, thermal_check: {} }))).toBe("full")
  })
})

describe("curveSpec", () => {
  it("draws the band and dashed requirement", () => {
    const d = curveSpec({ speeds: [sp(1000), sp(2000)] } as unknown as Rating, {
      speeds: [{ rpm: 1000, need_continuous_nm: 5, need_peak_nm: null }, { rpm: 2000, need_continuous_nm: 6, need_peak_nm: null }],
    } as never) as { name: string; fill?: string; line?: { dash?: string } }[]
    expect(d.filter((t) => t.fill === "tonexty")).toHaveLength(2)
    expect(d.find((t) => t.name === "Required continuous")?.line?.dash).toBe("dash")
    expect(d.some((t) => t.name === "Required peak")).toBe(false)
  })
})

describe("tornadoSpec", () => {
  it("caps a runaway bar and drops zero rows", () => {
    const rows = [
      { row: "contact", label: "Contact gap", k: 1000, runaway: true },
      { row: "iron", label: "Iron loss band", k: 10, runaway: false },
      { row: "liner", label: "Liner", k: 0, runaway: false },
    ] as ShareRow[]
    const [t] = tornadoSpec(rows) as unknown as { x: number[]; text: string[]; y: string[] }[]
    expect(t.y).toEqual(["Contact gap", "Iron loss band"])
    expect(t.x).toEqual([12, 10])
    expect(t.text[0]).toBe("runaway")
  })
})

describe("tempText", () => {
  it("separates an absent value from a missing steady state", () => {
    expect(tempText(undefined)).toBe("–")
    expect(tempText(null)).toBe("no steady state")
    expect(tempText(Number.NaN)).toBe("no steady state")
    expect(tempText(120)).toContain("120")
  })
})

describe("curveSpec worst case", () => {
  const w = (rpm: number) => ({ ...sp(rpm), worst_continuous_nm: 6, worst_peak_nm: 14 })
  it("adds two dash-dot lines only when the values exist", () => {
    const names = (rows: object[]) => (curveSpec({ speeds: rows } as unknown as Rating, null) as { name: string; line?: { dash?: string } }[])
    expect(names([w(1000), w(2000)])).toHaveLength(6)
    expect(names([w(1000)]).find((t) => t.name === "Peak, worst case")?.line?.dash).toBe("dashdot")
    expect(names([sp(1000), sp(2000)])).toHaveLength(4)
  })
})

describe("tornadoHeading", () => {
  it("shows the stack only when the rating carries it", () => {
    expect(tornadoHeading(1000, null)).not.toContain("stack")
    expect(tornadoHeading(1000, 12.3)).toContain("stack")
  })
})

describe("boostCell", () => {
  const r = { boost: [{ rpm: 3000, torque_nm: 40, power_w: 12566, binding: "heat" }] } as unknown as Rating
  it("shows torque, kW and binding, or a dash", () => {
    expect(boostCell(r, 3000)).toContain("12.6")
    expect(boostCell(r, 3000)).toContain("heat")
    expect(boostCell(r, 6000)).toBe("–")
    expect(boostCell({} as Rating, 3000)).toBe("–")
  })
})
