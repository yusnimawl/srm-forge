// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act } from "react"
import { MemoryRouter, Route, Routes } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"
import type { Line } from "@/lib/study"

type P = { data: Record<string, unknown>[]; layout: { yaxis?: { title?: { text?: string } } } }
const seen: P[] = []
vi.mock("@/components/PlotlyPlot", () => ({
  Plot: (p: P) => { seen.push(p); return <div data-testid="plot" /> },
  useColors: () => ({}),
  plotTheme: () => ({}),
}))

import { GOAL_LINE, RATED_LINE, cleanup, render } from "@/components/generate/testKit"
import { StudyPage } from "./StudyPage"

cleanup()
class FakeEventSource {
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  addEventListener() {}
  close() {}
}
const calls: { url: string; method: string }[] = []
const json = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }))
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 30)) })
const NOTE = "magnetic only: no thermal rating; the finalists are spread over the Pareto front of the four goals and are not rated, so no winner"
const study = (o: object) => ({
  id: "s1", name: "bike", origin: "run", created: "2026-12-14T10:00:00", status: "done", job_id: "j1", job: null, designs: 1, feasible: 1,
  rated: 0, report: "", winners: [], spec: { name: "bike", rate: true }, backfill_job: null, ...o,
})

async function mount(s: object, lines: Line[]) {
  vi.stubGlobal("EventSource", FakeEventSource)
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    calls.push({ url, method: init?.method ?? "GET" })
    if (url === "/api/studies/s1") return json(s)
    if (url === "/api/studies/s1/designs") return json(lines)
    if (url === "/api/studies/s1/backfill") return json({ study_id: "s1", job_id: "j2" })
    return json({})
  })
  seen.length = 0
  const host = render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/studies/s1"]}><Routes><Route path="/studies/:id" element={<StudyPage />} /></Routes></MemoryRouter>
    </QueryClientProvider>,
  )
  await flush()
  return host
}
const button = (host: HTMLElement, text: string) => Array.from(host.querySelectorAll("button")).find((b) => b.textContent === text)

afterEach(() => { vi.unstubAllGlobals(); calls.length = 0 })

describe("StudyPage", () => {
  it("shows the magnetic-only note, no rated filter and the goal axes", async () => {
    const host = await mount(study({ spec: { name: "bike", rate: false }, winners: [{ ratio: 12, cooling: "jacket", winner: null, finalists: [], pending: false, notes: [NOTE] }] }), [GOAL_LINE])
    expect(host.querySelector('[role="note"]')!.textContent).toBe(NOTE.charAt(0).toUpperCase() + NOTE.slice(1))
    expect(host.textContent).not.toContain("Rated only")
    expect(seen.at(-1)!.layout.yaxis!.title!.text).toBe("Torque at base (N·m)")
    expect(button(host, "Add goal values")).toBeUndefined()
  })
  it("keeps the classic axes and no note for a rated study, and offers to add goal values to its old lines", async () => {
    const host = await mount(study({}), [RATED_LINE])
    expect(host.querySelector('[role="note"]')).toBeNull()
    expect(host.textContent).toContain("Rated only")
    expect(seen.at(-1)!.layout.yaxis!.title!.text).toBe("Torque (N·m)")
    const add = button(host, "Add goal values")!
    expect(add.disabled).toBe(false)
    await act(async () => { add.click() })
    await flush()
    expect(calls.some((c) => c.url === "/api/studies/s1/backfill" && c.method === "POST")).toBe(true)
  })
  it("disables the backfill while it runs and shows its state", async () => {
    const job = { id: "j2", kind: "study_backfill", status: "running", active: true, resumable: false, created: "2026-12-14T11:00:00", lane: "study", queue_position: null, progress: { points_done: 3, points_total: 10 } }
    const host = await mount(study({ backfill_job: job }), [RATED_LINE])
    expect(button(host, "Add goal values")!.disabled).toBe(true)
    expect(host.textContent).toContain("Adding goal values: 3 of 10 lines")
    expect(host.textContent).toContain("running")
  })
  it("offers no backfill before the run is done or without a spec", async () => {
    expect(button(await mount(study({ status: "running" }), [RATED_LINE]), "Add goal values")).toBeUndefined()
    expect(button(await mount(study({ spec: null }), [RATED_LINE]), "Add goal values")).toBeUndefined()
  })
})
