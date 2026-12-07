// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router"
import { describe, expect, it } from "vitest"
import type { JobOut } from "@/api/client"
import { ProgressStrip } from "./ProgressStrip"
import { cleanup, nameOf, render } from "./testKit"

cleanup()
const job = (status: string, progress: object | null): JobOut =>
  ({ id: "j1", kind: "study", status, active: status === "running", resumable: status === "interrupted", created: "2026-12-07T10:00:00", lane: "main", queue_position: null, progress }) as JobOut
const strip = (j: JobOut) =>
  render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><ProgressStrip job={j} studyId="s1" studyName="bike" /></MemoryRouter></QueryClientProvider>)

describe("ProgressStrip", () => {
  it("shows run key, counts and ETA", () => {
    const host = strip(job("running", { run_key: { ratio: 12, cooling: "jacket", seed: 1 }, designs_done: 7, designs_total: 12, rated_done: 0, rated_total: 5, eta_s: 11400 }))
    expect(host.textContent).toContain("ratio 12 · jacket · seed 1")
    expect(host.textContent).toContain("7/12")
    expect(host.textContent).toContain("about 3 h 10 min")
    expect(nameOf(host.querySelector('[role="progressbar"]')!)).toBe("Designs done")
  })
  it("offers resume for an interrupted study", () => {
    const labels = Array.from(strip(job("interrupted", null)).querySelectorAll("button")).map((b) => b.textContent)
    expect(labels).toContain("Resume")
  })
})
