import { useCallback, useEffect, useRef, useState } from "react"
import { api, ApiError, type JobOut } from "./client"
import type { Line } from "@/lib/study"

const RETRY_MS = 2000

/** The design lines of a study, live. It loads the lines first, then follows the event stream from the last line it holds;
 *  a dropped stream is reopened after 2 s from the line it holds (not when the study is gone, a 404), and `end` closes it.
 *  `reopen` follows the study again after `end` (a resume starts a new job); before `end` it does nothing. `reload`
 *  loads every line again, for lines rewritten in place (a backfill), which the stream does not send twice. */
export function useStudyEvents(id: string): { lines: Line[]; job: JobOut | null; connected: boolean; reopen: () => void; reload: () => void } {
  const [lines, setLines] = useState<Line[]>([])
  const [job, setJob] = useState<JobOut | null>(null)
  const [connected, setConnected] = useState(false)
  const reopenRef = useRef(() => {})
  const reloadRef = useRef(() => {})

  useEffect(() => {
    let es: EventSource | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    let stopped = false
    let last = 0
    let ended = false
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
        ended = true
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

    reopenRef.current = () => {
      if (!ended || stopped) return
      ended = false
      open()
    }

    reloadRef.current = () => {
      api<Line[]>(`/api/studies/${id}/designs`)
        .then((all) => {
          if (stopped) return
          const top = all.reduce((m, l) => Math.max(m, l.n), 0)
          last = Math.max(last, top)
          setLines((old) => [...all, ...old.filter((l) => l.n > top)])   // keep lines the stream sent since the request
        })
        .catch(() => {})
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

  const reopen = useCallback(() => reopenRef.current(), [])
  const reload = useCallback(() => reloadRef.current(), [])
  return { lines, job, connected, reopen, reload }
}
