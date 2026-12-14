// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest"
import { INFERNO_SCALE } from "@/lib/inferno"
import { NO_RANGES, type Goal, type Line } from "@/lib/study"

type P = { data: Record<string, unknown>[]; layout: Record<string, unknown> }
const seen: P[] = []
vi.mock("@/components/PlotlyPlot", () => ({
  Plot: (p: P) => { seen.push(p); return <div data-testid="plot" /> },
  useColors: () => ({}),
  plotTheme: () => ({}),
}))

import { GalleryPlots, NOTE, familyPath, goalsWithValues, type Ranges } from "./GalleryPlots"
import { OLD_LINE, RATED_LINE, cleanup, render } from "./testKit"

cleanup()
const lines = [RATED_LINE, { ...OLD_LINE, n: 2, key: "k2", feasible: false, torque_nm: 100 } as Line, { ...OLD_LINE, n: 3, key: "k3", pole_set: "6/4" } as Line]
let ranges: Ranges = NO_RANGES
const plots = (mode: "scatter" | "parallel", ls: Line[] = lines, y: Goal = "torque", colour: Goal = "power") => {
  seen.length = 0
  return render(<GalleryPlots lines={ls} ranges={ranges} x="mass" y={y} colour={colour} mode={mode} selected={new Set()} onBrush={() => {}} onPick={() => {}} />)
}
const goal = (o: Partial<Line>) => ({ ...RATED_LINE, kind: "design", magnetic_only: true, torque_base_nm: 200, power_top_w: 30000, ripple: 0.3, ...o }) as Line
// the solved stack (index 0) is not the shortest of its sweep, so stack order is by length, not by index
const swept = [
  goal({ n: 1, key: "a-s2", cross_section: "a", stack_index: 2, stack_m: 0.09, mass_kg: 14, torque_base_nm: 240 }),
  goal({ n: 2, key: "a-s0", cross_section: "a", stack_index: 0, stack_m: 0.07, mass_kg: 10, torque_base_nm: 180 }),
  goal({ n: 3, key: "a-s1", cross_section: "a", stack_index: 1, stack_m: 0.08, mass_kg: 12, torque_base_nm: 210 }),
  goal({ n: 4, key: "b-s0", cross_section: "b", stack_index: 0, stack_m: 0.06, mass_kg: 9, torque_base_nm: 150 }),
  goal({ n: 5, key: "b-s1", cross_section: "b", stack_index: 1, stack_m: 0.07, mass_kg: 11, torque_base_nm: 170, ripple: 0.25 }),
]

