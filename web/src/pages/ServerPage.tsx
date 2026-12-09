import { CircleCheck, OctagonX, TriangleAlert } from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"
import { useMonitor, type DiskOut, type LaneOut, type MachineOut, type Monitor, type UnitOut } from "@/api/monitor"
import { LimitMeter } from "@/components/monitor/LimitMeter"
import { jobHref } from "@/components/run/QueuePanel"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  PAGE_INTERVAL_MS, cpuPercent, diskVerdict, gib, machineVerdict, memoryUsed, unitVerdict, type Level, type Verdict,
} from "@/lib/monitor"

const ICON = { ok: CircleCheck, warn: TriangleAlert, critical: OctagonX }
const TONE: Record<Level, string> = { ok: "text-feasible", warn: "text-warn", critical: "text-destructive" }

const clock = (ms: number) => new Date(ms).toLocaleTimeString("en-GB")

function VerdictMark({ v }: { v: Verdict }) {
  const Icon = ICON[v.level]
  return (
    <span className="flex items-center gap-1.5 text-sm">
      <Icon aria-hidden="true" className={`size-4 ${TONE[v.level]}`} />
      {v.word}
    </span>
  )
}

function Section({ title, sub, verdict, children }: { title: string; sub?: string; verdict: Verdict; children: React.ReactNode }) {
  return (
    <section>
      <Card>
        <CardHeader>
          <CardTitle className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="min-w-0 break-all font-medium">
              {title}
              {sub && <span className="ml-2 text-[13px] font-normal text-muted-foreground">{sub}</span>}
            </h2>
            <VerdictMark v={verdict} />
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">{children}</CardContent>
      </Card>
    </section>
  )
}

function laneText(l: LaneOut): string {
  if (!l.job) return "idle"
  return l.job.progress?.step ? `${l.job.kind} · ${l.job.progress.step}` : l.job.kind
}

function Lanes({ lanes }: { lanes: LaneOut[] }) {
  return (
    <ul className="flex flex-col gap-1 text-sm">
      {lanes.map((l) => (
        <li key={l.lane} className="flex flex-wrap gap-x-3">
          <span className="w-14 text-muted-foreground">{l.lane}</span>
          {l.job ? (
            <Link to={l.study_id ? `/studies/${l.study_id}` : jobHref(l.job)} className="underline-offset-2 hover:underline">
              {laneText(l)}
            </Link>
          ) : (
            <span>idle</span>
          )}
          {l.queued > 0 && <span className="text-muted-foreground">{l.queued} queued</span>}
        </li>
      ))}
    </ul>
  )
}

function UnitCard({ u, prev, cpus, seconds, lanes }: {
  u: UnitOut; prev?: UnitOut; cpus: number; seconds: number; lanes?: LaneOut[]
}) {
  const verdict = unitVerdict(u, prev)
  const soft = u.memory_high_bytes
  const hard = u.memory_max_bytes
  const cpu = prev && u.cpu_usage_usec != null && prev.cpu_usage_usec != null
    ? cpuPercent(prev.cpu_usage_usec, u.cpu_usage_usec, seconds, cpus) : null
  const scale = hard ?? soft
  const used = memoryUsed(u)
  const valueText = soft != null
    ? `${gib(used)} of ${gib(soft)} soft limit${hard != null ? `, hard limit ${gib(hard)}` : ""}`
    : gib(used)
  return (
    <Section title={u.name} sub={u.own ? "this web app and its studies" : undefined} verdict={verdict}>
      <LimitMeter
        label="Memory" value={used} max={scale ?? Math.max(used, 1)} level={verdict.level}
        valueText={valueText}
        ticks={[...(soft != null ? [{ at: soft, label: `soft ${gib(soft)}` }] : []),
          ...(hard != null ? [{ at: hard, label: `hard ${gib(hard)}` }] : [])]}
      />
      <p className="num text-[13px] text-muted-foreground">
        {u.file_bytes != null && <>cache {gib(u.file_bytes)} · </>}peak {gib(u.memory_peak_bytes)} · soft-limit hits {u.soft_hits ?? "–"} · hard-limit hits {u.hard_hits ?? "–"} ·
        kills {u.oom_kills ?? "–"} · swap {gib(u.swap_bytes)} of {gib(u.swap_max_bytes)} · CPU{" "}
        {cpu == null ? "–" : `${cpu.toFixed(0)} %`}
      </p>
      {lanes && <Lanes lanes={lanes} />}
    </Section>
  )
}

