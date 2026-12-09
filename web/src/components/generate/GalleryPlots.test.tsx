// @vitest-environment jsdom
import { describe, expect, it, vi } from "vitest"
import { INFERNO_SCALE } from "@/lib/inferno"
import type { Line } from "@/lib/study"

type P = { data: Record<string, unknown>[]; layout: Record<string, unknown> }
const seen: P[] = []
vi.mock("@/components/PlotlyPlot", () => ({
  Plot: (p: P) => { seen.push(p); return <div data-testid="plot" /> },
  useColors: () => ({}),
  plotTheme: () => ({}),
}))

import { GalleryPlots, NOTE, type Ranges } from "./GalleryPlots"
import { OLD_LINE, RATED_LINE, cleanup, render } from "./testKit"

cleanup()
const lines = [RATED_LINE, { ...OLD_LINE, n: 2, key: "k2", feasible: false, torque_nm: 100 } as Line, { ...OLD_LINE, n: 3, key: "k3", pole_set: "6/4" } as Line]
let ranges: Ranges = { mass: null, torque: null, power: null, ripple: null }
const plots = (mode: "scatter" | "parallel") => {
  seen.length = 0
  return render(<GalleryPlots lines={lines} ranges={ranges} x="mass" y="torque" colour="power" mode={mode} selected={new Set()} onBrush={() => {}} onPick={() => {}} />)
}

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
    ranges = { mass: [10, 20], torque: null, power: [1000, Infinity], ripple: null }
    plots("parallel")
    const dims = (seen.at(-1)!.data[0] as { dimensions: { label: string; constraintrange?: number[]; values: number[] }[] }).dimensions
    expect(dims.find((d) => d.label === "Mass")!.constraintrange).toEqual([10, 20])
    expect(dims.find((d) => d.label === "Torque")!.constraintrange).toBeUndefined()
    const power = dims.find((d) => d.label === "Power")!
    expect(power.constraintrange).toEqual([1, Math.max(...power.values)])
    ranges = { mass: null, torque: null, power: null, ripple: null }
  })
})
