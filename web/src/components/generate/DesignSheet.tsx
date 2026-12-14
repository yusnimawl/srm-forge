import { useMutation } from "@tanstack/react-query"
import { CircleCheck, CircleX } from "lucide-react"
import { useNavigate } from "react-router"
import { toast } from "sonner"
import { apiBlob } from "@/api/client"
import { openAsCase } from "@/api/studies"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { errorMessage } from "@/lib/errorMessage"
import { download } from "@/lib/exports"
import { fmt } from "@/lib/format"
import { MAGNETIC_CHIP, bindingText, boostText, cardNumbers, designName, goalNotes, goalRows, hasGoals, type BoostSpec, type Line } from "@/lib/study"
import { outlineUrl } from "./DesignCard"
import { NOTE } from "./GalleryPlots"

const dash = (v: number | null | undefined) => (v == null ? "–" : fmt(v))
const list = (v: string[] | null | undefined) => (v && v.length ? v.join(", ") : "none")

/** One design in full. Export setup, Export DXF and Open as case live here, not in the selection bar. */
export function DesignSheet({ studyId, hasSpec, line, boost, open, onOpenChange }: {
  studyId: string; hasSpec: boolean; boost?: BoostSpec; line: Line; open: boolean; onOpenChange: (open: boolean) => void
}) {
  const navigate = useNavigate()
  const base = `/api/studies/${studyId}/designs/${encodeURIComponent(line.key)}`
  const exportFile = useMutation({
    mutationFn: async (kind: "setup" | "dxf") => download(kind === "setup" ? `${line.key}.srm-setup.json` : `${line.key}.dxf`, await apiBlob(`${base}/${kind}`)),
    onError: (e) => toast.error(errorMessage(e)),
  })
  const open_ = useMutation({
    mutationFn: () => openAsCase(studyId, line.key),
    onSuccess: (c) => navigate(`/cases/${c.id}`),
    onError: (e) => toast.error(errorMessage(e)),
  })
  const n = cardNumbers(line)
  const rated: [string, string][] = line.magnetic_only ? [] : [
    ["Rated continuous", `${dash(line.rated_continuous_kw_per_kg)} kW/kg`], ["Rated peak", `${dash(line.rated_peak_kw_per_kg)} kW/kg`],
  ]
  const numbers: [string, string][] = [
    ["OD×stack", `${n.od_mm}×${n.stack_mm} mm`], ["Mass", `${n.mass_kg} kg`],
    [hasGoals(line) ? "Torque, uncoupled" : "Torque", `${n.torque_nm} N·m`], [hasGoals(line) ? "Power, uncoupled" : "Power", `${n.power_kw} kW`],
    ...goalRows(line), ["Ripple", n.ripple], ...rated,
    ["Torque ratio", dash(line.torque_ratio)], ["Power ratio", dash(line.power_ratio)], ["Length", `${dash(line.length_m == null ? null : line.length_m * 1e3)} mm`],
    ...(line.magnetic_only ? [] : [["Thermal headroom", `${dash(line.thermal_headroom_k)} K`], ["Heat proxy", `${dash(line.continuous_loss_w_per_kg)} W/kg`]] as [string, string][]),
  ]
  const notes = goalNotes(line)
  const w = line.winding ?? {}
  const losses = (line.loss_points ?? []) as { rpm?: number; torque_nm?: number; iron_w?: number; copper_w?: number; mechanical_w?: number }[]
  const noSpec = !hasSpec
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="right" className="data-[side=right]:w-full data-[side=right]:sm:max-w-lg overflow-y-auto">
        <SheetHeader>
          <SheetTitle>{designName(line)} <span className="num font-normal text-muted-foreground">({line.key})</span></SheetTitle>
          <SheetDescription className="flex flex-wrap items-center gap-2">
            <Badge variant={line.feasible ? "ok" : "outline"}>
              {line.feasible ? <CircleCheck data-icon="inline-start" /> : <CircleX data-icon="inline-start" />}
              {line.feasible ? "Feasible" : "Infeasible"}
            </Badge>
            {line.magnetic_only && <Badge variant="outline">{MAGNETIC_CHIP}</Badge>}
            {bindingText(line)}
          </SheetDescription>
        </SheetHeader>
        <div className="flex flex-col gap-4 px-4">
          <img width={200} height={200} src={outlineUrl(studyId, line.key)} alt={`${line.pole_set ?? "unknown"} lamination`} className="size-48 self-center object-contain" />
          <dl className="num grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            {numbers.map(([k, v]) => <div key={k} className="contents"><dt className="text-muted-foreground">{k}</dt><dd>{v}</dd></div>)}
            <dt className="text-muted-foreground">Winding</dt>
            <dd>{w.turns != null ? `${String(w.turns)} turns, ${String(w.paths ?? "–")} paths, ${dash(w.current_a as number | null)} A` : "–"}</dd>
            <dt className="text-muted-foreground">Failed limits</dt><dd>{list(line.failed_limits)}</dd>
            <dt className="text-muted-foreground">Not run</dt><dd>{list(line.not_run_limits)}</dd>
          </dl>
          {notes.length > 0 && (
            <ul aria-label="Notes on the goal values" className="flex flex-col gap-1 text-sm text-muted-foreground">
              {notes.map((t) => <li key={t}>{t}</li>)}
            </ul>
          )}
          <p className="num text-sm">{boostText(line, boost)}</p>
          {line.cooling_note ? <p className="text-sm text-muted-foreground">{line.cooling_note}</p> : null}
          {line.error ? <p role="note" className="text-sm text-destructive">{line.error}</p> : null}
          {losses.length > 0 && (
            <Table>
              <TableHeader><TableRow>{["r/min", "N·m", "Iron W", "Copper W", "Mech. W"].map((h) => <TableHead key={h}>{h}</TableHead>)}</TableRow></TableHeader>
              <TableBody>
                {losses.map((p, i) => (
                  <TableRow key={i} className="num">
                    {[p.rpm, p.torque_nm, p.iron_w, p.copper_w, p.mechanical_w].map((v, j) => <TableCell key={j}>{dash(v)}</TableCell>)}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          <div className="flex flex-wrap gap-2">
            <Button className="min-h-11" disabled={noSpec || open_.isPending} onClick={() => open_.mutate()}>Open as case</Button>
            <Button variant="outline" className="min-h-11" disabled={noSpec || exportFile.isPending} onClick={() => exportFile.mutate("setup")}>Export setup</Button>
            <Button variant="outline" className="min-h-11" disabled={exportFile.isPending} onClick={() => exportFile.mutate("dxf")}>Export DXF</Button>
          </div>
          {noSpec && <p className="text-sm text-muted-foreground">This imported study has no spec</p>}
        </div>
        <SheetFooter><p className="text-sm text-muted-foreground">{NOTE}</p></SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
