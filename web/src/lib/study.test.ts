import { describe, expect, it, test } from "vitest"
import { applyFilters, bindingText, boostText, cardNumbers, estimateText, latestByKey, marginWarning, openEach, openSummary, sortLines, updateCount, type Filters, type Line } from "./study"

const L = (o: Partial<Line>): Line => ({ n: 1, key: "k", ...o }) as Line
const NONE: Filters = { feasible: false, rated: false, poleSet: "all", ratio: "all", ranges: { mass: null, torque: null, power: null, ripple: null } }

test("old line shows dashes", () => {
  const n = cardNumbers({ n: 1, key: "8-jacket-0-c1", kind: "design", feasible: true, mass_kg: 19.1 } as Line)
  expect([n.torque_nm, n.power_kw, n.ripple]).toEqual(["–", "–", "–"])
  expect(n.rated).toBe("unrated")
  expect(n.mass_kg).toBe("19.1")
})

test("rated numbers", () => {
  expect(cardNumbers(L({ rated_continuous_kw_per_kg: 0.91, rated_peak_kw_per_kg: 1.58, od_m: 0.2 })).rated).toBe("0.91/1.58")
  expect(cardNumbers(L({ od_m: 0.2 })).od_mm).toBe("200")
})

test("binding text", () => {
  expect(bindingText({ feasible: true, binding: "power" } as Line)).toBe("binds: power")
  expect(bindingText({ feasible: false, binding: "no stroke at 19890 r/min" } as Line)).toBe("no stroke at 19890 r/min")
  expect(bindingText({ feasible: true } as Line)).toBe("–")
})

describe("filters and sort", () => {
  const lines = [
    L({ n: 1, key: "a", feasible: true, pole_set: "8/6", ratio: 8, mass_kg: 20, rated_continuous_kw_per_kg: 0.5, rated_peak_kw_per_kg: 1 }),
    L({ n: 2, key: "b", feasible: false, pole_set: "6/4", ratio: 12, mass_kg: 10 }),
    L({ n: 3, key: "c", feasible: true, pole_set: "8/6", ratio: 12 }),
  ]
  test("feasible only drops infeasible", () => {
    expect(applyFilters(lines, { ...NONE, feasible: true }).map((l) => l.key)).toEqual(["a", "c"])
  })
  test("ratio, pole set and rated", () => {
    expect(applyFilters(lines, { ...NONE, ratio: 12 }).map((l) => l.key)).toEqual(["b", "c"])
    expect(applyFilters(lines, { ...NONE, poleSet: "8/6" }).map((l) => l.key)).toEqual(["a", "c"])
    expect(applyFilters(lines, { ...NONE, rated: true }).map((l) => l.key)).toEqual(["a"])
  })
  test("range drops lines outside or without the value", () => {
    expect(applyFilters(lines, { ...NONE, ranges: { ...NONE.ranges, mass: [15, 25] } }).map((l) => l.key)).toEqual(["a"])
  })
  test("nulls sort last both ways", () => {
    expect(sortLines(lines, "mass", true).map((l) => l.key)).toEqual(["b", "a", "c"])
    expect(sortLines(lines, "mass", false).map((l) => l.key)).toEqual(["a", "b", "c"])
  })
})

test("rated line replaces its design line", () => {
  const d = L({ n: 1, kind: "design" })
  const r = L({ n: 2, kind: "rated" })
  expect(latestByKey([d, r]).map((l) => l.kind)).toEqual(["rated"])
  expect(latestByKey([L({ n: 1, key: "x" }), L({ n: 2, key: "y" })]).length).toBe(2)
})

test("estimate text", () => {
  expect(estimateText(72, 12, 768, 15, 9334)).toMatch(/^72 runs of up to 12 designs, about \d+ nights$/)
  expect(estimateText(72, 12, null, 15, 9334)).toBe("no estimate yet")
})

test("margin warning", () => {
  expect(marginWarning(1.2, 1.232)).toMatch(/1\.232/)
  expect(marginWarning(1.232, 1.232)).toBeNull()
})

describe("openEach", () => {
  test("tries every design and reports the failures", async () => {
    const mk = (key: string) => ({ key, pole_set: "8/6", ratio: 1, cooling: "jacket", seed: 1 }) as Line
    const r = await openEach([mk("a"), mk("b"), mk("c")], async (k) => { if (k === "b") throw new Error("boom") }, (e) => (e as Error).message)
    expect(r).toEqual({ opened: 2, failed: ["8/6, ratio 1, jacket, seed 1: boom"] })
    expect(openSummary(3, r)).toBe("2 of 3 opened; failed: 8/6, ratio 1, jacket, seed 1: boom")
  })
})

test("updateCount counts new and changed cards, not lines", () => {
  const a = L({ n: 1, key: "a", kind: "design" }), b = L({ n: 2, key: "b", kind: "design" })
  const held = [a, b]
  const rated = L({ n: 3, key: "a", kind: "rated" })                       // a re-rated finalist changes card a
  const c = L({ n: 4, key: "c", kind: "design" })                            // a new design
  const late = L({ n: 5, key: "a", kind: "design" })                         // a design line after the rating changes nothing
  expect(updateCount(held, held)).toBe(0)
  expect(updateCount(held, [...held, rated, c, late])).toBe(2)
})

describe("boostText", () => {
  it("is a dash without boost", () => expect(boostText({ n: 1, key: "k" } as Line)).toBe("–"))
  it("reads the spec and the line", () => {
    const l = { n: 1, key: "k", boost_kw_per_kg: 2.1, boost_min_kw: 41.2, boost_meets: true, boost_binding: "heat" } as Line
    const t = boostText(l, { bus_voltage_v: 355, duration_s: 10, power_w: 40000 })
    expect(t).toContain("Boost 10 s at 355 V")
    expect(t).toContain("meets 40 kW")
    expect(t).toContain("✓")
    expect(t).toContain("heat")
    expect(boostText({ ...l, boost_meets: false }, null)).toContain("✗")
  })
})
