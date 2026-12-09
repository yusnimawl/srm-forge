import { act } from "react"
import { createRoot, type Root } from "react-dom/client"
import { afterEach } from "vitest"
import type { Line } from "@/lib/study"

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const roots: Root[] = []

export function render(el: React.ReactElement): HTMLElement {
  const container = document.createElement("div")
  document.body.appendChild(container)
  const root = createRoot(container)
  roots.push(root)
  act(() => root.render(el))
  return container
}

export const cleanup = () =>
  afterEach(() => {
    for (const root of roots.splice(0)) act(() => root.unmount())
    document.body.replaceChildren()
  })

/** The accessible name: aria-label, else the text of aria-labelledby, else the text of the element's label. */
export function nameOf(el: Element): string {
  const label = el.getAttribute("aria-label")
  if (label) return label
  const by = el.getAttribute("aria-labelledby")
  if (by) return by.split(" ").map((id) => document.getElementById(id)?.textContent ?? "").join(" ").trim()
  return (el.closest("label") ?? (el.id ? document.querySelector(`label[for="${el.id}"]`) : null))?.textContent?.trim() ?? ""
}

export const OLD_LINE = {
  n: 1, key: "8-jacket-0-c1", kind: "design", pole_set: "8/6", ratio: 8, cooling: "jacket", seed: 0, feasible: true, mass_kg: 12.3,
} as Line

export const RATED_LINE = {
  ...OLD_LINE, key: "12-jacket-1-c42", ratio: 12, seed: 1, kind: "rated", od_m: 0.198, stack_m: 0.074, torque_nm: 216, power_w: 33000,
  rated_continuous_kw_per_kg: 0.91, rated_peak_kw_per_kg: 1.58, binding: "power",
  design: { machine: { n_stator_poles: 8, n_rotor_poles: 6 } },
} as Line
