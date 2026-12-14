import { describe, expect, it, test } from "vitest"
import { GOAL_ROWS, MAGNETIC_CHIP, NO_RANGES, applyFilters, backfillable, couplingChange, goalLabel, goalNotes, goalRows, hasGoals, needsGoals, bindingText, boostText, cardNumbers, estimateText, latestByKey, marginWarning, openEach, openSummary, sortLines, updateCount, type Filters, type Line } from "./study"

const L = (o: Partial<Line>): Line => ({ n: 1, key: "k", ...o }) as Line
const NONE: Filters = { feasible: false, rated: false, poleSet: "all", ratio: "all", ranges: NO_RANGES }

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
  expect(estimateText(72, 12, 768, 0, 9334, true)).toMatch(/^72 runs of up to 12 designs, at least about \d+ nights?$/)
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

test("updateCount compares by key and content, so a reload of the same lines counts nothing", () => {
  const held = [L({ n: 1, key: "a", kind: "design" }), L({ n: 2, key: "b", kind: "design" })]
  const reloaded = held.map((l) => ({ ...l }))
  expect(updateCount(held, reloaded)).toBe(0)
  expect(updateCount(held, [{ ...held[0], torque_base_nm: 200, backfilled: true }, { ...held[1] }])).toBe(1)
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

describe("stage-2 goals", () => {
  const G = L({
    kind: "design", torque_nm: 210, power_w: 31000, torque_base_nm: 205.4, power_top_w: 30120, ripple: 0.412, ripple_base: 0.3,
    ripple_top: 0.412, ripple_uncoupled_base: 0.28, ripple_uncoupled_top: 0.4, coupling_rel_base: -0.013, coupling_rel_top: -0.0275,
    coupling_passes: 2, coupling_from: "own", stack_index: 0, magnetic_only: true,
  })
  test("a line without goal fields keeps its old card numbers", () => {
    const old = L({ torque_nm: 216, power_w: 33000 })
    expect(hasGoals(old)).toBe(false)
    const n = cardNumbers(old)
    expect([n.ripple, n.torque_base_nm, n.power_top_kw, n.coupling]).toEqual(["–", "–", "–", "–"])
    expect(goalRows(old)).toEqual([])
    expect(goalNotes(old)).toEqual([])
  })
  test("card numbers of a goal line, ripple and coupling in percent", () => {
    const n = cardNumbers(G)
    expect(hasGoals(G)).toBe(true)
    expect([n.torque_base_nm, n.power_top_kw, n.ripple, n.coupling]).toEqual(["205", "30.1", "41.2 %", "-2.75 %"])
    expect(n.rated).toBe("not heat rated")
    expect(MAGNETIC_CHIP).toBe("Magnetic only · not heat rated")
  })
  test("the coupling change is the larger magnitude, with its sign", () => {
    expect(couplingChange(L({ coupling_rel_base: 0.02, coupling_rel_top: -0.01 }))).toBe(0.02)
    expect(couplingChange(L({ coupling_rel_top: -0.03 }))).toBe(-0.03)
    expect(couplingChange(L({}))).toBeNull()
    expect(cardNumbers(L({ ripple: 0.1, coupling_rel_base: 0.012 })).coupling).toBe("+1.2 %")
  })
  test("goal rows show coupled and uncoupled ripple and leave out what is absent", () => {
    expect(goalRows(G)).toEqual([
      ["Torque at base", "205 N·m"], ["Power at top", "30.1 kW"], ["Ripple at base", "30 % (uncoupled 28 %)"],
      ["Ripple at top", "41.2 % (uncoupled 40 %)"], ["Coupling change at base", "-1.3 %"], ["Coupling change at top", "-2.75 %"],
      ["Coupling passes", "2"],
    ])
    expect(goalRows(L({ torque_base_nm: 100, ripple_base: 0.2 }))).toEqual([["Torque at base", "100 N·m"], ["Ripple at base", "20 %"]])
    expect(GOAL_ROWS.length).toBe(7)
  })
  test("notes for a carried or unsettled coupling, a goal reason and a backfill", () => {
    expect(goalNotes(G)).toEqual([])
    expect(goalNotes(L({ coupling_from: "s2", coupling_unsettled: true, goals_reason: "coupled torque below the minimum", backfilled: true }))).toEqual([
      "Coupling taken from stack s2, an estimate.", "Coupling did not settle.", "Goal check: coupled torque below the minimum.",
      "Backfilled: goal values added later from the cached maps.",
    ])
  })
  test("a line with goal values but no coupled stroke says its values are uncoupled", () => {
    expect(goalNotes({ ...G, coupling_from: null, coupled_meets: null })).toEqual(["No coupled stroke for this cross-section, so the goal values are uncoupled."])
    expect(goalNotes({ ...G, coupling_from: "" })).toEqual(["No coupled stroke for this cross-section, so the goal values are uncoupled."])
  })
  test("the goal reason is a note only when the binding text does not show it", () => {
    const why = "coupled torque below the minimum"
    expect(goalNotes(L({ feasible: false, binding: why, goals_reason: why }))).toEqual([])
    expect(goalNotes(L({ feasible: false, binding: "rotor_stress", goals_reason: why }))).toEqual([`Goal check: ${why}.`])
  })
  test("only an ok line with a winding and a stack is offered for a backfill", () => {
    const ok = L({ kind: "design", status: "ok", winding: { turns: 20, paths: 1, current_a: 150 }, stack_m: 0.07 })
    expect(backfillable(ok)).toBe(true)
    expect(backfillable({ ...ok, status: "no_winding" })).toBe(false)
    expect(backfillable({ ...ok, winding: null })).toBe(false)
    expect(backfillable({ ...ok, winding: {} })).toBe(false)
    expect(backfillable({ ...ok, stack_m: null })).toBe(false)
    expect(backfillable({ ...ok, backfilled: true })).toBe(false)
  })
  test("the envelope torque and power are marked uncoupled in a goal study", () => {
    expect([goalLabel("torque", true), goalLabel("power", true), goalLabel("torque_base", true)]).toEqual(["Torque, uncoupled", "Power, uncoupled", "Torque at base"])
    expect([goalLabel("torque", false), goalLabel("power", false)]).toEqual(["Torque", "Power"])
  })
  test("a backfill is wanted for old design and rated lines only", () => {
    expect(needsGoals(L({ kind: "design" }))).toBe(true)
    expect(needsGoals(L({ kind: "rated" }))).toBe(true)
    expect(needsGoals(L({ kind: "run" }))).toBe(false)
    expect(needsGoals(L({ kind: "design", stack_index: 0 }))).toBe(false)
    expect(needsGoals(L({ kind: "design", backfilled: true }))).toBe(false)
  })
  test("sorts and filters on the goals in SI", () => {
    const ls = [L({ key: "a", ripple: 0.4 }), L({ key: "b", ripple: 0.2 }), L({ key: "c" })]
    expect(sortLines(ls, "ripple", true).map((l) => l.key)).toEqual(["b", "a", "c"])
    expect(applyFilters(ls, { ...NONE, ranges: { ...NO_RANGES, ripple: [0, 0.3] } }).map((l) => l.key)).toEqual(["b"])
  })
})
