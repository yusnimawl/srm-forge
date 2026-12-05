import type { SearchResult } from "@/api/types"
import { fromSI } from "./units"
export const AXES = {
  mass_kg: "Mass (kg)",
  peak_power_kw: "Peak power (kW)",
  power_density: "Power density (kW/kg)",
  efficiency_base: "Efficiency at base speed",
  torque_ratio: "Torque ratio",
  rated_continuous_kw_per_kg: "Rated continuous (kW/kg)",
  rated_peak_kw_per_kg: "Rated peak (kW/kg)",
  worst_continuous_kw_per_kg: "Worst-case continuous (kW/kg)",
  worst_peak_kw_per_kg: "Worst-case peak (kW/kg)",
  rated_continuous_kw_per_l: "Rated continuous (kW/L)",
  rated_peak_kw_per_l: "Rated peak (kW/L)",
} as const
export type AxisKey = keyof typeof AXES

export type CandidateRow = {
  id: string
  poles: string
  od_mm: number | null
  mass_kg: number | null
  torque_ratio: number | null
  power_ratio: number | null
  peak_power_kw: number | null
  power_density: number | null
  efficiency_base: number | null
  rated_continuous_kw_per_kg: number | null
  rated_peak_kw_per_kg: number | null
  worst_continuous_kw_per_kg: number | null
  worst_peak_kw_per_kg: number | null
  rated_continuous_kw_per_l: number | null
  rated_peak_kw_per_l: number | null
  feasible: boolean
  status: string
  error: string | null
  pareto: boolean
}

const num = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? null : v)

export function toRows(result: Pick<SearchResult, "evaluations" | "pareto_ids">): CandidateRow[] {
  const front = new Set(result.pareto_ids)
  return result.evaluations.map((e) => {
    const m = e.design.machine
    const ok = e.status === "ok"
    const power = num(e.peak_power_w)
    const od = num(m.stator_outer_diameter)
    return {
      id: e.id,
      poles: `${m.n_stator_poles}/${m.n_rotor_poles}`,
      od_mm: od == null ? null : fromSI(od, "mm"),
      mass_kg: num(e.mass_kg),
      torque_ratio: num(e.torque_ratio),
      power_ratio: num(e.power_ratio),
      peak_power_kw: power == null ? null : fromSI(power, "kW"),
      power_density: num(e.power_density_kw_per_kg),
      efficiency_base: num(e.efficiency_base),
      rated_continuous_kw_per_kg: num(e.rated_continuous_kw_per_kg),
      rated_peak_kw_per_kg: num(e.rated_peak_kw_per_kg),
      worst_continuous_kw_per_kg: num(e.worst_continuous_kw_per_kg),
      worst_peak_kw_per_kg: num(e.worst_peak_kw_per_kg),
      rated_continuous_kw_per_l: num(e.rated_continuous_kw_per_l),
      rated_peak_kw_per_l: num(e.rated_peak_kw_per_l),
      feasible: ok && e.feasible === true,
      status: e.status,
      error: e.error ?? null,
      pareto: front.has(e.id),
    }
  })
}

/** The rated axes when any row has both values (a thermal search); else mass against power density. */
export const defaultAxes = (rows: CandidateRow[]): [AxisKey, AxisKey] =>
  rows.some((r) => r.rated_peak_kw_per_kg != null && r.rated_continuous_kw_per_kg != null)
    ? ["rated_peak_kw_per_kg", "rated_continuous_kw_per_kg"]
    : ["mass_kg", "power_density"]

/** Rows that have no value on one of the chosen axes (the plot leaves them out). */
export const unratedCount = (rows: CandidateRow[], axes: AxisKey[]): number =>
  rows.filter((r) => axes.some((k) => r[k] == null)).length
