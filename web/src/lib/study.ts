import type { components } from "@/api/schema"
import { fmt } from "./format"

export type Line = components["schemas"]["DesignLineOut"]

const DASH = "–"
const show = (v: number | null | undefined, scale = 1): string => (v == null ? DASH : fmt(v * scale))
const finite = (v: number | null | undefined): v is number => v != null && Number.isFinite(v)
/** A fraction as a percentage ("4.1 %"), with a plus sign on a positive change when `signed`; null when absent. */
const pct = (v: number | null | undefined, signed = false): string | null =>
  finite(v) ? `${signed && v > 0 ? "+" : ""}${fmt(v * 100)} %` : null

/** The chip of a magnetic-only line, shown in place of any rated value. */
export const MAGNETIC_CHIP = "Magnetic only · not heat rated"

/** A line that carries the stage-2 goal values (torque at base, power at top, ripple on coupled strokes). */
export const hasGoals = (l: Line): boolean => l.torque_base_nm != null || l.power_top_w != null || l.ripple != null

/** A design or rated line written without the goal values (the backend's `needs_backfill`). */
export const needsGoals = (l: Line): boolean =>
  (l.kind === "design" || l.kind === "rated") && l.stack_index == null && !l.backfilled

/** A line without the goal values that a backfill would try: the backend skips a line whose evaluation did not end
 *  ok, or that has no winding or no stack. A line it tries can still stay unfilled (map no longer cached, design or
 *  winding no longer found). */
export const backfillable = (l: Line): boolean =>
  needsGoals(l) && l.status === "ok" && !!l.winding && Object.keys(l.winding).length > 0 && l.stack_m != null

/** The coupling change of larger magnitude of the two goal points (signed fraction); null when neither is known. */
export function couplingChange(l: Line): number | null {
  const v = [l.coupling_rel_base, l.coupling_rel_top].filter(finite)
  return v.length ? v.reduce((a, b) => (Math.abs(b) > Math.abs(a) ? b : a)) : null
}

/** The numbers of one design card as display strings; a field a line lacks (an old line) shows a dash. */
export function cardNumbers(l: Line) {
  const rated = l.rated_continuous_kw_per_kg != null && l.rated_peak_kw_per_kg != null
  return {
    od_mm: show(l.od_m, 1e3),
    stack_mm: show(l.stack_m, 1e3),
    mass_kg: show(l.mass_kg),
    torque_nm: show(l.torque_nm),
    power_kw: show(l.power_w, 1e-3),
    ripple: pct(l.ripple) ?? DASH,   // only lines with the stage-2 goals carry a ripple
    rated: l.magnetic_only ? "not heat rated" : rated ? `${fmt(l.rated_continuous_kw_per_kg)}/${fmt(l.rated_peak_kw_per_kg)}` : "unrated",
    torque_base_nm: show(l.torque_base_nm),
    power_top_kw: show(l.power_top_w, 1e-3),
    coupling: pct(couplingChange(l), true) ?? DASH,
  }
}

/** A coupled ripple with the uncoupled one beside it. */
const rippleText = (coupled: number | null | undefined, uncoupled: number | null | undefined): string | null => {
  const c = pct(coupled)
  const u = pct(uncoupled)
  return c == null ? null : u == null ? c : `${c} (uncoupled ${u})`
}

/** The goal rows of the design sheet and the compare table; a row's value is null when the line lacks it. */
export const GOAL_ROWS: { label: string; value: (l: Line) => string | null }[] = [
  { label: "Torque at base", value: (l) => (finite(l.torque_base_nm) ? `${fmt(l.torque_base_nm)} N·m` : null) },
  { label: "Power at top", value: (l) => (finite(l.power_top_w) ? `${fmt(l.power_top_w / 1000)} kW` : null) },
  { label: "Ripple at base", value: (l) => rippleText(l.ripple_base, l.ripple_uncoupled_base) },
  { label: "Ripple at top", value: (l) => rippleText(l.ripple_top, l.ripple_uncoupled_top) },
  { label: "Coupling change at base", value: (l) => pct(l.coupling_rel_base, true) },
  { label: "Coupling change at top", value: (l) => pct(l.coupling_rel_top, true) },
  { label: "Coupling passes", value: (l) => (l.coupling_passes == null ? null : String(l.coupling_passes)) },
]

