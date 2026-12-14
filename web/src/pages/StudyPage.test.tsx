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

// an old line the backfill would try: ok, with a winding and a stack
const OLD = { ...RATED_LINE, status: "ok", winding: { turns: 20, paths: 1, current_a: 150 } } as Line
const bfJob = (o: object) => ({
  id: "j2", kind: "study_backfill", status: "running", active: true, resumable: false, created: "2026-12-14T11:00:00", lane: "study",
  queue_position: null, progress: { points_done: 3, points_total: 10 }, ...o,
})
const designFetches = () => calls.filter((c) => c.url === "/api/studies/s1/designs").length

/** `s` and `lines` may be functions, read on every request, so a test can change what the server answers. */
async function mount(s: object | (() => object), lines: Line[] | (() => Line[])) {
  vi.stubGlobal("EventSource", FakeEventSource)
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    calls.push({ url, method: init?.method ?? "GET" })
    if (url === "/api/studies/s1") return json(typeof s === "function" ? s() : s)
    if (url === "/api/studies/s1/designs") return json(typeof lines === "function" ? lines() : lines)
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

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); calls.length = 0 })

describe("StudyPage", () => {
  it("shows the magnetic-only note, no rated filter and the goal axes", async () => {
    const host = await mount(study({ spec: { name: "bike", rate: false }, winners: [{ ratio: 12, cooling: "jacket", winner: null, finalists: [], pending: false, notes: [NOTE] }] }), [GOAL_LINE])
    expect(host.querySelector('[role="note"]')!.textContent).toBe(NOTE.charAt(0).toUpperCase() + NOTE.slice(1))
    expect(host.textContent).not.toContain("Rated only")
    expect(seen.at(-1)!.layout.yaxis!.title!.text).toBe("Torque at base (N·m)")
    expect(button(host, "Add goal values")).toBeUndefined()
  })
  it("keeps the classic axes and no note for a rated study, and offers to add goal values to its old lines", async () => {
    const host = await mount(study({}), [OLD])
    expect(host.querySelector('[role="note"]')).toBeNull()
    expect(host.textContent).toContain("Rated only")
    expect(seen.at(-1)!.layout.yaxis!.title!.text).toBe("Torque (N·m)")
    const add = button(host, "Add goal values")!
    expect(add.disabled).toBe(false)
    expect(host.textContent).toContain("1 design has no goal values")
    expect(host.textContent).not.toContain("before the goal values existed")
    await act(async () => { add.click() })
    await flush()
    expect(calls.some((c) => c.url === "/api/studies/s1/backfill" && c.method === "POST")).toBe(true)
  })
  it("disables the backfill while it runs, shows its state and cancels it", async () => {
    const host = await mount(study({ backfill_job: bfJob({}) }), [OLD])
    expect(button(host, "Add goal values")!.disabled).toBe(true)
    expect(host.textContent).toContain("Adding goal values: 3 of 10 lines")
    expect(host.textContent).toContain("running")
    await act(async () => { button(host, "Cancel")!.click() })
    await flush()
    expect(calls.some((c) => c.url === "/api/studies/s1/cancel" && c.method === "POST")).toBe(true)
  })
  it("offers no backfill before the run is done or without a spec", async () => {
    expect(button(await mount(study({ status: "running" }), [OLD]), "Add goal values")).toBeUndefined()
    expect(button(await mount(study({ spec: null }), [OLD]), "Add goal values")).toBeUndefined()
  })
  it("offers no backfill for lines the backend skips", async () => {
    for (const l of [{ ...OLD, status: "no_winding" }, { ...OLD, winding: null }, { ...OLD, stack_m: null }] as Line[]) {
      expect(button(await mount(study({}), [l]), "Add goal values")).toBeUndefined()
    }
  })
  it("does not offer again what a done backfill could not fill, and loads the lines once when it is first seen done", async () => {
    const filled = { ...OLD, n: 2, key: "k2", backfilled: true, torque_base_nm: 205.4, power_top_w: 30120, ripple: 0.3 } as Line
    const host = await mount(study({ backfill_job: bfJob({ status: "done", active: false }) }), [OLD, filled])
    expect(button(host, "Add goal values")).toBeUndefined()
    expect(host.textContent).toContain("Goal values added to 1 design. 1 design could not get them")
    expect(designFetches()).toBe(2)
  })
  it("offers the backfill again after a cancelled one, and loads the lines it wrote", async () => {
    const host = await mount(study({ backfill_job: bfJob({ status: "cancelled", active: false }) }), [OLD])
    expect(button(host, "Add goal values")!.disabled).toBe(false)
    expect(designFetches()).toBe(2)
  })
  it("loads the lines again for a second backfill that finished before any poll saw it run", async () => {
    let job = bfJob({ status: "cancelled", active: false })
    const host = await mount(() => study({ backfill_job: job }), [OLD])
    expect(designFetches()).toBe(2)
    job = bfJob({ id: "j3", status: "done", active: false })
    await act(async () => { button(host, "Add goal values")!.click() })
    await flush()
    expect(designFetches()).toBe(3)
  })
  it("loads the lines again when a running backfill is done and shows the new goal values", async () => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] })
    let job = bfJob({})
    let lines: Line[] = [OLD]
    const host = await mount(() => study({ backfill_job: job }), () => lines)
    expect(designFetches()).toBe(1)
    expect(host.textContent).not.toContain("Torque at base")
    job = bfJob({ status: "done", active: false, progress: { points_done: 1, points_total: 1 } })
    lines = [{ ...OLD, backfilled: true, cross_section: "c42", stack_index: 0, torque_base_nm: 205.4, power_top_w: 30120, ripple: 0.3, coupling_from: "own" } as Line]
    await act(async () => { await vi.advanceTimersByTimeAsync(5100) })
    await flush()
    expect(designFetches()).toBe(2)
    expect(host.textContent).toContain("Torque at base")
    expect(host.textContent).toContain("205 N·m")
    expect(host.textContent).toContain("Goal values added to 1 design.")
  })
})
