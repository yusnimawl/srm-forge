import { useQuery } from "@tanstack/react-query"
import type { components } from "./schema"
import { api } from "./client"

export type StudySpec = components["schemas"]["StudySpec"]
export type StudyOut = components["schemas"]["StudyOut"]
export type StudySummaryOut = components["schemas"]["StudySummaryOut"]
export type StudyPresetOut = components["schemas"]["StudyPresetOut"]
export type StudyCreated = components["schemas"]["StudyCreated"]
export type CaseOut = components["schemas"]["CaseOut"]

export const useBikePreset = () =>
  useQuery({ queryKey: ["studies", "preset", "bike"], queryFn: () => api<StudyPresetOut>("/api/studies/presets/bike"), staleTime: Infinity })

export const useStudies = (refetchMs?: number) =>
  useQuery({ queryKey: ["studies"], queryFn: () => api<StudySummaryOut[]>("/api/studies"), refetchInterval: refetchMs })

export const useStudy = (id: string, refetchMs?: number) =>
  useQuery({ queryKey: ["study", id], queryFn: () => api<StudyOut>(`/api/studies/${id}`), refetchInterval: refetchMs })

export const createStudy = (spec: StudySpec) =>
  api<StudyCreated>("/api/studies", { method: "POST", body: JSON.stringify(spec) })

export const resumeStudy = (id: string) => api<StudyCreated>(`/api/studies/${id}/resume`, { method: "POST" })
export const backfillStudy = (id: string) => api<StudyCreated>(`/api/studies/${id}/backfill`, { method: "POST" })
export const cancelStudy = (id: string) => api<unknown>(`/api/studies/${id}/cancel`, { method: "POST" })
export const deleteStudy = (id: string) => api<void>(`/api/studies/${id}`, { method: "DELETE" })
export const openAsCase = (id: string, key: string) =>
  api<CaseOut>(`/api/studies/${id}/designs/${encodeURIComponent(key)}/case`, { method: "POST" })