/** The goal rows a line has values for. */
export const goalRows = (l: Line): [string, string][] =>
  GOAL_ROWS.flatMap((r) => { const v = r.value(l); return v == null ? [] : [[r.label, v] as [string, string]] })

/** Plain notes on a line's goal values: uncoupled values, a carried coupling, an unsettled one, the goal check's
 *  reason when the binding text does not already show it, a backfill. */
export function goalNotes(l: Line): string[] {
  const out: string[] = []
  if (hasGoals(l) && !l.coupling_from) out.push("No coupled stroke for this cross-section, so the goal values are uncoupled.")
  if (l.coupling_from && l.coupling_from !== "own") out.push(`Coupling taken from stack ${l.coupling_from}, an estimate.`)
  if (l.coupling_unsettled) out.push("Coupling did not settle.")
  if (l.goals_reason && l.goals_reason !== l.binding) out.push(`Goal check: ${l.goals_reason.replace(/\.$/, "")}.`)
  if (l.backfilled) out.push("Backfilled: goal values added later from the cached maps.")
  return out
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

/** The plotted and filtered numbers: `torque` and `power` are the uncoupled envelope at base and top speed;
 *  `torque_base`, `power_top` and `ripple` are the stage-2 goals on coupled strokes. */
export const GOALS = ["mass", "torque", "power", "torque_base", "power_top", "ripple"] as const
export type Goal = (typeof GOALS)[number]

/** The four goals of a study whose lines carry the stage-2 goal values. */
export const STAGE2_GOALS: Goal[] = ["mass", "torque_base", "power_top", "ripple"]

/** The label of a goal; in a study whose lines carry the stage-2 goals, the envelope torque and power are marked
 *  uncoupled, as on the design sheet. */
export const goalLabel = (g: Goal, stage2: boolean): string =>
  stage2 && g === "torque" ? "Torque, uncoupled" : stage2 && g === "power" ? "Power, uncoupled" : GOAL_INFO[g].label

/** Plain label, unit and display scale (from SI) of each goal. */
export const GOAL_INFO: Record<Goal, { label: string; unit: string; scale: number }> = {
  mass: { label: "Mass", unit: "kg", scale: 1 },
  torque: { label: "Torque", unit: "N·m", scale: 1 },
  power: { label: "Power", unit: "kW", scale: 1e-3 },
  torque_base: { label: "Torque at base", unit: "N·m", scale: 1 },
  power_top: { label: "Power at top", unit: "kW", scale: 1e-3 },
  ripple: { label: "Ripple", unit: "%", scale: 100 },
}

export const NO_RANGES = Object.fromEntries(GOALS.map((g) => [g, null])) as Record<Goal, [number, number] | null>

const GOAL_FIELD: Record<Goal, keyof Line> = {
  mass: "mass_kg", torque: "torque_nm", power: "power_w", torque_base: "torque_base_nm", power_top: "power_top_w", ripple: "ripple",
}

export function goalValue(l: Line, g: Goal): number | null {
  const v = l[GOAL_FIELD[g]]
  return typeof v === "number" && Number.isFinite(v) ? v : null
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

export type SortKey = Goal | "rated_peak"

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

/** Cards that are new or changed (a re-rated finalist, a backfilled line) in `lines` against the `held` lines, by key
 *  and content: a reload gives every line as a new object. */
export function updateCount(held: Line[], lines: Line[]): number {
  const shown = new Map(latestByKey(held).map((l) => [l.key, JSON.stringify(l)]))
  return latestByKey(lines).filter((l) => shown.get(l.key) !== JSON.stringify(l)).length
}

const NIGHT_S = 8 * 3600

/** `runs` is the number of search runs, `finalists` the number of designs rated in all; one night is 8 h. With
 *  `lowerBound` (a magnetic-only study: each design sweeps 5 stacks with coupled solves, which the stage-1 design
 *  time does not count) the time is a lower bound. */
export function estimateText(runs: number, shortlist: number, designSeconds: number | null, finalists: number, ratingSeconds: number,
  lowerBound = false): string {
  if (designSeconds === null) return "no estimate yet"
  const nights = Math.max(1, Math.round((runs * shortlist * designSeconds + finalists * ratingSeconds) / NIGHT_S))
  return `${runs} runs of up to ${shortlist} designs, ${lowerBound ? "at least about" : "about"} ${nights} ${nights === 1 ? "night" : "nights"}`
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
