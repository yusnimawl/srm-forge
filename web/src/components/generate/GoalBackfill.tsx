import { useMutation, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import type { JobOut } from "@/api/client"
import { backfillStudy, cancelStudy } from "@/api/studies"
import { JobStatusBadge } from "@/components/run/RunProgress"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/errorMessage"

const designs = (n: number) => `${n} ${n === 1 ? "design" : "designs"}`

/** Adds the goal values (torque at base, power at top and ripple, with phase coupling) to the lines of a finished study
 *  that lack them, from its cached maps. `todo` counts the designs a backfill would try (ok, with a winding and a
 *  stack), `filled` the designs that have backfilled values; `canStart` is a finished study with a spec. `job` is the
 *  latest backfill job: while it runs it can be cancelled, and after a done backfill the designs still without goal
 *  values are not offered again, since their maps or designs no longer match. Hidden when there is nothing to say. */
export function GoalBackfill({ studyId, job, canStart, todo, filled }: {
  studyId: string; job: JobOut | null | undefined; canStart: boolean; todo: number; filled: number
}) {
  const qc = useQueryClient()
  const refresh = () => qc.invalidateQueries({ queryKey: ["study", studyId] })
  const start = useMutation({ mutationFn: () => backfillStudy(studyId), onSuccess: refresh, onError: (e) => toast.error(errorMessage(e)) })
  const cancel = useMutation({ mutationFn: () => cancelStudy(studyId), onSuccess: refresh, onError: (e) => toast.error(errorMessage(e)) })
  const active = !!job?.active
  const done = job?.status === "done"
  const offer = canStart && todo > 0 && !done && !active
  if (!active && !offer && !done) return null
  const p = (job?.progress ?? {}) as { points_done?: number; points_total?: number }
  const count = p.points_total ? ` ${p.points_done ?? 0} of ${p.points_total} lines` : " starting"
  const text = active
    ? `Adding goal values:${count}`
    : offer
      ? `${designs(todo)} ${todo === 1 ? "has" : "have"} no goal values (torque at base, power at top and ripple, with phase coupling). This adds them from the cached maps; no map is solved.`
      : todo > 0
        ? `Goal values added to ${designs(filled)}. ${designs(todo)} could not get them: the map is no longer cached, or the design or winding no longer matches.`
        : `Goal values added to ${designs(filled)}.`
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-[10px] border border-border bg-card p-3">
      {(offer || active) && (
        <Button variant="outline" className="min-h-11" disabled={active || start.isPending} onClick={() => start.mutate()}>Add goal values</Button>
      )}
      {active && <Button variant="outline" className="min-h-11" disabled={cancel.isPending} onClick={() => cancel.mutate()}>Cancel</Button>}
      {job && <JobStatusBadge status={job.status} />}
      <p role="status" className="num text-sm text-muted-foreground">{text}</p>
    </div>
  )
}
