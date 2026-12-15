import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react"
import { useNavigate } from "react-router"
import { useQuery } from "@tanstack/react-query"
import { toast } from "sonner"
import { createStudy, type StudyPresetOut } from "@/api/studies"
import { api, ApiError } from "@/api/client"
import type { Material } from "@/api/types"
import { MarginSlider } from "@/components/generate/MarginSlider"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { errorMessage } from "@/lib/errorMessage"
import { estimateText } from "@/lib/study"
import {
  BUDGET_FIELDS, POLE_SET_OPTIONS, bikeToStudy, capReady, checkForm, coolingText, formToSpec, issuesByField, specToForm,
  type Errors, type StudyFormValues,
} from "@/lib/studyForm"

export const GENERATE_TITLE_ID = "generate-title"

type SetField = <K extends keyof StudyFormValues>(k: K, value: StudyFormValues[K]) => void

const INPUT = "min-h-11 text-base md:text-sm"   // 16 px below md, so a phone does not zoom on focus

const ids = (name: string) => ({ id: name, error: `${name}-error`, hint: `${name}-hint` })
const kebab = (k: string) => k.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)

/** A text or number field; with `unit` the number sits in an input group and the label carries the unit for a screen reader. */
function Entry({ name, label, unit, hint, value, error, onChange, numeric = true }: {
  name: keyof StudyFormValues; label: string; unit?: string; hint?: string; value: string; error?: string
  onChange: (v: string) => void; numeric?: boolean
}) {
  const i = ids(kebab(name))
  const describedBy = [error && i.error, hint && i.hint].filter(Boolean).join(" ") || undefined
  const props = {
    id: i.id, value, "aria-invalid": error ? true : undefined, "aria-describedby": describedBy,
    inputMode: numeric ? ("decimal" as const) : undefined, className: INPUT, onChange: (e: { target: { value: string } }) => onChange(e.target.value),
  }
  return (
    <Field data-invalid={error ? true : undefined}>
      <FieldLabel htmlFor={i.id}>
        {label}
        {unit && <span className="sr-only"> in {unit}</span>}
      </FieldLabel>
      {unit ? (
        <InputGroup className="h-11">
          <InputGroupInput {...props} className={INPUT} />
          <InputGroupAddon align="inline-end">{unit}</InputGroupAddon>
        </InputGroup>
      ) : (
        <Input {...props} />
      )}
      {hint && <FieldDescription id={i.hint}>{hint}</FieldDescription>}
      {error && <FieldError id={i.error}>{error}</FieldError>}
    </Field>
  )
}

const Section = ({ title, children, wide }: { title: string; children: ReactNode; wide?: boolean }) => (
  <Card className={wide ? "md:col-span-2" : undefined}>
    <CardContent>
      <FieldSet>
        <FieldLegend>{title}</FieldLegend>
        <FieldGroup className="gap-4">{children}</FieldGroup>
      </FieldSet>
    </CardContent>
  </Card>
)

const seedWords = (text: string): string => {
  const s = text.split(",").map((t) => t.trim()).filter(Boolean)
  return s.length < 2 ? `seed ${s[0] ?? "–"}` : `seeds ${s.slice(0, -1).join(", ")} and ${s[s.length - 1]}`
}
const count = (text: string) => text.split(",").filter((t) => t.trim() !== "").length

