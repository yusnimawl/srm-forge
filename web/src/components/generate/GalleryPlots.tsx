import { useMemo } from "react"
import type { Data, Layout } from "plotly.js-dist-min"
import { Plot, plotTheme, useColors } from "@/components/PlotlyPlot"
import { INFERNO_SCALE } from "@/lib/inferno"
import { GOALS, GOAL_INFO, STAGE2_GOALS, goalValue, designName, hasGoals, type Goal, type Line } from "@/lib/study"

export const NOTE = "EM numbers are 15 to 19 % off measured motors, above the 10 to 15 % target. Close designs compare better than these absolute values."

export type Ranges = Record<Goal, [number, number] | null>
const SYMBOLS = ["circle", "square", "diamond", "triangle-up", "cross", "x"]
const disp = (l: Line, g: Goal) => {
  const v = goalValue(l, g)
  return v == null ? null : v * GOAL_INFO[g].scale
}
const title = (g: Goal) => (GOAL_INFO[g].unit ? `${GOAL_INFO[g].label} (${GOAL_INFO[g].unit})` : GOAL_INFO[g].label)

/** The goals with at least one finite value among the lines: the four stage-2 goals when a line carries them, else
 *  mass and the uncoupled torque and power. */
export const goalsWithValues = (lines: Line[]): Goal[] =>
  (lines.some(hasGoals) ? STAGE2_GOALS : GOALS).filter((g) => lines.some((l) => disp(l, g) != null))

/** Lines through the designs of one cross-section in stack order (a swept family), one family after another with a
 *  gap between them; empty when no cross-section has two plotted designs. */
export function familyPath(lines: Line[], x: Goal, y: Goal): { x: (number | null)[]; y: (number | null)[] } {
  const fams = new Map<string, Line[]>()
  for (const l of lines) {
    if (!l.cross_section || disp(l, x) == null || disp(l, y) == null) continue
    fams.set(l.cross_section, [...(fams.get(l.cross_section) ?? []), l])
  }
  const out: { x: (number | null)[]; y: (number | null)[] } = { x: [], y: [] }
  const order = (l: Line) => l.stack_index ?? l.stack_m ?? 0
  for (const fam of fams.values()) {
    if (fam.length < 2) continue
    for (const l of [...fam].sort((a, b) => order(a) - order(b))) { out.x.push(disp(l, x)); out.y.push(disp(l, y)) }
    out.x.push(null)
    out.y.push(null)
  }
  return out
}

