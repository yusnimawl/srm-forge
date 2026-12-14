import { useEffect, useMemo, useRef, useState } from "react"
import { useMutation } from "@tanstack/react-query"
import { ArrowDownNarrowWide, ArrowUpNarrowWide } from "lucide-react"
import { useNavigate, useParams } from "react-router"
import { toast } from "sonner"
import { openAsCase, useStudy } from "@/api/studies"
import { useStudyEvents } from "@/api/useStudyEvents"
import { CompareTable, COMPARE_MAX } from "@/components/generate/CompareTable"
import { DesignCard } from "@/components/generate/DesignCard"
import { DesignSheet } from "@/components/generate/DesignSheet"
import { GalleryPlots, goalsWithValues, type Ranges } from "@/components/generate/GalleryPlots"
import { GoalBackfill } from "@/components/generate/GoalBackfill"
import { ProgressStrip } from "@/components/generate/ProgressStrip"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { errorMessage } from "@/lib/errorMessage"
import {
  GOALS, GOAL_INFO, NO_RANGES, applyFilters, backfillable, goalLabel, hasGoals, latestByKey, openEach, openSummary, sortLines, updateCount,
  type BoostSpec, type Filters, type Goal, type SortKey,
} from "@/lib/study"

const SORTS: SortKey[] = ["mass", "torque", "power", "rated_peak"]
const GOAL_SORTS: SortKey[] = ["torque_base", "power_top", "ripple"]
/** The goals a study offers as plot axes: the first four always, the coupled ones when a line has them. */
const CLASSIC: Goal[] = ["mass", "torque", "power", "ripple"]
type Axes = { x: Goal; y: Goal; colour: Goal }
const CLASSIC_AXES: Axes = { x: "mass", y: "torque", colour: "power" }
const GOAL_AXES: Axes = { x: "mass", y: "torque_base", colour: "power_top" }
const MAGNETIC_NOTE = "Magnetic only: no heat rating, so no winner."
const ALL = "all"

