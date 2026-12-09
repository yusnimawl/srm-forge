import { useState } from "react"
import { Link } from "react-router"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { deleteStudy, useStudies, type StudySummaryOut } from "@/api/studies"
import { JobStatusBadge } from "@/components/run/RunProgress"
import { AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { errorMessage } from "@/lib/errorMessage"

const when = (iso: string) => new Date(iso).toLocaleString()
const origin = (s: StudySummaryOut) => (s.origin === "import" ? "Imported" : "Generated")

export function StudiesPage() {
  const qc = useQueryClient()
  const studies = useStudies(5000)
  const [target, setTarget] = useState<StudySummaryOut | null>(null)
  const remove = useMutation({
    mutationFn: (id: string) => deleteStudy(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["studies"] }),
    onError: (e) => toast.error(errorMessage(e)),   // 409: a study that is queued or running
  })
  const list = studies.data ?? []
  const del = (s: StudySummaryOut) => (
    <Button variant="outline" className="min-h-11 text-destructive" onClick={() => setTarget(s)}>
      Delete<span className="sr-only"> {s.name}</span>
    </Button>
  )

  return (
    <div className="flex flex-col gap-4">
      <title>Studies · SRM designer</title>
      <div className="flex items-center justify-between gap-2">
        <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Studies</h1>
        <Button className="min-h-11" render={<Link to="/generate" />}>Generate</Button>
      </div>
      {studies.isError && <p role="alert" className="text-destructive">Could not load the studies.</p>}
      {studies.isSuccess && list.length === 0 && (
        <div className="flex flex-col items-center gap-3 rounded-[10px] border border-border bg-card p-6 text-center">
          <p>No studies yet</p>
          <Button className="min-h-11" render={<Link to="/generate" />}>Generate</Button>
        </div>
      )}
      {list.length > 0 && (
        <>
          <div className="hidden md:block">
            <Table>
              <TableCaption className="sr-only">Studies</TableCaption>
              <TableHeader>
                <TableRow>
                  {["Name", "Status", "Origin", "Designs", "Feasible", "Rated", "Created"].map((h) => <TableHead key={h}>{h}</TableHead>)}
                  <TableHead><span className="sr-only">Actions</span></TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {list.map((s) => (
                  <TableRow key={s.id}>
                    <TableCell><Link to={`/studies/${s.id}`} className="underline underline-offset-4">{s.name}</Link></TableCell>
                    <TableCell><JobStatusBadge status={s.status} /></TableCell>
                    <TableCell>{origin(s)}</TableCell>
                    <TableCell className="num">{s.designs}</TableCell>
                    <TableCell className="num">{s.feasible}</TableCell>
                    <TableCell className="num">{s.rated}</TableCell>
                    <TableCell className="num text-muted-foreground">{when(s.created)}</TableCell>
                    <TableCell>{del(s)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="flex flex-col gap-2 md:hidden">
            {list.map((s) => (
              <li key={s.id} className="flex flex-col gap-2 rounded-[10px] border border-border bg-card p-3 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <Link to={`/studies/${s.id}`} className="font-medium underline underline-offset-4">{s.name}</Link>
                  <JobStatusBadge status={s.status} />
                </div>
                <p className="num text-muted-foreground">{origin(s)} · {s.designs} designs · {s.feasible} feasible · {s.rated} rated</p>
                <p className="num text-muted-foreground">{when(s.created)}</p>
                <div>{del(s)}</div>
              </li>
            ))}
          </ul>
        </>
      )}
      <AlertDialog open={target !== null} onOpenChange={(o) => !o && setTarget(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete {target?.name}?</AlertDialogTitle>
            <AlertDialogDescription>The study and its designs are removed from this server. This cannot be undone.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel autoFocus>Cancel</AlertDialogCancel>
            <Button variant="destructive" className="min-h-11" onClick={() => { if (target) remove.mutate(target.id); setTarget(null) }}>Delete</Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
