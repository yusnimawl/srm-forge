import type { CaseSummary, Estimate } from "@/api/types"
import { fromSI } from "./units"

/** Cases shown in the graphs at once; the server enforces the same limit. */
export const MAX_SHOWN = 6

export type CaseStatus = "Draft" | "Evaluated" | "2D-verified" | "Failed"

export type CaseRow = {
  id: string
  label: string
  origin: string
  flag: string | null
  comment: string | null
  poles: string | null
  preset: string | null
  status: CaseStatus
  show_in_graphs: boolean
  torque_ratio: number | null
  power_ratio: number | null
  peak_power_kw: number | null
  mass_kg: number | null
  power_density: number | null
  efficiency_base: number | null
  rated_continuous_kw_per_kg: number | null
  rated_peak_kw_per_kg: number | null
  worst_continuous_kw_per_kg: number | null
  worst_peak_kw_per_kg: number | null
  rated_continuous_kw_per_l: number | null
  rated_peak_kw_per_l: number | null
}

export function caseStatus(c: Pick<CaseSummary, "stale" | "status" | "validated">): CaseStatus {
  if (c.stale) return "Draft"
  if (c.status !== "ok") return "Failed"
  return c.validated ? "2D-verified" : "Evaluated"
}

export function toCaseRows(list: CaseSummary[]): CaseRow[] {
  return list.map((c) => {
    const draft = c.stale
    const n = (v: number | null) => (draft || v == null || !Number.isFinite(v) ? null : v)
    const power = n(c.peak_power_w)
    return {
      id: c.id,
      label: c.label || c.id,
      origin: c.origin,
      flag: c.flag,
      comment: c.comment,
      poles: c.poles,
      preset: c.preset,
      status: caseStatus(c),
      show_in_graphs: c.show_in_graphs,
      torque_ratio: n(c.torque_ratio),
      power_ratio: n(c.power_ratio),
      peak_power_kw: power == null ? null : fromSI(power, "kW"),
      mass_kg: n(c.mass_kg),
      power_density: n(c.power_density_kw_per_kg),
      efficiency_base: n(c.efficiency_base),
      rated_continuous_kw_per_kg: n(c.rated_continuous_kw_per_kg ?? null),
      rated_peak_kw_per_kg: n(c.rated_peak_kw_per_kg ?? null),
      worst_continuous_kw_per_kg: n(c.worst_continuous_kw_per_kg ?? null),
      worst_peak_kw_per_kg: n(c.worst_peak_kw_per_kg ?? null),
      rated_continuous_kw_per_l: n(c.rated_continuous_kw_per_l ?? null),
      rated_peak_kw_per_l: n(c.rated_peak_kw_per_l ?? null),
    }
  })
}

export const filterByFlag = (rows: CaseRow[], flag: string | null): CaseRow[] =>
  flag === null ? rows : rows.filter((r) => r.flag === flag)

export const canShowMore = (rows: CaseRow[]): boolean => rows.filter((r) => r.show_in_graphs).length < MAX_SHOWN

/** "No new map — about 8 min" or "1 new map, about 26 min"; the time includes choosing the winding. */
export function estimateText(e: Estimate): string {
  const minutes = Math.max(1, Math.round(e.seconds / 60))
  const time = e.seconds < 90 ? "about a minute" : `about ${minutes} min`
  const text = e.new_map ? `1 new map, ${time}` : `No new map — ${time}`
  return e.rated ? `${text} (longer if the design fails the thermal check)` : text
}
