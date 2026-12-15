import type { StudySpec } from "@/api/studies"
import type { ValidationIssue } from "@/api/client"

/** The pole sets the form offers, as the form's label and the search's (stator poles, rotor poles, phases). */
export const POLE_SET_OPTIONS: { label: string; set: [number, number, number] }[] = [
  { label: "6/4", set: [6, 4, 3] },
  { label: "8/6", set: [8, 6, 4] },
  { label: "12/8", set: [12, 8, 3] },
  { label: "16/12", set: [16, 12, 4] },
]
export const DEFAULT_MATERIAL = "10JNEX900"
export const MARGIN_MAX = 1.3

/** Every field as the text the person sees, in UI units (kW, mm, r/min). */
export type StudyFormValues = {
  name: string
  peakKw: string; contKw: string; busV: string; maxBusV: string; phaseA: string
  odMm: string; lengthMm: string; poleSets: string[]; material: string
  speedMode: "sweep" | "one"
  baseRpm: string; topRpm: string
  wheelRpm: string; baseShare: string; ratios: string
  coolings: string[]
  margin: number
  designs: string; seeds: string; shortlist: string; perPoleSet: string; mesh: "screening" | "full"; finalists: string
  /** Magnetic only: no heat rating; the RMS current-density cap `jLimit` (A/mm²) stands in for heat. */
  magneticOnly: boolean; jLimit: string
  /** Single pulse only (magnetic only): every stroke the search chooses is a single pulse (`goals.single_pulse`). */
  singlePulse: boolean
}

type Raw = Record<string, unknown>
type Goals = NonNullable<StudySpec["goals"]>
type Conv = (x: number) => number
const KW: [Conv, Conv] = [(w) => w / 1000, (kw) => kw * 1000]   // [from SI, to SI]
const MM: [Conv, Conv] = [(m) => m * 1000, (mm) => mm / 1000]
const A_MM2: [Conv, Conv] = [(a) => a / 1e6, (amm) => amm * 1e6]   // A/m² and A/mm²
// A value no field edits comes back unchanged (the run hash follows it), so a number is shown at full precision.
const text = (v: unknown, c?: [Conv, Conv]): string =>
  typeof v === "number" ? String(c ? Number(c[0](v).toPrecision(15)) : v) : typeof v === "string" ? v : ""

/** The spec as form text; `stackTarget` is the margin shown when the spec has none. Magnetic only is on for a spec
 *  with `rate` false, and with `magneticDefault` (the bike preset). The cap comes from the spec only, never a default.
 *  Single pulse only is on for a spec whose goals ask for it, and with `singlePulseDefault` (the preset's default). */
export function specToForm(spec: StudySpec, stackTarget: number, magneticDefault = false, singlePulseDefault = false): StudyFormValues {
  const r = spec.requirements as Raw
  const s = spec.settings as Raw
  const sets = Array.isArray(s.pole_sets)
    ? POLE_SET_OPTIONS.filter((o) => (s.pole_sets as number[][]).some((p) => p[0] === o.set[0] && p[1] === o.set[1])).map((o) => o.label)
    : POLE_SET_OPTIONS.map((o) => o.label)
  const mats = s.materials as Raw | undefined
  return {
    name: spec.name,
    peakKw: text(r.peak_power_w, KW), contKw: text(r.continuous_power_w, KW), busV: text(r.bus_voltage_v),
    maxBusV: text(r.max_bus_voltage_v), phaseA: text(r.phase_current_a),
    odMm: text(r.max_outer_diameter_m, MM), lengthMm: text(r.max_length_m, MM), poleSets: sets,
    material: typeof mats?.stator === "string" ? mats.stator : DEFAULT_MATERIAL,
    speedMode: spec.speed ? "sweep" : "one",
    baseRpm: text(r.base_speed_rpm), topRpm: text(r.max_speed_rpm),
    wheelRpm: text(spec.speed?.wheel_rpm), baseShare: text(spec.speed?.base_share),
    ratios: spec.speed ? spec.speed.ratios.join(", ") : "",
    coolings: Object.keys(spec.coolings),
    margin: spec.margin ?? stackTarget,
    designs: text(s.n_candidates), seeds: spec.seeds.join(", "), shortlist: text(s.shortlist), perPoleSet: text(s.per_pole_set),
    mesh: s.preset === "full" ? "full" : "screening", finalists: text(spec.finalists),
    magneticOnly: spec.rate === false || magneticDefault, jLimit: text(s.j_limit, A_MM2),
    singlePulse: spec.goals?.single_pulse === true || singlePulseDefault,
  }
}

