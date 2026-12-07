import { useQuery } from "@tanstack/react-query"
import { api } from "./client"
import type { components } from "./schema"

export type Monitor = components["schemas"]["MonitorOut"]
export type UnitOut = components["schemas"]["UnitOut"]
export type MachineOut = components["schemas"]["MachineOut"]
export type DiskOut = components["schemas"]["DiskOut"]
export type LaneOut = components["schemas"]["LaneOut"]

/** The page and the chip share the key, so the chip shows the page's fresher data while the page is open. */
export function useMonitor(intervalMs: number, paused = false) {
  return useQuery({
    queryKey: ["monitor"],
    queryFn: () => api<Monitor>("/api/monitor"),
    refetchInterval: paused ? false : intervalMs,
  })
}
