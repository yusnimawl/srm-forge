import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act } from "react"
import { createRoot, type Root } from "react-dom/client"
import { MemoryRouter } from "react-router"
import { afterEach, expect, it, vi } from "vitest"
import { SAMPLE, withBikeAt } from "@/components/monitor/monitorSample"
import { ServerPage } from "./ServerPage"

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const roots: Root[] = []
afterEach(() => {
  for (const r of roots.splice(0)) act(() => r.unmount())
  document.body.replaceChildren()
  vi.unstubAllGlobals()
})

async function mount() {
  vi.stubGlobal("fetch", () => Promise.resolve(new Response(JSON.stringify(SAMPLE), { status: 200, headers: { "Content-Type": "application/json" } })))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const host = document.createElement("div")
  document.body.append(host)
  const root = createRoot(host)
  roots.push(root)
  await act(async () => {
    root.render(<QueryClientProvider client={client}><MemoryRouter><ServerPage /></MemoryRouter></QueryClientProvider>)
  })
  await act(async () => { await new Promise((r) => setTimeout(r, 20)) })
  return { host, client }
}
const push = (client: QueryClient, data: unknown) =>
  act(async () => { client.setQueryData(["monitor"], data); await new Promise((r) => setTimeout(r, 20)) })
const status = () => document.querySelector('[role="status"]')!.textContent

it("shows meters with the value text and the same numbers as page text", async () => {
  const { host } = await mount()
  const meters = Array.from(host.querySelectorAll('[role="meter"]'))
  expect(meters.length).toBeGreaterThanOrEqual(4)
  const text = "4.5 GiB of 20.0 GiB soft limit, hard limit 24.0 GiB"
  expect(meters.some((m) => m.getAttribute("aria-valuetext") === text)).toBe(true)
  expect(host.textContent).toContain(text)
  expect(host.querySelectorAll("section h2").length).toBe(4)
})

it("lists the lanes of the own unit and links a study", async () => {
  const { host } = await mount()
  const own = host.querySelector("section")!
  for (const lane of ["main", "quick", "study"]) expect(own.textContent).toContain(lane)
  expect(own.querySelector('a[href="/studies/st1"]')).not.toBeNull()
})

it("speaks a change of verdict only", async () => {
  const { client } = await mount()
  expect(status()).toBe("")
  await push(client, { ...SAMPLE, sampled_at: 105, machine: { ...SAMPLE.machine, load_1m: 9 } })
  expect(status()).toBe("")
  await push(client, withBikeAt(20))
  expect(status()).toBe("bike-full.service: slowed")
})

it("pauses the shown numbers", async () => {
  const { host, client } = await mount()
  const btn = () => Array.from(host.querySelectorAll("button")).find((b) => /updates$/.test(b.textContent ?? ""))!
  expect(btn().textContent).toBe("Pause updates")
  await act(async () => { btn().click() })
  expect(btn().textContent).toBe("Resume updates")
  expect(btn().hasAttribute("aria-pressed")).toBe(false)
  const before = host.textContent
  await push(client, withBikeAt(21))
  expect(host.textContent).toBe(before)
})

it("has no animate- class", async () => {
  const { host } = await mount()
  expect(host.querySelector('[class*="animate-"]')).toBeNull()
})
