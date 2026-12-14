// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router"
import { act } from "react"
import { describe, expect, it, vi } from "vitest"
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
  it("shows no rating count for a magnetic-only study", () => {
    const j = job("running", { designs_done: 2, designs_total: 9, rated_done: 0, rated_total: 0 })
    const host = render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><ProgressStrip job={j} studyId="s1" studyName="bike" magnetic /></MemoryRouter></QueryClientProvider>)
    expect(host.textContent).toContain("designs 2/9")
    expect(host.textContent).not.toContain("rated")
  })
  it("offers resume for an interrupted study", () => {
    const labels = Array.from(strip(job("interrupted", null)).querySelectorAll("button")).map((b) => b.textContent)
    expect(labels).toContain("Resume")
  })
  it("says why on a run_hash conflict and offers a copy", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ detail: "run_hash differs: spec changed" }), { status: 409, headers: { "Content-Type": "application/json" } }))))
    const host = render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><ProgressStrip job={job("failed", null)} studyId="s1" studyName="bike" spec={{ name: "bike" } as never} /></MemoryRouter></QueryClientProvider>)
    await act(async () => { Array.from(host.querySelectorAll("button")).find((b) => b.textContent === "Resume")!.click() })
    await act(async () => { await new Promise((r) => setTimeout(r, 20)) })
    expect(host.textContent).toContain("spec or the program version changed")
    expect(Array.from(host.querySelectorAll("button")).map((b) => b.textContent)).toContain("Copy as new study")
    vi.unstubAllGlobals()
  })
})