function MachineCard({ m }: { m: MachineOut }) {
  const used = m.memory_total_bytes - m.memory_available_bytes
  const swapUsed = m.swap_total_bytes - m.swap_free_bytes
  return (
    <Section title="Machine" verdict={machineVerdict(m)}>
      <LimitMeter
        label="Memory" value={used} max={m.memory_total_bytes} ticks={[]}
        level={machineVerdict(m).level} valueText={`${gib(used)} of ${gib(m.memory_total_bytes)} used`}
      />
      <LimitMeter
        label="Swap" value={swapUsed} max={Math.max(m.swap_total_bytes, 1)} ticks={[]} level="ok"
        valueText={`${gib(swapUsed)} of ${gib(m.swap_total_bytes)} used`}
      />
      <p className="num text-[13px] text-muted-foreground">
        load {m.load_1m.toFixed(1)} on {m.cpus} cores · 5 min {m.load_5m.toFixed(1)} · 15 min {m.load_15m.toFixed(1)}
      </p>
    </Section>
  )
}

function DiskCard({ d }: { d: DiskOut }) {
  const v = diskVerdict(d)
  const stop = d.stop_bytes
  return (
    <Section title={`Disk · ${d.labels.join(" and ")}`} verdict={v}>
      <LimitMeter
        label="Free" value={d.free_bytes} max={d.total_bytes} level={v.level}
        valueText={`${gib(d.free_bytes)} free of ${gib(d.total_bytes)}`}
        ticks={stop != null ? [{ at: stop, label: `stop line ${gib(stop)}` }] : []}
      />
      {stop != null && <p className="text-[13px] text-muted-foreground">The search stops below {gib(stop)} free.</p>}
    </Section>
  )
}

/** The verdicts of one snapshot by unit name, for the one-line change announcement. */
function verdicts(cur: Monitor, prev?: Monitor): Record<string, string> {
  const out: Record<string, string> = {}
  for (const u of cur.units) out[u.name] = unitVerdict(u, prev?.units.find((p) => p.name === u.name)).word
  out.Machine = machineVerdict(cur.machine).word
  cur.disks.forEach((d) => { out[`Disk ${d.labels.join(" and ")}`] = diskVerdict(d).word })
  return out
}

export function ServerPage() {
  const [paused, setPaused] = useState(false)
  const [frozen, setFrozen] = useState<{ data: Monitor; at: number } | null>(null)
  const q = useMonitor(PAGE_INTERVAL_MS, paused)
  const shown = paused && frozen ? frozen.data : q.data
  const shownAt = paused && frozen ? frozen.at : q.dataUpdatedAt

  const [hist, setHist] = useState<{ cur?: Monitor; prev?: Monitor; said: string }>({ said: "" })
  if (shown && shown !== hist.cur) {
    const before = hist.cur ? verdicts(hist.cur, hist.prev) : null
    const now = verdicts(shown, hist.cur)
    const changed = before ? Object.keys(now).filter((k) => before[k] !== undefined && before[k] !== now[k]) : []
    setHist({ cur: shown, prev: hist.cur, said: changed.map((k) => `${k}: ${now[k]}`).join(". ") })
  }
  const prev = hist.cur === shown ? hist.prev : undefined
  const seconds = shown && prev ? shown.sampled_at - prev.sampled_at : 0

  const togglePause = () => {
    if (!paused && q.data) setFrozen({ data: q.data, at: q.dataUpdatedAt })
    setPaused(!paused)
  }
  const own = shown?.units.find((u) => u.own)

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <title>Server · SRM designer</title>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Server</h1>
          {q.isError ? (
            <p className="flex items-center gap-1.5 text-sm text-warn">
              <TriangleAlert aria-hidden="true" className="size-4" />
              Not updated since {shownAt ? clock(shownAt) : "the page opened"}. The server did not answer.
            </p>
          ) : (
            shown && <p className="num text-sm text-muted-foreground">updated {clock(shownAt)}</p>
          )}
        </div>
        <Button variant="outline" className="min-h-11" onClick={togglePause}>
          {paused ? "Resume updates" : "Pause updates"}
        </Button>
      </div>
      <div role="status" className="sr-only">{hist.said}</div>
      {shown && (
        <>
          {shown.units.map((u) => (
            <UnitCard
              key={u.name} u={u} cpus={shown.machine.cpus} seconds={seconds}
              prev={prev?.units.find((p) => p.name === u.name)} lanes={u === own ? shown.lanes : undefined}
            />
          ))}
          <MachineCard m={shown.machine} />
          {shown.disks.map((d) => <DiskCard key={d.labels.join("|")} d={d} />)}
        </>
      )}
    </div>
  )
}
