import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "react-router"
import { toast } from "sonner"
import { ApiError, type JobOut } from "@/api/client"
import { cancelStudy, createStudy, resumeStudy, type StudySpec } from "@/api/studies"
import { MotorDiagram } from "@/components/candidate/MotorDiagram"
import { SrmSpinner } from "@/components/brand/SrmSpinner"
import { JobStatusBadge } from "@/components/run/RunProgress"
import { Button } from "@/components/ui/button"
import { Progress, ProgressValue } from "@/components/ui/progress"
import { errorMessage } from "@/lib/errorMessage"
import { fmtAbout } from "@/lib/steps"

type RunKey = { ratio: number; cooling: string; seed: number }
type Current = { machine?: { n_stator_poles?: number; n_rotor_poles?: number } }

const RESUMABLE = ["interrupted", "cancelled", "failed"]

/** The live state of a study's job: status, run key, counts, time left and the design being mapped. A magnetic-only
 *  study rates nothing, so it shows no rating count. */
export function ProgressStrip({ job, studyId, studyName, spec, magnetic = false }: {
  job: JobOut | null; studyId: string; studyName: string; spec?: StudySpec | null; magnetic?: boolean
}) {
  const [offerCopy, setOfferCopy] = useState(false)
  const qc = useQueryClient()
  const navigate = useNavigate()
  const done = () => qc.invalidateQueries({ queryKey: ["study", studyId] })
  const cancel = useMutation({ mutationFn: () => cancelStudy(studyId), onSuccess: done, onError: (e) => toast.error(errorMessage(e)) })
  const resume = useMutation({
    mutationFn: () => resumeStudy(studyId),
    onSuccess: done,
    onError: (e) => {
      // a changed spec or version cannot continue the old output: offer a fresh study with the same spec
      if (e instanceof ApiError && typeof e.detail === "string" && e.detail.includes("run_hash")) setOfferCopy(true)
      else toast.error(errorMessage(e))
    },
  })
  const copy = useMutation({
    mutationFn: () => createStudy({ ...spec!, name: `${studyName} (copy)` }),
    onSuccess: (c) => navigate(`/studies/${c.study_id}`),
    onError: (e) => toast.error(errorMessage(e)),
  })

  if (!job) return <div className="rounded-[10px] border border-border bg-card p-3 text-sm text-muted-foreground">This study has no job.</div>
  const p = (job.progress ?? {}) as Record<string, unknown>
  const key = p.run_key as RunKey | undefined
  const current = (p.current_design as Current | null | undefined)?.machine
  const dd = Number(p.designs_done ?? 0)
  const dt = Number(p.designs_total ?? 0)
  const eta = typeof p.eta_s === "number" ? p.eta_s : null
  const pole = current ? `${current.n_stator_poles}/${current.n_rotor_poles}` : null

  return (
    <div className="flex flex-col gap-2 rounded-[10px] border border-border bg-card p-3 md:sticky md:top-0 md:z-30">
      <div className="flex flex-wrap items-center gap-2">
        <JobStatusBadge status={job.status} />
        {key && <span className="num text-sm">{`ratio ${key.ratio} · ${key.cooling} · seed ${key.seed}`}</span>}
        <div className="ml-auto flex flex-wrap gap-2">
          {job.active && <Button variant="outline" className="min-h-11" disabled={cancel.isPending} onClick={() => cancel.mutate()}>Cancel</Button>}
          {RESUMABLE.includes(job.status) && <Button variant="outline" className="min-h-11" disabled={resume.isPending} onClick={() => resume.mutate()}>Resume</Button>}
          {offerCopy && spec && <Button className="min-h-11" disabled={copy.isPending} onClick={() => copy.mutate()}>Copy as new study</Button>}
        </div>
      </div>
      {offerCopy && <p role="status" className="text-sm text-muted-foreground">This study cannot continue: its spec or the program version changed since the first designs were made. Copy it as a new study to run it again.</p>}
      <p aria-live="polite" className="num text-sm">{magnetic ? `designs ${dd}/${dt}` : `designs ${dd}/${dt} · rated ${Number(p.rated_done ?? 0)}/${Number(p.rated_total ?? 0)}`}</p>
      <Progress value={dt > 0 ? dd : null} max={Math.max(dt, 1)} aria-label="Designs done" getAriaValueText={() => `${dd} of ${dt}`}>
        <ProgressValue>{() => `${dd} of ${dt}`}</ProgressValue>
      </Progress>
      {eta !== null && job.active && <p className="text-sm text-muted-foreground">{fmtAbout(eta)} left</p>}
      {job.active && pole && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <SrmSpinner size={20} label="Mapping" />
          <span>Now mapping: {pole}</span>
          <span aria-hidden="true"><MotorDiagram machine={current!} compact /></span>
        </div>
      )}
    </div>
  )
}