/** A bike search spec (`wheel_rpm` at its top level) in the shape of a study spec. */
export function bikeToStudy(bike: Raw, name: string): StudySpec {
  return {
    name, requirements: bike.requirements as Raw,
    speed: { wheel_rpm: bike.wheel_rpm as number, base_share: bike.base_share as number, ratios: bike.ratios as number[] },
    coolings: (bike.coolings ?? {}) as StudySpec["coolings"], seeds: (bike.seeds ?? [0]) as number[],
    settings: (bike.settings ?? {}) as Raw, finalists: (bike.finalists ?? 5) as number, margin: null,
    rate: (bike.rate ?? true) as boolean,
  }
}

/** Text as a number in SI; "" is left out and text that is no number goes as it is, so the server names the field. */
const num = (v: string, c?: [Conv, Conv]): number | string | undefined => {
  const t = v.trim().replace(/^(\d+),(\d+)$/, "$1.$2")
  if (t === "") return undefined
  return Number.isFinite(Number(t)) ? (c ? c[1](Number(t)) : Number(t)) : v
}
const list = (v: string) => v.split(",").map((t) => num(t) ?? t.trim()).filter((t) => t !== "") as number[]
const drop = (o: Raw): Raw => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined))

/** The request body: `base` keeps what the form has no field for (the switching frequency, `stack_solve`, the preset name).
 *  The margin goes as null when it equals the preset's `stackTarget` to 3 decimals. Magnetic only sends `rate` false
 *  and the cap as `settings.j_limit` in A/m²; `goals` stays as in `base` (null with `rate` false means the default
 *  goals), except that a base with `rate` false loses its `goals` when the switch is turned off. Single pulse only
 *  (with magnetic only) sends `goals.single_pulse` true; otherwise the key is left out, so the run hash is the one
 *  without it and a rated study never carries it. */
export function formToSpec(v: StudyFormValues, base: StudySpec, stackTarget: number): StudySpec {
  const baseReq = base.requirements as Raw
  const keep = (o: Raw, drop_: string[]) => Object.fromEntries(Object.entries(o).filter(([k]) => !drop_.includes(k)))
  const requirements = drop({
    ...keep(baseReq, ["peak_power_w", "continuous_power_w", "bus_voltage_v", "max_bus_voltage_v", "phase_current_a", "max_outer_diameter_m", "max_length_m", "base_speed_rpm", "max_speed_rpm"]),
    peak_power_w: num(v.peakKw, KW), continuous_power_w: num(v.contKw, KW), bus_voltage_v: num(v.busV), max_bus_voltage_v: num(v.maxBusV),
    phase_current_a: num(v.phaseA), max_outer_diameter_m: num(v.odMm, MM), max_length_m: num(v.lengthMm, MM),
    ...(v.speedMode === "one" ? { base_speed_rpm: num(v.baseRpm), max_speed_rpm: num(v.topRpm) } : {}),
  })
  const baseSet = base.settings as Raw
  const allSets = v.poleSets.length === POLE_SET_OPTIONS.length
  const settings = drop({
    ...keep(baseSet, ["n_candidates", "shortlist", "per_pole_set", "preset", "pole_sets", "materials", ...(v.magneticOnly ? ["j_limit"] : [])]),
    ...(v.magneticOnly ? { j_limit: num(v.jLimit, A_MM2) } : {}),
    n_candidates: num(v.designs), shortlist: num(v.shortlist), per_pole_set: num(v.perPoleSet), preset: v.mesh,
    // the search's own defaults are left out so the run hash does not change
    pole_sets: allSets && !("pole_sets" in baseSet) ? undefined : POLE_SET_OPTIONS.filter((o) => v.poleSets.includes(o.label)).map((o) => o.set),
    materials: v.material === DEFAULT_MATERIAL && !("materials" in baseSet) ? undefined : { stator: v.material, rotor: v.material },
  })
  const atTarget = v.margin.toFixed(3) === stackTarget.toFixed(3)
  // goals that came with a magnetic-only base are dropped when the switch is off, so a rated study does not sweep
  // the stack and couple without the user asking for it
  const { goals, ...rest } = base
  const keepGoals = v.magneticOnly || base.rate !== false
  const kept = keepGoals && goals != null ? goals : undefined
  const { single_pulse: _, ...plain } = kept ?? ({} as Partial<Goals>)
  // the server fills the other goal settings with their defaults
  const outGoals: Goals | null | undefined = v.magneticOnly && v.singlePulse ? ({ ...plain, single_pulse: true } as Goals)
    : kept === undefined ? (keepGoals ? goals : undefined) : (plain as Goals)
  return {
    ...rest, ...(outGoals !== undefined ? { goals: outGoals } : {}), name: v.name, requirements, settings, finalists: num(v.finalists) as number, seeds: list(v.seeds),
    speed: v.speedMode === "sweep" ? { wheel_rpm: num(v.wheelRpm) as number, base_share: num(v.baseShare) as number, ratios: list(v.ratios) } : null,
    // the setups come from `base` unchanged, in its order: the first cooling runs the shared search
    coolings: Object.fromEntries(Object.entries(base.coolings).filter(([k]) => v.coolings.includes(k))),
    margin: atTarget ? null : v.margin,
    rate: !v.magneticOnly,
  }
}

