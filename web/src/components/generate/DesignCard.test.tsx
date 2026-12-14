// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { describe, expect, it } from "vitest"
import { DesignCard } from "./DesignCard"
import { GOAL_LINE, OLD_LINE, RATED_LINE, cleanup, nameOf, render } from "./testKit"

cleanup()
const card = (line: typeof OLD_LINE) =>
  render(<QueryClientProvider client={new QueryClient()}><DesignCard studyId="s1" line={line} selected={false} onSelect={() => {}} onOpen={() => {}} /></QueryClientProvider>)

describe("DesignCard", () => {
  it("shows dashes and unrated for an old line", () => {
    const host = card(OLD_LINE)
    expect(host.textContent!.split("–").length - 1).toBeGreaterThanOrEqual(3)
    expect(host.textContent).toContain("unrated")
    expect(nameOf(host.querySelector('[role="checkbox"]')!)).toBe("Compare 8/6, ratio 8, jacket, seed 0")
  })
  it("shows rated numbers, binding and feasibility in words", () => {
    const host = card(RATED_LINE)
    expect(host.textContent).toContain("0.91/1.58")
    expect(host.textContent).toContain("binds: power")
    expect(host.textContent).toContain("Feasible")
    expect(host.querySelector("img")!.getAttribute("alt")).toBe("8/6 lamination")
    expect(host.querySelector("h3 button")!.textContent).toBe("8/6, ratio 12, jacket, seed 1")
  })
  it("shows the boost line and the spray-only note only when present", () => {
    expect(card(RATED_LINE).textContent).not.toContain("Boost")
    const host = card({ ...RATED_LINE, boost_kw_per_kg: 2.1, boost_min_kw: 41.2, boost_meets: true, boost_binding: "heat", cooling_note: "spray-only: x" })
    expect(host.textContent).toContain("Boost: 41.2 kW")
    expect(host.textContent).toContain("spray-only: x")
  })
  it("shows the goals and the magnetic-only chip in place of a rated value", () => {
    const text = card(GOAL_LINE).textContent!
    for (const t of ["Torque at base", "205 N·m", "Power at top", "30.1 kW", "41.2 %", "Coupling change", "-2.75 %", "Magnetic only · not heat rated"]) expect(text).toContain(t)
    expect(text).not.toContain("Rated kW/kg")
    expect(text).not.toContain("unrated")
  })
  it("keeps the rated value on a rated line with goal values", () => {
    const text = card({ ...GOAL_LINE, magnetic_only: false, rated_continuous_kw_per_kg: 0.91, rated_peak_kw_per_kg: 1.58 }).textContent!
    expect(text).toContain("Torque at base")
    expect(text).toContain("0.91/1.58")
    expect(text).not.toContain("Magnetic only")
  })
  it("looks as before for a line without goal fields", () => {
    const labels = Array.from(card(RATED_LINE).querySelectorAll("dt")).map((d) => d.textContent)
    expect(labels).toEqual(["OD×stack", "Mass", "Torque", "Power", "Ripple", "Rated kW/kg"])
  })
  it("keeps entry motion opt-in", () => {
    const li = card(RATED_LINE).querySelector("li")!
    const cls = `${li.className} ${li.firstElementChild!.className}`
    expect(cls).toContain("motion-safe:")
    expect(cls).not.toMatch(/(^|[\s"])(animate-|transition)/)
  })
})
