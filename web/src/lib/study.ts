import type { components } from "@/api/schema"
import { fmt } from "./format"

export type Line = components["schemas"]["DesignLineOut"]

const DASH = "–"
const show = (v: number | null | undefined, scale = 1): string => (v == null ? DASH : fmt(v * scale))

/** The numbers of one design card as display strings; a field a line lacks (an old line) shows a dash. */
export function cardNumbers(l: Line) {
  const rated = l.rated_continuous_kw_per_kg != null && l.rated_peak_kw_per_kg != null
  return {
    od_mm: show(l.od_m, 1e3),
    stack_mm: show(l.stack_m, 1e3),
    mass_kg: show(l.mass_kg),
    torque_nm: show(l.torque_nm),
    power_kw: show(l.power_w, 1e-3),
    ripple: DASH, // ripple is not computed in stage 1
    rated: rated ? `${fmt(l.rated_continuous_kw_per_kg)}/${fmt(l.rated_peak_kw_per_kg)}` : "unrated",
  }
}

/** The plain name of a design: the card button, the Compare box, the sheet title and the compare heads. */
export const designName = (l: Line): string => `${l.pole_set ?? "–"}, ratio ${l.ratio ?? "–"}, ${l.cooling ?? "–"}, seed ${l.seed ?? "–"}`

export type BoostSpec = { bus_voltage_v: number; duration_s: number; power_w?: number } | null | undefined

/** The boost line of a design: "Boost 10 s at 355 V: 41.2 kW (2.10 kW/kg) · meets 40 kW ✓ · heat"; a dash when the line has no boost. */
export function boostText(l: Line, spec?: BoostSpec): string {
  if (l.boost_kw_per_kg == null && l.boost_min_kw == null) return DASH
  const head = spec ? `Boost ${fmt(spec.duration_s)} s at ${fmt(spec.bus_voltage_v)} V` : "Boost"
  const meets = l.boost_meets == null ? "" : ` · ${l.boost_meets ? `meets ${spec?.power_w != null ? fmt(spec.power_w / 1000) : show(l.boost_min_kw)} kW ✓` : `misses (${show(l.boost_min_kw)} kW) ✗`}`
  return `${head}: ${show(l.boost_min_kw)} kW (${show(l.boost_kw_per_kg)} kW/kg)${meets}${l.boost_binding ? ` · ${l.boost_binding}` : ""}`
}

/** What limits a feasible design, or why an infeasible one failed. */
export function bindingText(l: Line): string {
  if (l.binding == null) return DASH
  return l.feasible ? `binds: ${l.binding}` : l.binding
}

export const GOALS = ["mass", "torque", "power", "ripple"] as const
export type Goal = (typeof GOALS)[number]

/** Plain label, unit and display scale (from SI) of each goal. */
export const GOAL_INFO: Record<Goal, { label: string; unit: string; scale: number }> = {
  mass: { label: "Mass", unit: "kg", scale: 1 },
  torque: { label: "Torque", unit: "N·m", scale: 1 },
  power: { label: "Power", unit: "kW", scale: 1e-3 },
  ripple: { label: "Ripple", unit: "", scale: 1 },
}

export function goalValue(l: Line, g: Goal): number | null {
  const v = g === "mass" ? l.mass_kg : g === "torque" ? l.torque_nm : g === "power" ? l.power_w : null
  return v ?? null
}

export type Filters = {
  feasible: boolean
  rated: boolean
  poleSet: string | "all"
  ratio: number | "all"
  ranges: Record<Goal, [number, number] | null>
}

const isRated = (l: Line) => l.rated_continuous_kw_per_kg != null

export function applyFilters(lines: Line[], f: Filters): Line[] {
  return lines.filter((l) => {
    if (f.feasible && !l.feasible) return false
    if (f.rated && !isRated(l)) return false
    if (f.poleSet !== "all" && l.pole_set !== f.poleSet) return false
    if (f.ratio !== "all" && l.ratio !== f.ratio) return false
    return GOALS.every((g) => {
      const r = f.ranges[g]
      const v = goalValue(l, g)
      return r === null || (v !== null && v >= r[0] && v <= r[1])
    })
  })
}

export type SortKey = "mass" | "torque" | "power" | "rated_peak"

const sortValue = (l: Line, k: SortKey): number | null =>
  (k === "rated_peak" ? l.rated_peak_kw_per_kg : goalValue(l, k)) ?? null

/** A sorted copy; a line without the value goes last in both directions. */
export function sortLines(lines: Line[], key: SortKey, asc: boolean): Line[] {
  return [...lines].sort((a, b) => {
    const x = sortValue(a, key)
    const y = sortValue(b, key)
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1
    return asc ? x - y : y - x
  })
}

/** One line per design key: a rated line replaces its design line. */
export function latestByKey(lines: Line[]): Line[] {
  const out = new Map<string, Line>()
  for (const l of lines) {
    const had = out.get(l.key)
    if (!(had?.kind === "rated" && l.kind !== "rated")) out.set(l.key, l)
  }
  return [...out.values()]
}

/** Cards that are new or changed (a re-rated finalist) in `lines` against the `held` lines. */
export function updateCount(held: Line[], lines: Line[]): number {
  const shown = new Set(latestByKey(held))
  return latestByKey(lines).filter((l) => !shown.has(l)).length
}

const NIGHT_S = 8 * 3600

/** `runs` is the number of search runs, `finalists` the number of designs rated in all; one night is 8 h. */
export function estimateText(runs: number, shortlist: number, designSeconds: number | null, finalists: number, ratingSeconds: number): string {
  if (designSeconds === null) return "no estimate yet"
  const nights = Math.max(1, Math.round((runs * shortlist * designSeconds + finalists * ratingSeconds) / NIGHT_S))
  return `${runs} runs of up to ${shortlist} designs, about ${nights} ${nights === 1 ? "night" : "nights"}`
}

export function marginWarning(margin: number, stackTarget: number): string | null {
  return margin < stackTarget - 1e-9
    ? `below ${stackTarget.toFixed(3)} the 12 % loss-torque allowance is not covered`
    : null
}

/** Opens each design in turn; one failure does not stop the rest. */
export async function openEach(lines: Line[], open: (key: string) => Promise<unknown>, reason: (e: unknown) => string) {
  let opened = 0
  const failed: string[] = []
  for (const l of lines) {
    try { await open(l.key); opened++ } catch (e) { failed.push(`${designName(l)}: ${reason(e)}`) }
  }
  return { opened, failed }
}

export const openSummary = (total: number, r: { opened: number; failed: string[] }): string =>
  r.failed.length ? `${r.opened} of ${total} opened; failed: ${r.failed.join("; ")}` : `${r.opened} of ${total} opened`
