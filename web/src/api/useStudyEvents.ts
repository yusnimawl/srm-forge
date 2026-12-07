import { useEffect, useState } from "react"
import { api, ApiError, type JobOut } from "./client"
import type { Line } from "@/lib/study"

const RETRY_MS = 2000

/** The design lines of a study, live. It loads the lines first, then follows the event stream from the last line it holds;
 *  a dropped stream is reopened after 2 s from the line it holds (not when the study is gone, a 404), and `end` closes it. */
export function useStudyEvents(id: string): { lines: Line[]; job: JobOut | null; connected: boolean } {
  const [lines, setLines] = useState<Line[]>([])
  const [job, setJob] = useState<JobOut | null>(null)
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    let es: EventSource | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    let stopped = false
    let last = 0
    setLines([])
    setJob(null)

    const open = () => {
      es = new EventSource(`/api/studies/${id}/events?after=${last}`)
      const src = es
      src.onopen = () => setConnected(true)
      src.addEventListener("design", (e) => {
        const line = JSON.parse((e as MessageEvent).data) as Line
        if (line.n <= last) return
        last = line.n
        setLines((old) => [...old, line])
      })
      src.addEventListener("progress", (e) => setJob(JSON.parse((e as MessageEvent).data) as JobOut))
      src.addEventListener("end", (e) => {
        const d = JSON.parse((e as MessageEvent).data) as Partial<JobOut>   // "{}" when the study has no job
        if (d.id) setJob(d as JobOut)
        setConnected(false)
        src.close()
      })
      src.onerror = () => {
        setConnected(false)
        src.close()
        if (stopped) return
        // a deleted study ends its stream with no `end` event: look before reopening, and stop on a 404
        timer = setTimeout(() => {
          api<unknown>(`/api/studies/${id}`).then(
            () => { if (!stopped) open() },
            (err) => { if (!stopped && !(err instanceof ApiError && err.status === 404)) open() },
          )
        }, RETRY_MS)
      }
    }

    api<Line[]>(`/api/studies/${id}/designs`)
      .then((all) => {
        if (stopped) return
        last = all.reduce((m, l) => Math.max(m, l.n), 0)
        setLines(all)
      })
      .catch(() => {})
      .finally(() => { if (!stopped) open() })

    return () => {
      stopped = true
      clearTimeout(timer)
      es?.close()
    }
  }, [id])

  return { lines, job, connected }
}
