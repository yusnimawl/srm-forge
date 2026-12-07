import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { api, type JobOut } from "@/api/client"
import { errorMessage } from "@/lib/errorMessage"

type Health = { version: string; srmcore: string }
type CacheInfo = { path: string; files: number; bytes: number }
type Cache = CacheInfo & { study?: CacheInfo }
type Session = { auth_required: boolean; logged_in: boolean }

const mb = (b: number) => `${(b / 1e6).toFixed(1)} MB`

export function SettingsPage() {
  const qc = useQueryClient()
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<Health>("/api/health") })
  const cache = useQuery({ queryKey: ["cache"], queryFn: () => api<Cache>("/api/settings/cache") })
  const session = useQuery({ queryKey: ["session"], queryFn: () => api<Session>("/api/session") })
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: () => api<JobOut[]>("/api/jobs") })
  const running = jobs.data?.some((j) => j.active) ?? false

  const clear = useMutation({
    mutationFn: () => api<void>("/api/settings/cache", { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Cache cleared")
      qc.invalidateQueries({ queryKey: ["cache"] })
    },
    onError: (e) => toast.error(errorMessage(e)),
  })
  const clearStudy = useMutation({
    mutationFn: () => api<void>("/api/settings/study-cache", { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Study cache cleared")
      qc.invalidateQueries({ queryKey: ["cache"] })
    },
    onError: (e) => toast.error(errorMessage(e)),
  })
  const logout = useMutation({
    mutationFn: () => api<void>("/api/logout", { method: "POST" }),
    onSuccess: () => window.location.assign("/login"),
    onError: (e) => toast.error(errorMessage(e)),
  })

  return (
    <div className="max-w-xl space-y-6">
      <h1 className="text-[22px] font-semibold tracking-[-0.02em] text-foreground">Settings</h1>

      <section className="space-y-2 rounded-[10px] border border-border bg-card p-4">
        <h2 className="text-xs font-medium uppercase tracking-[0.06em] text-muted-foreground">Map cache</h2>
        {cache.isError ? (
          <p className="text-destructive">Could not read the cache.</p>
        ) : (
          <p className="text-sm text-muted-foreground">
            {cache.data ? `${cache.data.files} files, ${mb(cache.data.bytes)}` : "…"}
            {cache.data && <span className="block break-all">{cache.data.path}</span>}
          </p>
        )}
        <Button
          variant="outline"
          className="min-h-11"
          disabled={running || clear.isPending}
          onClick={() => window.confirm("Delete all cached maps? Later runs will rebuild them.") && clear.mutate()}
        >
          Clear cache
        </Button>
        {running && <p className="text-sm text-muted-foreground">Available when no run is active.</p>}
      </section>

      <section className="space-y-2 rounded-[10px] border border-border bg-card p-4">
        <h2 className="text-xs font-medium uppercase tracking-[0.06em] text-muted-foreground">Study cache</h2>
        {cache.isError ? (
          <p className="text-destructive">Could not read the study cache.</p>
        ) : (
          <p className="text-sm text-muted-foreground">
            {cache.data?.study ? `${cache.data.study.files} files, ${mb(cache.data.study.bytes)}` : "…"}
            {cache.data?.study && <span className="block break-all">{cache.data.study.path}</span>}
          </p>
        )}
        <Button
          variant="outline"
          className="min-h-11"
          disabled={running || clearStudy.isPending}
          onClick={() => window.confirm("Delete the study cache? Studies that are not finished will map their designs again.") && clearStudy.mutate()}
        >
          Clear study cache
        </Button>
        {running && <p className="text-sm text-muted-foreground">Available when no run is active.</p>}
      </section>

      <section className="space-y-1 rounded-[10px] border border-border bg-card p-4 text-sm">
        <h2 className="text-xs font-medium uppercase tracking-[0.06em] text-muted-foreground">Units</h2>
        <p className="text-muted-foreground">
          Lengths in millimetres, current in amperes, torque in newton-metres; the engine works in SI internally.
          Map angles are mechanical degrees, 0° = phase A aligned; turn-on and turn-off angles are electrical degrees, 0° el = unaligned.
        </p>
      </section>

      <section className="space-y-1 rounded-[10px] border border-border bg-card p-4 text-sm">
        <h2 className="text-xs font-medium uppercase tracking-[0.06em] text-muted-foreground">Versions</h2>
        <p className="text-muted-foreground">
          {health.data
            ? `srmweb ${health.data.version}, srmcore ${health.data.srmcore}`
            : health.isError
              ? "unavailable"
              : "…"}
        </p>
      </section>

      {session.data?.auth_required && (
        <Button variant="outline" className="min-h-11" disabled={logout.isPending} onClick={() => logout.mutate()}>
          Log out
        </Button>
      )}
    </div>
  )
}
