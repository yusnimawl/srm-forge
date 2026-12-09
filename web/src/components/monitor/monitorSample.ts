import type { Monitor } from "@/api/monitor"

const GiB = 2 ** 30
const unit = (name: string, own: boolean, used: number, hits: number) => ({
  name, own, memory_bytes: used * GiB, anon_bytes: used * GiB, file_bytes: 0, memory_peak_bytes: 20 * GiB, memory_high_bytes: 20 * GiB,
  memory_max_bytes: 24 * GiB, soft_hits: hits, hard_hits: 0, oom_kills: 0, swap_bytes: 0,
  swap_max_bytes: 4 * GiB, cpu_usage_usec: 1_000_000,
})
const job = { id: "j1", kind: "study", status: "running", active: true, resumable: false, created: "2026-12-07T10:00:00",
  lane: "study", queue_position: null, progress: null }

/** Test fixture: bike-full sits at the soft limit, srm-web is fine. */
export const SAMPLE = {
  sampled_at: 100,
  units: [unit("srm-web.service", true, 0.4, 0), unit("bike-full.service", false, 4.5, 7297)],
  machine: { memory_total_bytes: 30 * GiB, memory_available_bytes: 20 * GiB, swap_total_bytes: 33 * GiB,
    swap_free_bytes: 28 * GiB, load_1m: 6.5, load_5m: 6.9, load_15m: 6.8, cpus: 16 },
  disks: [{ labels: ["map cache", "study cache"], paths: ["/a", "/b"], free_bytes: 254 * GiB, total_bytes: 336 * GiB,
    stop_bytes: 60 * GiB }],
  lanes: [
    { lane: "main", job: null, queued: 0, study_id: null },
    { lane: "quick", job: null, queued: 0, study_id: null },
    { lane: "study", job, queued: 1, study_id: "st1" },
  ],
} as unknown as Monitor

export const withBikeAt = (gib: number): Monitor => ({
  ...SAMPLE, units: [SAMPLE.units[0], { ...SAMPLE.units[1], memory_bytes: gib * GiB, anon_bytes: gib * GiB }],
})