function Pick({ id, label, value, options, onChange }: { id: string; label: string; value: string; options: [string, string][]; onChange: (v: string) => void }) {
  return (
    <div className="flex items-center gap-2 text-sm">
      <label htmlFor={id}>{label}</label>
      <Select value={value} onValueChange={(v) => v && onChange(v)}>
        <SelectTrigger id={id} className="min-h-11 w-auto min-w-28 text-base md:text-sm"><SelectValue>{options.find(([v]) => v === value)?.[1]}</SelectValue></SelectTrigger>
        <SelectContent><SelectGroup>{options.map(([v, t]) => <SelectItem key={v} value={v}>{t}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </div>
  )
}

/** A min and a max box per goal, in display units: the keyboard and touch path for the parallel-plot brushes. */
function RangesPopover({ goals, ranges, stage2, onChange }: {
  goals: Goal[]; ranges: Ranges; stage2: boolean; onChange: (g: Goal, r: [number, number] | null) => void
}) {
  const set = (g: Goal, side: 0 | 1, text: string) => {
    const cur = ranges[g] ?? [-Infinity, Infinity]
    const scale = GOAL_INFO[g].scale
    const v = text.trim() === "" ? (side === 0 ? -Infinity : Infinity) : Number(text) / scale
    if (Number.isNaN(v)) return
    const next: [number, number] = side === 0 ? [v, cur[1]] : [cur[0], v]
    onChange(g, next[0] === -Infinity && next[1] === Infinity ? null : next)
  }
  const shown = (g: Goal, side: 0 | 1) => {
    const v = ranges[g]?.[side]
    return v == null || !Number.isFinite(v) ? "" : String(Number((v * GOAL_INFO[g].scale).toPrecision(4)))
  }
  return (
    <Popover>
      <PopoverTrigger render={<Button variant="outline" className="min-h-11" />}>Ranges</PopoverTrigger>
      <PopoverContent className="flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-3">
        {goals.map((g) => (
          <div key={g} className="grid grid-cols-[5rem_1fr_1fr] items-center gap-2 text-sm">
            <span>{goalLabel(g, stage2)}{GOAL_INFO[g].unit && ` (${GOAL_INFO[g].unit})`}</span>
            {([0, 1] as const).map((side) => (
              <Input key={side} type="number" inputMode="decimal" className="min-h-11 text-base md:text-sm" aria-label={`${goalLabel(g, stage2)} ${side === 0 ? "minimum" : "maximum"}`}
                value={shown(g, side)} onChange={(e) => set(g, side, e.target.value)} />
            ))}
          </div>
        ))}
        <Button variant="ghost" className="min-h-11 self-start" onClick={() => goals.forEach((g) => onChange(g, null))}>Clear ranges</Button>
      </PopoverContent>
    </Popover>
  )
}

export function StudyPage() {
  const { id = "" } = useParams()
  const navigate = useNavigate()
  const ev = useStudyEvents(id)
  const [polling, setPolling] = useState(false)
  const study = useStudy(id, ev.job?.active || polling ? 5000 : undefined)
  const backfillActive = !!study.data?.backfill_job?.active
  useEffect(() => setPolling(backfillActive), [backfillActive])
  // a resume (here or on the Runs page) gives the study a new job after the stream ended: follow that one
  const studyJob = study.data?.job?.id
  const { reopen } = ev
  useEffect(() => { if (studyJob && ev.job && studyJob !== ev.job.id) reopen() }, [studyJob, ev.job, reopen])
  const [filters, setFilters] = useState<Filters>({ feasible: false, rated: false, poleSet: ALL, ratio: ALL, ranges: NO_RANGES })
  const [sort, setSort] = useState<SortKey>("mass")
  const [asc, setAsc] = useState(true)
  const [picked, setPicked] = useState<Axes | null>(null)   // null: the default axes of the study's lines
  const [mode, setMode] = useState<"scatter" | "parallel">("scatter")
  const [held, setHeld] = useState<typeof ev.lines | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [sheetKey, setSheetKey] = useState<string | null>(null)
  const [sheetOpen, setSheetOpen] = useState(false)   // the sheet stays mounted when closed so focus returns to the card button
  const openSheet = (key: string) => { setSheetKey(key); setSheetOpen(true) }
  const [compare, setCompare] = useState(false)

  const all = useMemo(() => latestByKey(held ?? ev.lines), [held, ev.lines])
  const updates = held ? updateCount(held, ev.lines) : 0
  const shown = useMemo(() => sortLines(applyFilters(all, filters), sort, asc), [all, filters, sort, asc])
  // the parallel plot keeps every line the other filters pass, so a brush greys nothing out and the axes keep their scale
  const unranged = useMemo(() => applyFilters(all, { ...filters, ranges: NO_RANGES }), [all, filters])
  const goals = useMemo(() => goalsWithValues(all), [all])
  const goalStudy = useMemo(() => all.some(hasGoals), [all])
  const axes = picked ?? (goalStudy ? GOAL_AXES : CLASSIC_AXES)
  const setAxes = (f: (a: Axes) => Axes) => setPicked(f(axes))
  const magnetic = study.data?.spec?.rate === false || all.some((l) => !!l.magnetic_only)
  const magneticNotes = [...new Set((study.data?.winners ?? []).flatMap((w) => w.notes).filter((t) => t.startsWith("magnetic only")))]
  const backfill = study.data?.backfill_job
  const canBackfill = study.data?.status === "done" && !!study.data.spec
  // counted on the lines as they are, not the paused ones
  const live = useMemo(() => latestByKey(ev.lines), [ev.lines])
  const backfillTodo = live.filter(backfillable).length
  const backfillFilled = live.filter((l) => !!l.backfilled).length
  // a backfill rewrites lines in place, which the stream does not send again: load them again once per finished job,
  // whatever way it ended (a cancel or a failure keeps what was written) and also when it is first seen finished
  const backfillKey = backfill && !backfill.active ? `${backfill.id}:${backfill.status}` : null
  const reloaded = useRef<string | null>(null)
  const { reload } = ev
  useEffect(() => {
    if (backfillKey === null || reloaded.current === backfillKey) return
    reloaded.current = backfillKey
    reload()
  }, [backfillKey, reload])
  const poleSets = [...new Set(all.map((l) => l.pole_set).filter((p): p is string => !!p))].sort()
  const ratios = [...new Set(all.map((l) => l.ratio).filter((r): r is number => r != null))].sort((a, b) => a - b)
  const chosen = all.filter((l) => selected.includes(l.key))
  const hasSpec = !study.data || !!study.data.spec
  const boost = (study.data?.spec?.requirements as { boost?: BoostSpec } | undefined)?.boost
  const name = study.data?.name ?? "Study"
  const sheetLine = all.find((l) => l.key === sheetKey)

  const select = (key: string, on: boolean) => {
    if (on && selected.length >= COMPARE_MAX) return toast.error(`Compare takes up to ${COMPARE_MAX} designs`)
    setSelected((s) => (on ? [...s, key] : s.filter((k) => k !== key)))
  }
  const cases = useMutation({
    mutationFn: () => openEach(chosen, (k) => openAsCase(id, k), errorMessage),
    onSuccess: (r) => {
      const text = openSummary(chosen.length, r)
      if (r.failed.length) toast.error(text)
      else toast.success(text)
      if (r.opened > 0) navigate("/cases")
    },
  })
  const brush = (changed: Partial<Ranges>) => setFilters((f) => ({ ...f, ranges: { ...f.ranges, ...changed } }))
  const goalOptions = GOALS.filter((g) => CLASSIC.includes(g) || goals.includes(g)).map((g) => [g, goalLabel(g, goalStudy)] as [string, string])
  const sortLabel = (k: SortKey) => (k === "rated_peak" ? "Rated peak kW/kg" : goalLabel(k, goalStudy))
  const sorts = [...SORTS.filter((k) => !(magnetic && k === "rated_peak")), ...(goalStudy ? GOAL_SORTS : [])].map((k) => [k, sortLabel(k)] as [string, string])

  return (
    <div className="flex flex-col gap-4">
      <title>{`${name} · Study · SRM designer`}</title>
      <h1 className="text-xl font-semibold tracking-tight">{name}</h1>
      {study.isError && <p role="alert" className="text-sm text-destructive">{errorMessage(study.error)}</p>}
      {study.data?.origin !== "import" && <ProgressStrip job={ev.job} studyId={id} studyName={name} spec={study.data?.spec} magnetic={magnetic} />}
      {magnetic && (
        <p role="note" className="text-sm text-muted-foreground">
          {magneticNotes.length ? magneticNotes.map((t) => t.charAt(0).toUpperCase() + t.slice(1)).join(" ") : MAGNETIC_NOTE}
        </p>
      )}
      <GoalBackfill studyId={id} job={backfill} canStart={canBackfill} todo={backfillTodo} filled={backfillFilled} />

      <search className="flex flex-wrap items-center gap-x-4 gap-y-2" aria-label="Filter designs">
        <label className="flex min-h-11 items-center gap-2 text-sm"><Checkbox checked={filters.feasible} onCheckedChange={(v) => setFilters((f) => ({ ...f, feasible: v === true }))} />Feasible only</label>
        {!magnetic && <label className="flex min-h-11 items-center gap-2 text-sm"><Checkbox checked={filters.rated} onCheckedChange={(v) => setFilters((f) => ({ ...f, rated: v === true }))} />Rated only</label>}
        <Pick id="f-pole" label="Pole set" value={filters.poleSet} options={[[ALL, "All"], ...poleSets.map((p) => [p, p] as [string, string])]} onChange={(v) => setFilters((f) => ({ ...f, poleSet: v }))} />
        <Pick id="f-ratio" label="Ratio" value={String(filters.ratio)} options={[[ALL, "All"], ...ratios.map((r) => [String(r), String(r)] as [string, string])]} onChange={(v) => setFilters((f) => ({ ...f, ratio: v === ALL ? ALL : Number(v) }))} />
        <Pick id="f-sort" label="Sort" value={sort} options={sorts} onChange={(v) => setSort(v as SortKey)} />
        <Button variant="outline" className="min-h-11" onClick={() => setAsc((a) => !a)}>
          {asc ? <ArrowUpNarrowWide data-icon="inline-start" /> : <ArrowDownNarrowWide data-icon="inline-start" />}{asc ? "Low first" : "High first"}
        </Button>
        <RangesPopover goals={goals} ranges={filters.ranges} stage2={goalStudy} onChange={(g, r) => brush({ [g]: r })} />
        <p role="status" className="num text-sm text-muted-foreground">{shown.length} of {all.length} shown</p>
      </search>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Pick id="p-x" label="x" value={axes.x} options={goalOptions} onChange={(v) => setAxes((a) => ({ ...a, x: v as Goal }))} />
        <Pick id="p-y" label="y" value={axes.y} options={goalOptions} onChange={(v) => setAxes((a) => ({ ...a, y: v as Goal }))} />
        <Pick id="p-c" label="colour" value={axes.colour} options={goalOptions} onChange={(v) => setAxes((a) => ({ ...a, colour: v as Goal }))} />
        <ToggleGroup value={[mode]} onValueChange={(v) => v[0] && setMode(v[0] as "scatter" | "parallel")} variant="outline" aria-label="Plot type">
          <ToggleGroupItem value="scatter" className="min-h-11">Scatter</ToggleGroupItem>
          <ToggleGroupItem value="parallel" className="min-h-11">Parallel</ToggleGroupItem>
        </ToggleGroup>
      </div>
      <GalleryPlots lines={mode === "parallel" ? sortLines(unranged, sort, asc) : shown} ranges={filters.ranges} {...axes} mode={mode} selected={new Set(selected)} onBrush={brush} onPick={openSheet} />

      <div className="flex items-center justify-between gap-2">
        <h2 className="text-base font-semibold">Designs</h2>
        <Button variant="outline" className="min-h-11" onClick={() => setHeld(held ? null : ev.lines)}>
          {held ? `Show ${updates} ${updates === 1 ? "update" : "updates"}` : "Pause updates"}
        </Button>
      </div>
      {ev.lines.length === 0 && <p className="text-sm text-muted-foreground">No designs yet.</p>}
      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {shown.map((l) => (
          <DesignCard key={l.key} studyId={id} line={l} boost={boost} selected={selected.includes(l.key)} onSelect={(on) => select(l.key, on)} onOpen={() => openSheet(l.key)} />
        ))}
      </ul>

      {selected.length > 0 && (
        <div role="group" aria-label="Selected designs" className="sticky bottom-16 z-30 flex flex-wrap items-center gap-2 rounded-[10px] border border-border-strong bg-card p-3 md:bottom-0">
          <p role="status" className="num mr-auto text-sm">{selected.length} of {COMPARE_MAX} selected</p>
          <Button className="min-h-11" disabled={chosen.length < 1} onClick={() => setCompare(true)}>Compare</Button>
          <Button variant="outline" className="min-h-11" disabled={!hasSpec || cases.isPending} onClick={() => cases.mutate()}>Open as cases</Button>
          <Button variant="ghost" className="min-h-11" onClick={() => setSelected([])}>Clear</Button>
          {!hasSpec && <p className="w-full text-sm text-muted-foreground">This imported study has no spec</p>}
        </div>
      )}

      <Dialog open={compare} onOpenChange={setCompare}>
        <DialogContent className="max-h-[90svh] w-[calc(100vw-1rem)] max-w-4xl overflow-y-auto">
          <DialogTitle>Compare designs</DialogTitle>
          <DialogDescription className="sr-only">The selected designs side by side</DialogDescription>
          <CompareTable lines={chosen} />
        </DialogContent>
      </Dialog>
      {sheetLine && <DesignSheet studyId={id} hasSpec={hasSpec} boost={boost} line={sheetLine} open={sheetOpen} onOpenChange={setSheetOpen} />}
    </div>
  )
}