export function StudyForm({ preset }: { preset: StudyPresetOut }) {
  const [base, setBase] = useState(preset.spec)
  // the bike preset starts magnetic only (owner's order: magnetic numbers before more heat work)
  const [v, setV] = useState<StudyFormValues>(() => specToForm(preset.spec, preset.stack_target, true, preset.single_pulse))
  const [errors, setErrors] = useState<Errors>({})
  const [focusTick, setFocusTick] = useState(0)
  const [budgetOpen, setBudgetOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const formRef = useRef<HTMLFormElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const materials = useQuery({ queryKey: ["materials"], queryFn: () => api<Material[]>("/api/materials") })

  const set: SetField = (k, value) => {
    setV((old) => ({ ...old, [k]: value }))
    setErrors((old) => (k in old ? { ...old, [k]: undefined } : old))
  }
  const load = (spec: typeof base, magneticDefault = false, singlePulseDefault = false) => {
    setBase(spec)
    setV(specToForm(spec, preset.stack_target, magneticDefault, singlePulseDefault))
    setErrors({})
  }

  // After a failed check or request the first invalid control takes focus.
  useEffect(() => {
    if (focusTick === 0) return
    // the first control that takes focus: a field's input, else the slider or the chosen radio of an invalid group
    const found = formRef.current?.querySelectorAll<HTMLElement>('[aria-invalid="true"], [data-invalid] input[type="range"], [data-invalid] [role="radio"][aria-checked="true"]')
    for (const el of Array.from(found ?? [])) {
      el.focus()
      if (document.activeElement === el) break
    }
  }, [focusTick])

  function fail(found: Errors) {
    setErrors(found)
    if (BUDGET_FIELDS.some((k) => found[k])) setBudgetOpen(true)
    setFocusTick((t) => t + 1)
  }

  async function submit(e: FormEvent) {
    e.preventDefault()
    const invalid = checkForm(v)
    if (Object.keys(invalid).length > 0) return fail(invalid)
    setBusy(true)
    try {
      const { study_id } = await createStudy(formToSpec(v, base, preset.stack_target))
      navigate(`/studies/${study_id}`)
    } catch (err) {
      const found = err instanceof ApiError && Array.isArray(err.detail) ? issuesByField(err.detail) : { "": errorMessage(err) }
      fail(found)
    } finally {
      setBusy(false)
    }
  }

  async function importSetup(file: File) {
    try {
      const raw = JSON.parse(await file.text()) as Record<string, unknown>
      if ("wheel_rpm" in raw) load(bikeToStudy(raw, file.name.replace(/\.json$/, "")), false, raw.single_pulse === true)
      else if (raw && typeof raw.requirements === "object" && Array.isArray(raw.seeds)) load(raw as unknown as typeof base)
      else throw new Error("not a bike spec or a study spec")
    } catch (err) {
      toast.error(`${file.name}: ${err instanceof Error ? err.message : "cannot read the file"}`)
    }
  }

  const ratios = v.speedMode === "sweep" ? count(v.ratios) : 1
  // the search runs once per ratio and seed, shared by the coolings; the finalists are rated per cooling
  const runs = ratios * count(v.seeds)
  // a magnetic-only study rates no finalist
  const ratings = v.magneticOnly ? 0 : ratios * Math.max(1, v.coolings.length) * (Number(v.finalists) || 0)
  // a magnetic-only design sweeps 5 stacks with coupled solves, which the stage-1 design time does not count
  const estimate = estimateText(runs, Number(v.shortlist) || 0, preset.design_seconds, ratings, preset.rating_seconds, v.magneticOnly)
  const budgetLine = `${v.designs} designs per run, ${seedWords(v.seeds)}, ${v.mesh}, ${v.magneticOnly ? `${v.finalists} finalists` : `rate top ${v.finalists}`}`
  const capMissing = !capReady(v)
  const e = (k: keyof StudyFormValues) => errors[k]

  return (
    <>
      <form ref={formRef} aria-labelledby={GENERATE_TITLE_ID} onSubmit={submit} noValidate className="flex flex-col gap-4">
        <div className="grid gap-4 md:grid-cols-2">
          <Field>
            <FieldLabel htmlFor="preset">Preset</FieldLabel>
            <Select value="bike" onValueChange={() => { load(preset.spec, true, preset.single_pulse) }}>
              <SelectTrigger id="preset" className="min-h-11 w-full"><SelectValue>Bike</SelectValue></SelectTrigger>
              <SelectContent><SelectGroup><SelectItem value="bike">Bike</SelectItem></SelectGroup></SelectContent>
            </Select>
          </Field>
          <Entry name="name" label="Name" numeric={false} value={v.name} error={e("name")} onChange={(x) => set("name", x)} />
        </div>

        <Card>
          <CardContent className="grid gap-4 md:grid-cols-2">
            <Field orientation="horizontal" className="min-h-11 items-start">
              <Switch id="magnetic-only" checked={v.magneticOnly} aria-describedby="magnetic-only-hint" onCheckedChange={(on) => set("magneticOnly", on)} />
              <div className="flex flex-col gap-1">
                <FieldLabel htmlFor="magnetic-only">Magnetic only</FieldLabel>
                <FieldDescription id="magnetic-only-hint">
                  {v.magneticOnly
                    ? "No heat rating. Designs are judged on mass, torque at base, power at top and ripple, with phase coupling; the finalists are spread over the best trade-offs and stay unrated."
                    : "The finalists get a heat rating for each cooling."}
                </FieldDescription>
              </div>
            </Field>
            {v.magneticOnly && (
              <Entry name="jLimit" label="Current-density cap (A/mm², RMS)" value={v.jLimit} error={e("jLimit")} onChange={(x) => set("jLimit", x)}
                hint="Required. It stands in for heat: no winding may carry more RMS current density. No default." />
            )}
            {v.magneticOnly && (
              <Field orientation="horizontal" className="min-h-11 items-start">
                <Switch id="single-pulse" checked={v.singlePulse} aria-describedby="single-pulse-hint" onCheckedChange={(on) => set("singlePulse", on)} />
                <div className="flex flex-col gap-1">
                  <FieldLabel htmlFor="single-pulse">Single pulse only</FieldLabel>
                  <FieldDescription id="single-pulse-hint">
                    {v.singlePulse
                      ? "Every stroke is a single pulse: each phase current falls to zero before the phase turns on again, so few phases conduct at once and the coupled check can settle."
                      : "Strokes may run in continuous conduction, with every phase on at once."}
                  </FieldDescription>
                </div>
              </Field>
            )}
          </CardContent>
        </Card>

        <div className="grid gap-4 md:grid-cols-2">
          <Section title="Load (hard minimum)">
            <Entry name="peakKw" label="Peak power" unit="kW" value={v.peakKw} error={e("peakKw")} onChange={(x) => set("peakKw", x)} />
            <Entry name="contKw" hint="Optional. Empty: no continuous power is required." label="Continuous power" unit="kW" value={v.contKw} error={e("contKw")} onChange={(x) => set("contKw", x)} />
            <Entry name="busV" hint="Optional. Empty: 400 V." label="Bus voltage" unit="V" value={v.busV} error={e("busV")} onChange={(x) => set("busV", x)} />
            <Entry name="maxBusV" hint="Optional. Sets the ripple limit. Empty: the bus voltage." label="Maximum bus voltage" unit="V" value={v.maxBusV} error={e("maxBusV")} onChange={(x) => set("maxBusV", x)} />
            <Entry name="phaseA" hint="Optional. Empty: the search runs in density mode." label="Phase current, at most" unit="A" value={v.phaseA} error={e("phaseA")} onChange={(x) => set("phaseA", x)} />
          </Section>

          <Section title="Box">
            <Entry name="odMm" hint="Optional." label="Outer diameter, at most" unit="mm" value={v.odMm} error={e("odMm")} onChange={(x) => set("odMm", x)} />
            <Entry name="lengthMm" hint="Optional." label="Total length, at most" unit="mm" value={v.lengthMm} error={e("lengthMm")} onChange={(x) => set("lengthMm", x)} />
            <FieldSet data-invalid={e("poleSets") ? true : undefined}>
              <FieldLegend variant="label">Pole sets</FieldLegend>
              <div className="flex flex-wrap gap-x-5">
                {POLE_SET_OPTIONS.map((o, n) => (
                  <Field key={o.label} orientation="horizontal" className="w-auto min-h-11 items-center">
                    <Checkbox
                      id={`pole-${n}`} checked={v.poleSets.includes(o.label)} aria-invalid={e("poleSets") ? true : undefined}
                      aria-describedby={e("poleSets") ? "pole-sets-error" : undefined}
                      onCheckedChange={(on) => set("poleSets", on ? [...v.poleSets, o.label] : v.poleSets.filter((l) => l !== o.label))}
                    />
                    <FieldLabel htmlFor={`pole-${n}`}>{o.label}</FieldLabel>
                  </Field>
                ))}
              </div>
              {e("poleSets") && <FieldError id="pole-sets-error">{e("poleSets")}</FieldError>}
            </FieldSet>
            <Field data-invalid={e("material") ? true : undefined}>
              <FieldLabel htmlFor="material">Material</FieldLabel>
              <Select value={v.material} onValueChange={(m) => m && set("material", m)}>
                <SelectTrigger id="material" className="min-h-11 w-full" aria-invalid={e("material") ? true : undefined}
                  aria-describedby={e("material") ? "material-error" : undefined}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {(materials.data?.map((m) => m.name) ?? [v.material]).map((n) => <SelectItem key={n} value={n}>{n}</SelectItem>)}
                  </SelectGroup>
                </SelectContent>
              </Select>
              {e("material") && <FieldError id="material-error">{e("material")}</FieldError>}
            </Field>
          </Section>

          <Section title="Speed">
            <RadioGroup aria-label="Speed mode" value={v.speedMode} onValueChange={(m) => set("speedMode", m as StudyFormValues["speedMode"])}
              className="flex flex-wrap gap-x-5">
              {([["sweep", "Ratio sweep"], ["one", "One speed"]] as const).map(([m, label]) => (
                <Field key={m} orientation="horizontal" className="w-auto min-h-11 items-center">
                  <RadioGroupItem id={`speed-${m}`} value={m} />
                  <FieldLabel htmlFor={`speed-${m}`}>{label}</FieldLabel>
                </Field>
              ))}
            </RadioGroup>
            {v.speedMode === "sweep" ? (
              <>
                <Entry name="wheelRpm" label="Wheel speed" unit="r/min" value={v.wheelRpm} error={e("wheelRpm")} onChange={(x) => set("wheelRpm", x)} />
                <Entry name="baseShare" label="Base speed share of top speed" value={v.baseShare} error={e("baseShare")} onChange={(x) => set("baseShare", x)} />
                <Entry name="ratios" label="Gear ratios" numeric={false} hint="Comma separated. One run per ratio."
                  value={v.ratios} error={e("ratios")} onChange={(x) => set("ratios", x)} />
              </>
            ) : (
              <>
                <Entry name="baseRpm" label="Base speed" unit="r/min" value={v.baseRpm} error={e("baseRpm")} onChange={(x) => set("baseRpm", x)} />
                <Entry name="topRpm" label="Top speed" unit="r/min" value={v.topRpm} error={e("topRpm")} onChange={(x) => set("topRpm", x)} />
              </>
            )}
          </Section>

          <Section title="Cooling">
            <FieldSet data-invalid={e("coolings") ? true : undefined}>
              <FieldLegend variant="label">{v.magneticOnly ? "Coolings" : "Coolings to rate"}</FieldLegend>
              {Object.entries(base.coolings).map(([name, setup], n) => {
                const t = coolingText(name, setup)
                const describedBy = [e("coolings") && "coolings-error", t.hint && `cooling-${n}-hint`].filter(Boolean).join(" ") || undefined
                return (
                  <Field key={name} orientation="horizontal" className="min-h-11 items-start">
                    <Checkbox id={`cooling-${n}`} checked={v.coolings.includes(name)} aria-invalid={e("coolings") ? true : undefined}
                      aria-describedby={describedBy}
                      onCheckedChange={(on) => set("coolings", on ? [...v.coolings, name] : v.coolings.filter((c) => c !== name))} />
                    <div className="flex flex-col gap-1">
                      <FieldLabel htmlFor={`cooling-${n}`}>{t.label}</FieldLabel>
                      {t.hint && <FieldDescription id={`cooling-${n}-hint`}>{t.hint}</FieldDescription>}
                    </div>
                  </Field>
                )
              })}
              {e("coolings") && <FieldError id="coolings-error">{e("coolings")}</FieldError>}
            </FieldSet>
          </Section>

          <Section title="Margin and budget" wide>
            <Field data-invalid={e("margin") ? true : undefined}>
              <MarginSlider value={v.margin} onChange={(m) => set("margin", m)} stackTarget={preset.stack_target} min={preset.resolved_margin}
                errorId={e("margin") ? "margin-error" : undefined} />
              {e("margin") && <FieldError id="margin-error">{e("margin")}</FieldError>}
            </Field>
            <Collapsible open={budgetOpen} onOpenChange={setBudgetOpen}>
              <CollapsibleTrigger render={<Button type="button" variant="outline" className="h-auto min-h-11 w-full justify-start whitespace-normal text-left" />}>
                {budgetLine}
              </CollapsibleTrigger>
              <CollapsibleContent>
                <FieldGroup className="grid gap-4 pt-4 md:grid-cols-3">
                  <Entry name="designs" label="Designs per run" value={v.designs} error={e("designs")} onChange={(x) => set("designs", x)} />
                  <Entry name="seeds" label="Seeds" numeric={false} hint="Comma separated." value={v.seeds} error={e("seeds")} onChange={(x) => set("seeds", x)} />
                  <Entry name="shortlist" label="Shortlist" value={v.shortlist} error={e("shortlist")} onChange={(x) => set("shortlist", x)} />
                  <Entry name="perPoleSet" hint="Optional. Empty: no cap." label="Per pole set" value={v.perPoleSet} error={e("perPoleSet")} onChange={(x) => set("perPoleSet", x)} />
                  <Entry name="finalists" label={v.magneticOnly ? "Finalists" : "Rate top"} value={v.finalists} error={e("finalists")} onChange={(x) => set("finalists", x)} />
                  <FieldSet data-invalid={e("mesh") ? true : undefined}>
                    <FieldLegend variant="label">Mesh</FieldLegend>
                    <RadioGroup aria-label="Mesh" aria-invalid={e("mesh") ? true : undefined} aria-describedby={e("mesh") ? "mesh-error" : undefined} value={v.mesh} onValueChange={(m) => set("mesh", m as StudyFormValues["mesh"])} className="flex gap-x-5">
                      {(["screening", "full"] as const).map((m) => (
                        <Field key={m} orientation="horizontal" className="w-auto min-h-11 items-center">
                          <RadioGroupItem id={`mesh-${m}`} value={m} />
                          <FieldLabel htmlFor={`mesh-${m}`}>{m}</FieldLabel>
                        </Field>
                      ))}
                    </RadioGroup>
                    {e("mesh") && <FieldError id="mesh-error">{e("mesh")}</FieldError>}
                  </FieldSet>
                </FieldGroup>
              </CollapsibleContent>
            </Collapsible>
          </Section>
        </div>

        <div className="sticky bottom-16 flex flex-wrap items-center justify-between gap-3 rounded-[10px] border border-border bg-card p-3 md:bottom-0">
          <div className="flex min-w-0 flex-col gap-1">
            <p className="num text-sm">{estimate}</p>
            {capMissing && <p id="generate-hint" className="text-sm text-muted-foreground">Enter the current-density cap to generate.</p>}
            {errors[""] && <FieldError>{errors[""]}</FieldError>}
          </div>
          <div className="flex gap-2">
            <Button type="button" variant="outline" className="min-h-11" onClick={() => fileRef.current?.click()}>Import setup</Button>
            <Button type="submit" className="min-h-11" disabled={busy || capMissing} aria-describedby={capMissing ? "generate-hint" : undefined}>Generate</Button>
          </div>
        </div>
      </form>
      <input ref={fileRef} type="file" accept=".json,application/json" hidden aria-label="Setup file"
        onChange={(ev) => { const f = ev.target.files?.[0]; ev.target.value = ""; if (f) void importSetup(f) }} />
    </>
  )
}
