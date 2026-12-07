import { CircleCheck, OctagonX, TriangleAlert } from "lucide-react"
import { useState } from "react"
import { Link } from "react-router"
import { useMonitor, type Monitor } from "@/api/monitor"
import { Button } from "@/components/ui/button"
import { CHIP_INTERVAL_MS, diskVerdict, machineVerdict, unitVerdict, worst, type Level } from "@/lib/monitor"
import { cn } from "@/lib/utils"

const ICON = { ok: CircleCheck, warn: TriangleAlert, critical: OctagonX }
const TONE: Record<Level, string> = { ok: "text-feasible", warn: "text-warn", critical: "text-destructive" }

export function ServerChip({ className }: { className?: string }) {
  const { data, isError } = useMonitor(CHIP_INTERVAL_MS)
  const [hist, setHist] = useState<{ cur?: Monitor; prev?: Monitor }>({})
  if (data && data !== hist.cur) setHist({ cur: data, prev: hist.cur })
  const prev = hist.cur === data ? hist.prev : undefined
  const verdict = data
    ? worst([...data.units.map((u) => unitVerdict(u, prev?.units.find((p) => p.name === u.name))), machineVerdict(data.machine), ...data.disks.map(diskVerdict)])
    : null
  const Icon = verdict ? ICON[verdict.level] : null
  const text = verdict ? `Server: ${verdict.word}` : isError ? "Server: no data" : "Server"
  return (
    <Button variant="ghost" className={cn("min-h-11 justify-start gap-2 px-3", className)} render={<Link to="/server" />}>
      {Icon && verdict && <Icon aria-hidden="true" className={TONE[verdict.level]} />}
      {text}
    </Button>
  )
}
