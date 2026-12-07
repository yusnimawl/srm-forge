// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router"
import { describe, expect, it } from "vitest"
import { DesignSheet } from "./DesignSheet"
import { CompareTable } from "./CompareTable"
import { RATED_LINE, cleanup, render } from "./testKit"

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
})
