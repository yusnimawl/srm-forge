import type { DiskOut, MachineOut, UnitOut } from "@/api/monitor"

export const PAGE_INTERVAL_MS = 5000
export const CHIP_INTERVAL_MS = 30000
export const NEAR_SHARE = 0.8
export const DISK_MARGIN_BYTES = 40 * 2 ** 30
export const MACHINE_LOW_SHARE = 0.1

export type Level = "ok" | "warn" | "critical"
export type Verdict = { level: Level; word: string }

const ok = (word = "OK"): Verdict => ({ level: "ok", word })
const warn = (word: string): Verdict => ({ level: "warn", word })

/** Anonymous memory when the server reports it: page cache is reclaimed under pressure and is not a leak. */
export const memoryUsed = (u: UnitOut) => u.anon_bytes ?? u.memory_bytes

/** The hit and kill counts are totals since the unit started, so only a rise since `prev` (the last read) counts. */
export function unitVerdict(u: UnitOut, prev?: UnitOut): Verdict {
  const rose = (now?: number | null, before?: number | null) => now != null && before != null && now > before
  if (prev && (rose(u.hard_hits, prev.hard_hits) || rose(u.oom_kills, prev.oom_kills))) return { level: "critical", word: "hard limit hit" }
  const soft = u.memory_high_bytes
  const used = memoryUsed(u)
  if (soft != null && used >= soft) return warn("slowed")
  if (prev && rose(u.soft_hits, prev.soft_hits)) return warn("slowed")
  if (soft != null && used >= NEAR_SHARE * soft) return warn("near limit")
  if ((u.swap_bytes ?? 0) > 0) return warn("using swap")
  return soft == null && u.memory_max_bytes == null ? ok("no limit") : ok()
}

export function diskVerdict(d: DiskOut): Verdict {
  const stop = d.stop_bytes
  if (stop == null) return ok()
  if (d.free_bytes < stop) return { level: "critical", word: "search stops" }
  return d.free_bytes < stop + DISK_MARGIN_BYTES ? warn("near stop line") : ok()
}

export function machineVerdict(m: MachineOut): Verdict {
  return m.memory_available_bytes < MACHINE_LOW_SHARE * m.memory_total_bytes ? warn("low memory") : ok()
}

const RANK: Record<Level, number> = { ok: 0, warn: 1, critical: 2 }

export function worst(vs: Verdict[]): Verdict {
  return vs.reduce((a, b) => (RANK[b.level] > RANK[a.level] ? b : a), ok())
}

/** Mean CPU share between two reads of one unit; null when the unit restarted or the clock did not advance. */
export function cpuPercent(prevUsec: number, nowUsec: number, seconds: number, cpus: number): number | null {
  if (seconds <= 0 || nowUsec < prevUsec || cpus <= 0) return null
  return (100 * (nowUsec - prevUsec)) / (seconds * 1e6 * cpus)
}

export function gib(bytes: number | null | undefined): string {
  return bytes == null ? "–" : `${(bytes / 2 ** 30).toFixed(1)} GiB`
}