/** The form field a server issue belongs to (the server checks `requirements` and `settings` as a whole, so those messages go to the bar), by the longest matching start of its `loc` (without the leading "body"). */
const FIELD_OF: [string, keyof StudyFormValues][] = [
  ["name", "name"], ["margin", "margin"], ["settings.j_limit", "jLimit"], ["seeds", "seeds"], ["finalists", "finalists"], ["coolings", "coolings"],
  ["speed.wheel_rpm", "wheelRpm"], ["speed.base_share", "baseShare"], ["speed.ratios", "ratios"],
]
/** Fields inside the folded Budget section. */
export const BUDGET_FIELDS: (keyof StudyFormValues)[] = ["designs", "seeds", "shortlist", "perPoleSet", "mesh", "finalists"]

export type Errors = Partial<Record<keyof StudyFormValues | "", string>>

/** Messages by form field; an issue no field owns is under "". */
export function issuesByField(issues: ValidationIssue[]): Errors {
  const out: Errors = {}
  for (const i of issues) {
    const loc = i.loc.filter((p, n) => !(n === 0 && p === "body")).join(".")
    const field = FIELD_OF.find(([k]) => loc === k || loc.startsWith(`${k}.`))?.[1] ?? ""
    const msg = i.msg.replace(/^Value error, /, "")
    out[field] = out[field] ? `${out[field]}; ${msg}` : msg
  }
  return out
}

const isNum = (t: string) => typeof num(t) === "number"

/** The cap a magnetic-only study needs is a positive number; a rated study needs none. */
export const capReady = (v: StudyFormValues): boolean => !v.magneticOnly || (isNum(v.jLimit) && (num(v.jLimit) as number) > 0)
const isInt = (t: string) => isNum(t) && Number.isInteger(num(t))
const isList = (t: string, whole: boolean) => t.trim() !== "" && t.split(",").every((x) => (whole ? isInt(x) : isNum(x)))

/** The checks run before the request: every number the form shows must be filled in and be a number. */
export function checkForm(v: StudyFormValues): Errors {
  const out: Errors = {}
  const need = (keys: (keyof StudyFormValues)[], ok: (t: string) => boolean, msg: string) => {
    for (const k of keys) if (!ok(String(v[k]))) out[k] = msg
  }
  const blankOk = (ok: (t: string) => boolean) => (t: string) => t.trim() === "" || ok(t)   // an optional field may stay empty
  need(["peakKw", ...(v.speedMode === "sweep" ? (["wheelRpm", "baseShare"] as const) : (["baseRpm", "topRpm"] as const))], isNum, "Enter a number.")
  need(["contKw", "busV", "maxBusV", "phaseA", "odMm", "lengthMm"], blankOk(isNum), "Enter a number or leave it empty.")
  need(["designs", "shortlist", "finalists"], isInt, "Enter a whole number.")
  need(["perPoleSet"], blankOk(isInt), "Enter a whole number or leave it empty.")
  need(["seeds"], (t) => isList(t, true), "Enter whole numbers separated by commas.")
  if (v.speedMode === "sweep") need(["ratios"], (t) => isList(t, false), "Enter numbers separated by commas.")
  if (!capReady(v)) out.jLimit = "Enter a positive number."
  if (v.poleSets.length === 0) out.poleSets = "Tick at least one pole set."
  if (v.coolings.length === 0) out.coolings = "Tick at least one cooling."
  return out
}

type Cooling = StudySpec["coolings"][string]
const RIG: Record<string, string> = { nozzle_hairpin: "nozzle rig", shaft_spray: "shaft rig" }

/** A cooling as the form names it: a label from its setup, and a hint for spray without a jacket (the model has no
 *  direct stator cooling then, so it reads low). A setup with no `jacket` key has the default jacket. */
export function coolingText(name: string, c: Cooling): { label: string; hint?: string } {
  const raw = c as Record<string, unknown>
  const jacket = !("jacket" in raw) || raw.jacket !== null
  const spray = c.end_spray ? `end spray, ${RIG[c.end_spray.rig] ?? c.end_spray.rig}` : null
  const parts = [jacket ? "Water jacket" : null, spray].filter(Boolean) as string[]
  if (parts.length === 0) return { label: name }
  const label = parts.join(" + ")
  return {
    label: label.charAt(0).toUpperCase() + label.slice(1),
    hint: spray && !jacket ? "Spray only, no jacket: reads low against the real design." : undefined,
  }
}