describe("GalleryPlots", () => {
  it("draws infeasible designs open on the inferno scale, with no transition", () => {
    const host = plots("scatter")
    const traces = seen.at(-1)!.data as { marker: { symbol: string; colorscale?: unknown } }[]
    expect(traces.some((t) => t.marker.symbol.endsWith("-open"))).toBe(true)
    expect(traces.some((t) => t.marker.colorscale === INFERNO_SCALE)).toBe(true)
    expect(seen.every((p) => !("transition" in p.layout))).toBe(true)
    expect(host.textContent).toContain(NOTE)
    const cap = host.querySelector("figcaption")!.textContent!
    expect(cap).toContain("Mass")
    expect(cap).toContain("torque")
  })
  it("leaves out a parallel axis with no values", () => {
    plots("parallel")
    const dims = (seen.at(-1)!.data[0] as { dimensions: { label: string }[] }).dimensions.map((d) => d.label)
    expect(dims).not.toContain("Ripple")
    expect(dims).toContain("Mass")
  })
  it("draws a filter range as the axis brush, in display units", () => {
    ranges = { ...NO_RANGES, mass: [10, 20], power: [1000, Infinity] }
    plots("parallel")
    const dims = (seen.at(-1)!.data[0] as { dimensions: { label: string; constraintrange?: number[]; values: number[] }[] }).dimensions
    expect(dims.find((d) => d.label === "Mass")!.constraintrange).toEqual([10, 20])
    expect(dims.find((d) => d.label === "Torque")!.constraintrange).toBeUndefined()
    const power = dims.find((d) => d.label === "Power")!
    expect(power.constraintrange).toEqual([1, Math.max(...power.values)])
    ranges = NO_RANGES
  })
  it("joins the stacks of one cross-section in stack order, one family after another", () => {
    const path = familyPath(swept, "mass", "torque_base")
    expect(path.x).toEqual([10, 12, 14, null, 9, 11, null])
    expect(path.y).toEqual([180, 210, 240, null, 150, 170, null])
    expect(familyPath(swept, "mass", "torque_base").families).toBe(2)
    expect(familyPath([swept[0], swept[3]], "mass", "torque_base").x).toEqual([])
  })
  it("sorts a family by stack length and needs two distinct stacks", () => {
    const fam = [
      goal({ n: 1, key: "c-s0", cross_section: "c", stack_index: 0, stack_m: 0.08, mass_kg: 12 }),
      goal({ n: 2, key: "c-s1", cross_section: "c", stack_index: 1, stack_m: 0.06, mass_kg: 9 }),
    ]
    expect(familyPath(fam, "mass", "torque_base").x).toEqual([9, 12, null])
    // a design and its rated line at one stack are no sweep
    const one = [goal({ n: 1, key: "d", cross_section: "d", stack_m: 0.07 }), goal({ n: 2, key: "d", kind: "rated", cross_section: "d", stack_m: 0.07 })]
    expect(familyPath(one, "mass", "torque_base")).toEqual({ x: [], y: [], families: 0 })
  })
  it("keeps the lines of each cooling, ratio and seed apart, though derived coolings share the cross-section", () => {
    const spray = swept.slice(0, 3).map((l) => ({ ...l, key: `${l.key}-spray`, cooling: "spray_nozzle", mass_kg: (l.mass_kg as number) + 0.5 }))
    const path = familyPath([...swept.slice(0, 3), ...spray], "mass", "torque_base")
    expect(path.families).toBe(2)
    expect(path.x).toEqual([10, 12, 14, null, 10.5, 12.5, 14.5, null])
  })
  it("marks the envelope torque as uncoupled on the axis of a goal study", () => {
    plots("scatter", swept, "torque", "power_top")
    expect((seen.at(-1)!.layout.yaxis as { title: { text: string } }).title.text).toBe("Torque, uncoupled (N·m)")
    plots("scatter", lines, "torque")
    expect((seen.at(-1)!.layout.yaxis as { title: { text: string } }).title.text).toBe("Torque (N·m)")
  })
  it("draws no sweep legend or caption when no family has two stacks", () => {
    const host = plots("scatter", [swept[0], swept[3]], "torque_base", "power_top")
    expect(seen.at(-1)!.data.some((t) => t.name === "Stack sweep")).toBe(false)
    expect(host.querySelector("figcaption")!.textContent).not.toContain("Lines join")
  })
  it("draws the swept families on the goal axes and says so", () => {
    const host = plots("scatter", swept, "torque_base", "power_top")
    const line = seen.at(-1)!.data.find((t) => t.mode === "lines") as { x: unknown[]; name: string; line: { color: unknown } }
    expect(line.name).toBe("Stack sweep")
    expect(line.x).toEqual([10, 12, 14, null, 9, 11, null])
    const cap = host.querySelector("figcaption")!.textContent!
    expect(cap).toContain("Mass against torque at base, colour shows power at top")
    expect(cap).toContain("Lines join the stacks of one cross-section.")
  })
  it("draws no family line for a rated study without goals", () => {
    const host = plots("scatter")
    expect(seen.at(-1)!.data.some((t) => t.mode === "lines")).toBe(false)
    expect(host.querySelector("figcaption")!.textContent).not.toContain("Lines join")
  })
  it("uses the four goals as parallel axes, ripple in percent", () => {
    expect(goalsWithValues(swept)).toEqual(["mass", "torque_base", "power_top", "ripple"])
    expect(goalsWithValues(lines)).toEqual(["mass", "torque", "power"])
    plots("parallel", swept, "torque_base", "power_top")
    const dims = (seen.at(-1)!.data[0] as { dimensions: { label: string; values: number[] }[] }).dimensions
    expect(dims.map((d) => d.label)).toEqual(["Mass", "Torque at base", "Power at top", "Ripple"])
    expect(dims[2].values[0]).toBe(30)
    expect(dims[3].values).toContain(25)
  })
})