export function GalleryPlots({ lines, ranges, x, y, colour, mode, selected, onBrush, onPick }: {
  lines: Line[]; ranges: Ranges; x: Goal; y: Goal; colour: Goal; mode: "scatter" | "parallel"; selected: ReadonlySet<string>
  onBrush: (changed: Partial<Ranges>) => void; onPick: (key: string) => void
}) {
  const c = useColors()
  const theme = plotTheme(c)
  const goals = useMemo(() => goalsWithValues(lines), [lines])

  const scatter = useMemo(() => {
    const shown = lines.filter((l) => disp(l, x) != null && disp(l, y) != null)
    const cv = shown.map((l) => disp(l, colour)).filter((v): v is number => v != null)
    const [cmin, cmax] = cv.length ? [Math.min(...cv), Math.max(...cv)] : [0, 1]
    const sets = [...new Set(shown.map((l) => l.pole_set ?? "?"))].sort()
    const traces: Record<string, unknown>[] = []
    const path = familyPath(shown, x, y)
    if (path.x.length) {
      traces.push({ ...path, type: "scatter", mode: "lines", name: "Stack sweep", hoverinfo: "skip", connectgaps: false, line: { color: c.muted, width: 1 } })
    }
    let bar = false
    sets.forEach((p, i) => {
      const symbol = SYMBOLS[i % SYMBOLS.length]
      const part = shown.filter((l) => (l.pole_set ?? "?") === p)
      const coord = (ls: Line[]) => ({
        x: ls.map((l) => disp(l, x)), y: ls.map((l) => disp(l, y)), customdata: ls.map((l) => l.key),
        text: ls.map((l) => designName(l)), hoverinfo: "text+x+y",
      })
      const ring = (ls: Line[], base: string) => ({
        color: ls.map((l) => (selected.has(l.key) ? c.primary : base)), width: ls.map((l) => (selected.has(l.key) ? 3 : 1)),
      })
      const ok = part.filter((l) => l.feasible && disp(l, colour) != null)
      const bad = part.filter((l) => !(l.feasible && disp(l, colour) != null))
      if (ok.length) {
        traces.push({
          ...coord(ok), type: "scatter", mode: "markers", name: p, legendgroup: p,
          marker: {
            symbol, size: 10, color: ok.map((l) => disp(l, colour)), colorscale: INFERNO_SCALE, cmin, cmax, showscale: !bar,
            colorbar: { title: { text: title(colour), side: "right" }, tickfont: { color: c.muted } }, line: ring(ok, c.muted),
          },
        })
        bar = true
      }
      if (bad.length) {
        traces.push({
          ...coord(bad), type: "scatter", mode: "markers", name: `${p} infeasible`, legendgroup: p, showlegend: !ok.length,
          marker: { symbol: `${symbol}-open`, size: 9, color: c.muted, line: ring(bad, c.muted) },
        })
      }
    })
    return traces
  }, [lines, x, y, colour, selected, c])

  const parallel = useMemo(() => {
    const rows = lines.filter((l) => goals.every((g) => disp(l, g) != null))
    return [{
      type: "parcoords",
      line: { color: rows.map((l) => disp(l, colour) ?? 0), colorscale: INFERNO_SCALE, showscale: true, colorbar: { title: { text: title(colour) }, tickfont: { color: c.muted } } },
      labelfont: { color: c.fg, size: 12 }, tickfont: { color: c.muted, size: 11 }, rangefont: { color: c.muted, size: 11 },
      dimensions: goals.map((g) => {
        const values = rows.map((l) => disp(l, g) as number)
        const r = ranges[g]
        const sc = GOAL_INFO[g].scale
        // the brush mirrors the filter range, so the popover and the plot share one source; an open side takes the data edge
        const range = r && values.length ? [Number.isFinite(r[0]) ? r[0] * sc : Math.min(...values), Number.isFinite(r[1]) ? r[1] * sc : Math.max(...values)] : undefined
        return { label: GOAL_INFO[g].label, values, ...(range ? { constraintrange: range } : {}) }
      }),
    }]
  }, [lines, goals, colour, ranges, c])

  const families = mode === "scatter" && (scatter[0] as { name?: string } | undefined)?.name === "Stack sweep"
  const axis = (g: Goal) => ({ ...theme.xaxis, title: { text: title(g) } })
  const layout = {
    ...theme, autosize: true, height: 420, uirevision: JSON.stringify(ranges),
    margin: mode === "scatter" ? { l: 60, r: 10, t: 10, b: 50 } : { l: 50, r: 30, t: 40, b: 20 },
    ...(mode === "scatter" ? { xaxis: axis(x), yaxis: { ...theme.yaxis, title: { text: title(y) } }, legend: { orientation: "h", y: -0.2 }, hovermode: "closest" } : {}),
  } as Partial<Layout>

  // each dimension's brush arrives as "dimensions[i].constraintrange"; a cleared brush is null; only the outer span of several brushes on one axis is kept
  const restyle = (e: unknown[]) => {
    const upd = e[0] as Record<string, unknown>
    const next: Partial<Ranges> = {}
    goals.forEach((g, i) => {
      const r = upd[`dimensions[${i}].constraintrange`]
      if (r === undefined) return
      const flat = (Array.isArray(r) ? (r as unknown[]).flat() : []) as number[]
      next[g] = flat.length < 2 ? null : [Math.min(...flat) / GOAL_INFO[g].scale, Math.max(...flat) / GOAL_INFO[g].scale]
    })
    if (Object.keys(next).length) onBrush(next)
  }

  return (
    <figure className="flex flex-col gap-2">
      <Plot
        data={(mode === "scatter" ? scatter : parallel) as Data[]} layout={layout} config={{ responsive: true, displaylogo: false }}
        onClick={(e) => { const k = e.points[0]?.customdata; if (typeof k === "string") onPick(k) }}
        onRestyle={restyle}
      />
      <figcaption className="text-sm text-muted-foreground">
        {mode === "scatter"
          ? `${GOAL_INFO[x].label} against ${GOAL_INFO[y].label.toLowerCase()}, colour shows ${GOAL_INFO[colour].label.toLowerCase()}. Filled: feasible. Hollow: infeasible. Marker shape: pole set.${families ? " Lines join the stacks of one cross-section." : ""}`
          : `Parallel plot of ${goals.map((g) => GOAL_INFO[g].label.toLowerCase()).join(", ")}, colour shows ${GOAL_INFO[colour].label.toLowerCase()}. Drag on an axis to keep a range.`}
      </figcaption>
      <p className="text-sm">{NOTE}</p>
    </figure>
  )
}
