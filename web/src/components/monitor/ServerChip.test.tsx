import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act } from "react"
import { createRoot, type Root } from "react-dom/client"
import { MemoryRouter } from "react-router"
import { afterEach, expect, it, vi } from "vitest"
import { ServerChip } from "./ServerChip"
import { withBikeAt } from "./monitorSample"

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const roots: Root[] = []
afterEach(() => {
  for (const r of roots.splice(0)) act(() => r.unmount())
  document.body.replaceChildren()
  vi.unstubAllGlobals()
})

it("is one link to /server with the worst state word and a hidden icon", async () => {
  vi.stubGlobal("fetch", () => Promise.resolve(new Response(JSON.stringify(withBikeAt(20)), { status: 200, headers: { "Content-Type": "application/json" } })))
  const host = document.createElement("div")
  document.body.append(host)
  const root = createRoot(host)
  roots.push(root)
  await act(async () => {
    root.render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter><ServerChip /></MemoryRouter>
      </QueryClientProvider>,
    )
  })
  await act(async () => { await new Promise((r) => setTimeout(r, 20)) })
  const links = host.querySelectorAll("a")
  expect(links).toHaveLength(1)
  expect(links[0].getAttribute("href")).toBe("/server")
  expect(links[0].textContent).toBe("Server: slowed")
  expect(links[0].querySelector("svg")?.getAttribute("aria-hidden")).toBe("true")
})
