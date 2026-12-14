// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router"
import { describe, expect, it } from "vitest"
import { DesignSheet } from "./DesignSheet"
import { CompareTable } from "./CompareTable"
import { GOAL_LINE, RATED_LINE, cleanup, render } from "./testKit"

cleanup()
describe("sheet and compare", () => {
  it("the sheet holds both exports; the compare table holds none", () => {
    render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><DesignSheet studyId="s1" hasSpec line={RATED_LINE} open onOpenChange={() => {}} /></MemoryRouter></QueryClientProvider>)
    const text = Array.from(document.querySelectorAll("button")).map((b) => b.textContent)
    expect(text).toContain("Export setup")
    expect(text).toContain("Export DXF")
    expect(text).toContain("Open as case")
  })
  it("the compare table has a caption and column heads", () => {
    const host = render(<CompareTable lines={[RATED_LINE]} />)
    expect(host.querySelector("caption")).not.toBeNull()
    expect(host.querySelectorAll('th[scope="col"]')[1].textContent).toContain("8/6, ratio 12, jacket, seed 1")
    expect(host.querySelector("button")).toBeNull()
  })
  const sheet = (line: typeof RATED_LINE) =>
    render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><DesignSheet studyId="s1" hasSpec line={line} open onOpenChange={() => {}} /></MemoryRouter></QueryClientProvider>)
  it("the sheet shows the goal rows and notes", () => {
    sheet({ ...GOAL_LINE, coupling_unsettled: true, goals_reason: "coupling unsettled", backfilled: true })
    const text = document.body.textContent!
    for (const t of ["Torque at base", "205 N·m", "Ripple at base", "30 % (uncoupled 28 %)", "Ripple at top", "Coupling change at top", "-2.75 %",
      "Coupling passes", "Coupling taken from stack s0, an estimate.", "Coupling did not settle.", "Goal check: coupling unsettled.", "Backfilled",
      "Magnetic only · not heat rated", "Torque, uncoupled"]) expect(text).toContain(t)
    expect(text).not.toContain("Rated continuous")
    expect(text).not.toContain("Heat proxy")
  })
  it("the sheet hides the goal rows for a line without goals", () => {
    sheet(RATED_LINE)
    const old = document.body.textContent!
    for (const t of ["Torque at base", "Coupling", "Ripple at base", "Goal check", "Backfilled", "uncoupled"]) expect(old).not.toContain(t)
    expect(old).toContain("Rated continuous")
  })
  it("the compare table adds goal rows when a design has them, with dashes for the others", () => {
    const host = render(<CompareTable lines={[RATED_LINE, { ...GOAL_LINE, coupling_unsettled: true }]} />)
    const rows = Array.from(host.querySelectorAll('th[scope="row"]')).map((t) => t.textContent)
    expect(rows).toEqual(expect.arrayContaining(["Torque at base", "Power at top", "Ripple at base", "Ripple at top", "Coupling change at base", "Coupling change at top", "Coupling passes", "Notes"]))
    const at = (label: string) => Array.from(host.querySelectorAll("tr")).find((r) => r.querySelector("th")?.textContent === label)!
    expect(Array.from(at("Ripple at top").querySelectorAll("td")).map((c) => c.textContent)).toEqual(["–", "41.2 % (uncoupled 40 %)"])
    expect(at("Notes").textContent).toContain("Coupling did not settle.")
    expect(Array.from(at("Rated kW/kg").querySelectorAll("td")).map((c) => c.textContent)).toEqual(["0.91/1.58", "not heat rated"])
    const plain = Array.from(render(<CompareTable lines={[RATED_LINE]} />).querySelectorAll('th[scope="row"]')).map((t) => t.textContent)
    expect(plain).toEqual(["OD×stack", "Mass", "Torque", "Power", "Ripple", "Rated kW/kg", "Binding"])
  })
})
