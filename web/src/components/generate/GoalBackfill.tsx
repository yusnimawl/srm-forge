import { useMutation, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import type { JobOut } from "@/api/client"
import { backfillStudy } from "@/api/studies"
import { JobStatusBadge } from "@/components/run/RunProgress"
import { Button } from "@/components/ui/button"
import { errorMessage } from "@/lib/errorMessage"

/** Adds the goal values to the old lines of a finished study from its cached maps. `canStart` is a finished study with
 *  a spec and lines without the goal values; `job` is its latest backfill job. Hidden when neither applies. */
export function GoalBackfill({ studyId, job, canStart }: { studyId: string; job: JobOut | null | undefined; canStart: boolean }) {
  const qc = useQueryClient()
  const start = useMutation({
    mutationFn: () => backfillStudy(studyId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["study", studyId] }),
    onError: (e) => toast.error(errorMessage(e)),
  })
  const active = !!job?.active
  if (!canStart && !active) return null
  const p = (job?.progress ?? {}) as { points_done?: number; points_total?: number }
  const count = active && p.points_total ? ` ${p.points_done ?? 0} of ${p.points_total} lines` : ""
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-[10px] border border-border bg-card p-3">
      <Button variant="outline" className="min-h-11" disabled={active || start.isPending} onClick={() => start.mutate()}>Add goal values</Button>
      {job && <JobStatusBadge status={job.status} />}
      <p role="status" className="num text-sm text-muted-foreground">
        {active ? `Adding goal values:${count || " starting"}` : "Some designs were made before the goal values existed. This adds them from the cached maps; no map is solved."}
      </p>
    </div>
  )
}
