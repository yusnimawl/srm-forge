import { expect, test } from "vitest"
import type { DiskOut, MachineOut, UnitOut } from "@/api/monitor"
import { cpuPercent, diskVerdict, gib, machineVerdict, unitVerdict, worst } from "./monitor"

const GiB = 2 ** 30
const U = { name: "bike-full.service", own: false, memory_bytes: 4.5 * GiB, anon_bytes: null, file_bytes: null, memory_peak_bytes: 20 * GiB,
  memory_high_bytes: 20 * GiB, memory_max_bytes: 24 * GiB, soft_hits: 7297, hard_hits: 0, oom_kills: 0,
  swap_bytes: 0, swap_max_bytes: 4 * GiB, cpu_usage_usec: 0 } as UnitOut
test("unit verdicts", () => {
  expect(unitVerdict(U)).toEqual({ level: "ok", word: "OK" })
  expect(unitVerdict({ ...U, memory_bytes: 16 * GiB }).word).toBe("near limit")
  expect(unitVerdict({ ...U, memory_bytes: 20 * GiB }).word).toBe("slowed")
  // page cache does not count: 18 GiB total but 2 GiB anonymous is fine
  expect(unitVerdict({ ...U, memory_bytes: 18 * GiB, anon_bytes: 2 * GiB, file_bytes: 16 * GiB }).word).toBe("OK")
  expect(unitVerdict({ ...U, memory_bytes: 18 * GiB, anon_bytes: 17 * GiB, file_bytes: GiB }).word).toBe("near limit")
  expect(unitVerdict(U, { ...U, soft_hits: 7290 }).word).toBe("slowed")   // hits rose since the last read
  expect(unitVerdict({ ...U, swap_bytes: 4096 }).word).toBe("using swap")
  expect(unitVerdict({ ...U, oom_kills: 1 }, U)).toEqual({ level: "critical", word: "hard limit hit" })   // rose since the last read
  expect(unitVerdict({ ...U, hard_hits: 3 }, { ...U, hard_hits: 2 }).level).toBe("critical")
  expect(unitVerdict({ ...U, hard_hits: 3, oom_kills: 1 }, { ...U, hard_hits: 3, oom_kills: 1 }).level).toBe("ok")   // old hits only
  expect(unitVerdict({ ...U, hard_hits: 3 }).level).toBe("ok")   // first read: no earlier count to compare
  expect(unitVerdict({ ...U, memory_high_bytes: null, memory_max_bytes: null }).word).toBe("no limit")
})
test("disk and machine verdicts", () => {
  const d = { labels: ["map cache"], paths: [], free_bytes: 254 * GiB, total_bytes: 336 * GiB, stop_bytes: 60 * GiB } as DiskOut
  expect(diskVerdict(d).word).toBe("OK")
  expect(diskVerdict({ ...d, free_bytes: 90 * GiB }).word).toBe("near stop line")
  expect(diskVerdict({ ...d, free_bytes: 59 * GiB })).toEqual({ level: "critical", word: "search stops" })
  expect(machineVerdict({ memory_total_bytes: 30 * GiB, memory_available_bytes: 2 * GiB } as MachineOut).word).toBe("low memory")
  expect(worst([{ level: "ok", word: "OK" }, { level: "warn", word: "slowed" }]).word).toBe("slowed")
})
test("cpu percent from two reads", () => {
  expect(cpuPercent(0, 8_000_000, 1, 16)).toBe(50)
  expect(cpuPercent(9, 8, 5, 16)).toBeNull()
  expect(cpuPercent(0, 8, 0, 16)).toBeNull()
})
test("gib", () => { expect(gib(20 * GiB)).toBe("20.0 GiB"); expect(gib(null)).toBe("–") })
