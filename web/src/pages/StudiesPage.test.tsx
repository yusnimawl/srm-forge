// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { act } from "react"
import { MemoryRouter } from "react-router"
import { afterEach, describe, expect, it, vi } from "vitest"
import { cleanup, render } from "@/components/generate/testKit"
import { StudiesPage } from "./StudiesPage"

cleanup()
afterEach(() => vi.unstubAllGlobals())
const STUDIES = [
  { id: "s1", name: "bike one", origin: "run", created: "2026-12-07T10:00:00", status: "done", job_id: "j", designs: 7, feasible: 3, rated: 1 },
  { id: "s2", name: "bike two", origin: "import", created: "2026-12-06T10:00:00", status: "done", job_id: null, designs: 2, feasible: 2, rated: 0 },
]
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 20)) })

describe("StudiesPage", () => {
  it("has a caption, named Delete buttons and a confirm dialog that starts on Cancel", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify(STUDIES), { status: 200, headers: { "Content-Type": "application/json" } }))))
    const host = render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><StudiesPage /></MemoryRouter></QueryClientProvider>)
    await flush()
    expect(host.querySelector("caption")!.textContent).toBe("Studies")
    const del = Array.from(host.querySelectorAll("button")).filter((b) => b.textContent!.startsWith("Delete"))
    expect(del.map((b) => b.textContent)).toEqual(expect.arrayContaining([expect.stringContaining("bike one"), expect.stringContaining("bike two")]))
    await act(async () => { del[0].click() })
    await flush()
    const dialog = document.querySelector('[role="alertdialog"]')!
    expect(dialog).not.toBeNull()
    expect(document.activeElement!.textContent).toBe("Cancel")
    expect(dialog.contains(document.activeElement)).toBe(true)
  })
})
