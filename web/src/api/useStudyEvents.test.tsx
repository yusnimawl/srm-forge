// @vitest-environment jsdom
import { act } from "react"
import { createRoot } from "react-dom/client"
import { afterEach, expect, it, vi } from "vitest"
import { useStudyEvents } from "./useStudyEvents"

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

class FakeEventSource {
  static all: FakeEventSource[] = []
  listeners: Record<string, (e: Event) => void> = {}
  closed = false
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  url: string
  constructor(url: string) { this.url = url; FakeEventSource.all.push(this) }
  addEventListener(n: string, f: (e: Event) => void) { this.listeners[n] = f }
  close() { this.closed = true }
  emit(n: string, data: unknown) { this.listeners[n](new MessageEvent(n, { data: JSON.stringify(data) })) }
}
const last = () => FakeEventSource.all[FakeEventSource.all.length - 1]
const roots: { unmount: () => void }[] = []
let seen: ReturnType<typeof useStudyEvents>

function Probe() { seen = useStudyEvents("s1"); return null }

afterEach(async () => {
  await act(async () => { roots.splice(0).forEach((r) => r.unmount()) })
  FakeEventSource.all = []
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

it("loads the lines, follows from the last one, skips repeats and reopens after an error", async () => {
  vi.stubGlobal("EventSource", FakeEventSource)
  vi.stubGlobal("fetch", () => Promise.resolve(new Response(JSON.stringify([{ n: 1, key: "a" }, { n: 2, key: "b" }]), { status: 200 })))
  const root = createRoot(document.createElement("div"))
  roots.push(root)
  await act(async () => { root.render(<Probe />) })
  expect(last().url).toBe("/api/studies/s1/events?after=2")
  vi.useFakeTimers()
  await act(async () => { last().emit("design", { n: 2, key: "b" }); last().emit("design", { n: 3, key: "c" }) })
  expect(seen.lines.map((l) => l.n)).toEqual([1, 2, 3])
  await act(async () => { last().onerror!() })
  expect(FakeEventSource.all.length).toBe(1)
  await act(async () => { vi.advanceTimersByTime(2000) })
  await act(async () => { await Promise.resolve() })
  expect(last().url).toBe("/api/studies/s1/events?after=3")
  await act(async () => { last().emit("end", { id: "j1", status: "done" }) })
  expect(seen.job?.status).toBe("done")
  expect(last().closed).toBe(true)
})

it("stops reopening once the study is gone", async () => {
  vi.stubGlobal("EventSource", FakeEventSource)
  vi.stubGlobal("fetch", (url: string) =>
    Promise.resolve(url.endsWith("/designs") ? new Response("[]", { status: 200 }) : new Response(JSON.stringify({ detail: "gone" }), { status: 404 })))
  const root = createRoot(document.createElement("div"))
  roots.push(root)
  await act(async () => { root.render(<Probe />) })
  vi.useFakeTimers()
  await act(async () => { last().onerror!() })
  await act(async () => { vi.advanceTimersByTime(2000) })
  await act(async () => { await Promise.resolve(); await Promise.resolve() })
  await act(async () => { vi.advanceTimersByTime(10000) })
  expect(FakeEventSource.all.length).toBe(1)
})

it("opens no stream when it is unmounted while the lookup is in flight", async () => {
  vi.stubGlobal("EventSource", FakeEventSource)
  let release: () => void = () => {}
  vi.stubGlobal("fetch", (url: string) =>
    url.endsWith("/designs")
      ? Promise.resolve(new Response("[]", { status: 200 }))
      : new Promise((res) => { release = () => res(new Response("{}", { status: 200 })) }))
  const root = createRoot(document.createElement("div"))
  await act(async () => { root.render(<Probe />) })
  vi.useFakeTimers()
  await act(async () => { last().onerror!() })
  await act(async () => { vi.advanceTimersByTime(2000) })
  await act(async () => { root.unmount() })
  await act(async () => { release(); await Promise.resolve(); await Promise.resolve() })
  expect(FakeEventSource.all.length).toBe(1)
})

it("reopens after end when asked (a resume) and takes the new job's lines; before end reopen does nothing", async () => {
  vi.stubGlobal("EventSource", FakeEventSource)
  vi.stubGlobal("fetch", () => Promise.resolve(new Response(JSON.stringify([{ n: 1, key: "a" }]), { status: 200 })))
  const root = createRoot(document.createElement("div"))
  roots.push(root)
  await act(async () => { root.render(<Probe />) })
  await act(async () => { seen.reopen() })
  expect(FakeEventSource.all.length).toBe(1)   // still following: no second stream
  await act(async () => { last().emit("design", { n: 2, key: "b" }); last().emit("end", { id: "j1", status: "failed" }) })
  expect(seen.job?.id).toBe("j1")
  await act(async () => { seen.reopen() })
  expect(FakeEventSource.all.length).toBe(2)
  expect(last().url).toBe("/api/studies/s1/events?after=2")
  await act(async () => {
    last().emit("progress", { id: "j2", status: "running", active: true })
    last().emit("design", { n: 3, key: "c" })
  })
  expect(seen.job?.id).toBe("j2")
  expect(seen.lines.map((l) => l.n)).toEqual([1, 2, 3])
})

it("reloads lines rewritten in place and keeps lines streamed after them", async () => {
  vi.stubGlobal("EventSource", FakeEventSource)
  let body = [{ n: 1, key: "a" }, { n: 2, key: "b" }]
  vi.stubGlobal("fetch", () => Promise.resolve(new Response(JSON.stringify(body), { status: 200 })))
  const root = createRoot(document.createElement("div"))
  roots.push(root)
  await act(async () => { root.render(<Probe />) })
  await act(async () => { last().emit("design", { n: 3, key: "c" }) })
  body = [{ n: 1, key: "a", ripple: 0.1 } as never, { n: 2, key: "b" }]
  await act(async () => { seen.reload() })
  await act(async () => { await new Promise((r) => setTimeout(r, 10)) })
  expect(seen.lines.map((l) => l.n)).toEqual([1, 2, 3])
  expect(seen.lines[0].ripple).toBe(0.1)
})
