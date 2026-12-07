# Web UI for Generate stage 1 and the server monitor

Date: 2026-12-07. Status: research for owner review. It feeds the web tasks of `docs/superpowers/plans/2026-12-07-generate-stage-1.md` (Tasks 9 to 11) and section 6 of `docs/superpowers/specs/2026-12-07-generate-programme-design.md`. The plan follows the recommendations below unless the owner answers no to an open choice.

## Summary

1. Server monitor: a status chip at the top of the sidebar (in the header on a phone) links to a new Server page. The page has one meter row per limited unit, the machine and the disk. `GET /api/monitor` reads cgroup, `/proc` and `statvfs` data only.
2. Generate form: the approved fields in section cards, two columns on a laptop, one on a phone, a sticky Generate bar, and a margin slider with a live warning and a reset to 1.232.
3. Study page: the approved gallery order (progress strip, filters, plot, cards), a side sheet per design, a Pause for live updates, and range inputs as the keyboard and touch path for the parallel-plot filters.
4. Studies list: the Runs page pattern (table on a laptop, card list on a phone). The repo rules overrule the skills in 18 places. Four choices wait for the owner.

## Repo rules that override the skills

| # | Skill and what it says | Repo rule | How it is settled |
|---|---|---|---|
| 1 | ui-ux-pro-max design system for this product: Glassmorphism, slate-blue colours (`#0F172A`, `#1E293B`), Fira Code and Fira Sans, backdrop blur, GSAP scroll reveal | Graphite tokens in `web/src/index.css`, Geist and Geist Mono, dark only, no blue. `noBlue.test.ts` flags `#1E293B` as blue | Keep the tokens and fonts. No blur, no GSAP. Only the skill's real-time rules are used: a live label with its update time, a stale state, a pause control |
| 2 | ui-ux-pro-max chart rows: scatter colour "blue to red", bullet bar `#1976D2`, gauge "red, yellow, green" | `INFERNO_SCALE` for magnitudes. Status tokens `--feasible`, `--warn`, `--destructive` | Scatter and parallel plot colour by `INFERNO_SCALE`. A meter fills neutral (`--primary`) when fine, `--warn` or `--destructive` when not |
| 3 | dataviz validator, run on 2026-12-07: `LINE_COLORS` and the status trio fail the dark lightness band (OKLCH L 0.48 to 0.67) and the normal-vision floor (amber to green ΔE 13.1, red to pink 10.1, floor 15) | The palettes are fixed repo tokens | Keep them. The validator then makes a second channel mandatory: `LINE_DASHES` for series, an icon plus a word for every state, filled or hollow markers for feasibility, marker shape for the pole set |
| 4 | modern-web-guidance `motion`: never set a global `animation-duration: 0.01ms` | `index.css` sets it under `prefers-reduced-motion: reduce` | Keep the global rule, other components depend on it. New motion is opt-in with `motion-safe:`, so the static state is the default |
| 5 | modern-web-guidance `dialog`: native `<dialog>` with `showModal()` | shadcn `Sheet` and `Dialog` (Base UI Dialog) | Use the shadcn parts. Keep the guide's checks: a title names it, Esc closes it, focus returns to the control that opened it, the page behind is inert |
| 6 | modern-web-guidance `slider`, `progress`, `checkbox`: style the native element | shadcn `Slider`, `Progress`, `Checkbox` | Use the shadcn parts. Base UI renders a native `input type="range"` inside the slider thumb, so keyboard and screen-reader behaviour stays native |
| 7 | modern-web-guidance `forms`: touch targets of 48 px | `min-h-11` (44 px) on every control | Keep 44 px. It is above the 24 px of WCAG 2.5.8 |
| 8 | modern-web-guidance `toolbar`: `role="toolbar"` with one tab stop and arrow keys | Action rows are plain buttons (`RunsPage` actions) | The selection bar is a labelled `role="group"` of buttons. Three buttons do not need arrow-key focus |
| 9 | modern-web-guidance `responsive-table`: a container-query stacked table | `RunsPage`: shadcn `Table` from `md`, a card list below | The studies list uses the Runs page pattern |
| 10 | modern-web-guidance `card`: an `<article>` root | shadcn `Card` renders a `div` with no `render` prop | A design card is a `li` in a `ul` that holds a shadcn `Card`. The list gives the count, the `h3` gives navigation |
| 11 | shadcn: Base UI projects use the toast from the `toast` component | `sonner` (`components/ui/sonner.tsx`, used by `SettingsPage`) | Keep sonner |
| 12 | shadcn: empty states use `Empty` | Runs and Cases use a bordered card with one line and one button | Use the repo pattern. No `empty` install |
| 13 | shadcn: forms use `FieldGroup` and `Field` | `components/case/fields.tsx` exports its own `Field` and `NumField` | New forms use the shadcn `Field` from `@/components/ui/field`. No file imports both `Field`s |
| 14 | shadcn skill context: the CLI saw no `components.json` (`config: null`) | `web/components.json`, style `base-nova` | Run every `npx shadcn@latest` command in `web/` |
| 15 | shadcn: use registry components first | The registry has no meter (component index read 2026-12-07). Components are added with the CLI only | `LimitMeter` wraps Base UI `Meter` in `components/monitor/`, the way `ui/progress.tsx` wraps Base UI `Progress`. Nothing is hand-written into `components/ui/` |
| 16 | modern-web-guidance `color` and the ui-ux-pro-max checklist: support light and dark schemes | Dark only, no theme toggle | Dark only |
| 17 | ui-ux-pro-max: a bottom nav holds at most 5 items | The phone nav has 4 items. Stage 1 adds Generate (5) | The monitor gets no nav item. The chip in the phone header reaches it |
| 18 | ui-ux-pro-max chart row for scatter: "not for mobile-primary contexts" | The owner uses a phone and a laptop | Keep the scatter on the phone (it is one view among the cards). The card list is the text twin of every point |

## a) Server monitor

### What it can show

Read on 2026-12-07 (cgroup v2, read-only):

| File | srm-web | bike-full |
|---|---|---|
| `memory.current` | 357 MiB | 5.5 GiB |
| `memory.peak` | 466 MiB | 20.0 GiB |
| `memory.high`, `memory.max` | 20, 24 GiB | 20, 24 GiB |
| `memory.events` high, max, oom_kill | 0, 0, 0 | 7297, 0, 0 |
| `memory.swap.current`, `memory.swap.max` | 0, 4 GiB | 0, 4 GiB |

Machine: 23.3 of 30.6 GiB available, swap 4.8 of 33.0 GiB used, load 6.5 on 16 CPUs. Disk `/`: 254.7 GiB free of 336.6 GiB. The map cache (`cache-bike`) and the default study cache (`cache-bike-studies`) are on that disk. The search stops below `MIN_FREE_BYTES` = 60 × 2^30 bytes (60 GiB).

Units shown: srm-web (found from `/proc/self/cgroup`), then every sibling unit in the same slice that has a memory limit. Today that is `bike-full.service`. Its row goes away when the unit ends (about Tue 8 Dec 2026). Claude sessions and terminals have no limit, so they count only in the machine numbers. The code holds no unit names.

What it cannot show: a study runs inside srm-web, as a lane thread plus map and rating worker processes in srm-web's cgroup. The kernel counts memory and CPU per cgroup, so the page cannot split a study from an Evaluate that runs beside it. The page shows srm-web's total, then what each lane runs (main, quick, study). Per-process RSS from `/proc/<pid>/status` would need the pools to record which lane owns each worker, and shared pages make the sum too high. Stage 1 leaves it out.

`memory.current` includes file cache that the kernel can free. `memory.high` compares against the same number, so the meter and the soft limit agree.

### Option A: chip and popover

Laptop (1280 px):

```
┌──────────────┬──────────────────────────────────────────────────────────┐
│ SRM designer │ Cases                                                    │
│ ▲ Server:    ┌┴───────────────────────────────────┐                     │
│   slowed     │ srm-web              ▲ slowed      │                     │
│ Generate     │ ███████████████████▌▏░  19.6 GiB   │                     │
│ New search   │ soft 20 · hits 7297 rising         │                     │
│ Runs         │ bike-full            ✓ OK          │                     │
│ Cases        │ ████▌░░░░░░░░░░░░░░▏░   4.5 GiB    │                     │
│ ──────────   │ Disk 254.7 GiB free · stop 60      │                     │
│ Settings     │ Open the Server page ›             │                     │
│              └────────────────────────────────────┘                     │
└──────────────┴──────────────────────────────────────────────────────────┘
```

Phone (375 px):

```
┌──────────────────────────────────┐
│ ◎ SRM designer  ▲ Server: slowed │
│      ┌───────────────────────────┤
│      │ srm-web      ▲ slowed     │
│      │ █████████████▌▏░ 19.6 GiB │
│      │ bike-full    ✓ OK         │
│      │ ███▌░░░░░░░░░▏░   4.5 GiB │
│      │ Disk 254.7 GiB free       │
│      │ Open the Server page ›    │
│      └───────────────────────────┤
│ (page content under the popover) │
```

### Option B: chip and side sheet

Laptop:

```
┌──────────────┬───────────────────────────────┬──────────────────────────┐
│ SRM designer │ Cases (dimmed, inert)          │ Server              [×] │
│ ▲ Server:    │                               │ updated 14:05:32 [Pause] │
│   slowed     │                               │ srm-web       ▲ slowed   │
│ Generate     │                               │ ████████████▌▏░ 19.6 GiB │
│ New search   │                               │ peak 20.0 · hard 24.0    │
│ ...          │                               │ hits 7297 rising·kills 0 │
│              │                               │ main  Evaluate · mapping │
│              │                               │ study bike · design 7/12 │
│              │                               │ bike-full     ✓ OK       │
│              │                               │ Machine · Disk ...       │
└──────────────┴───────────────────────────────┴──────────────────────────┘
```

Phone: the same content in a bottom sheet, 85 % of the screen high, over a dimmed page.

### Option C: chip and its own page (recommended)

Laptop:

```
┌──────────────┬──────────────────────────────────────────────────────────┐
│ SRM designer │ Server                          updated 14:05:32 [Pause] │
│ ▲ Server:    │                                                          │
│   slowed     │ srm-web · web app and studies              ▲ slowed      │
│ Generate     │ Memory ██████████████████████▌▏░░░  19.6 GiB of 20 soft  │
│ New search   │        peak 20.0 · hard 24.0 GiB · soft-limit hits 7297  │
│ Runs         │        rising · kills 0 · swap 0 of 4.0 GiB · CPU 94 %   │
│ Cases        │ Lanes  main   Evaluate · mapping 40 of 120 points ›      │
│ ──────────   │        study  bike 2026-12-08 · design 7 of 12 ›         │
│ Settings     │        quick  idle                                       │
│              │ ──────────────────────────────────────────────────────── │
│              │ bike-full.service                          ✓ OK          │
│              │ Memory █████▌░░░░░░░░░░░░░░░░░▏░░░   4.5 GiB of 20 soft  │
│              │        peak 20.0 · hard 24.0 GiB · hits 7297 · kills 0   │
│              │ ──────────────────────────────────────────────────────── │
│              │ Machine                                    ✓ OK          │
│              │ Memory ██████▌░░░░░░░░░░░░░░░░░░░░   7.3 of 30.6 GiB used│
│              │ Swap   ███▌░░░░░░░░░░░░░░░░░░░░░░░   4.8 of 33.0 GiB used│
│              │ CPU load 6.5 on 16 cores                                 │
│              │ ──────────────────────────────────────────────────────── │
│              │ Disk · map cache and study cache           ✓ OK          │
│              │ Free   ████▏████████████████▌░░░░░░  254.7 GiB free      │
│              │        the search stops below 60 GiB                     │
└──────────────┴──────────────────────────────────────────────────────────┘
```

Phone:

```
┌──────────────────────────────────┐
│ ◎ SRM designer  ▲ Server: slowed │
├──────────────────────────────────┤
│ Server                  [Pause]  │
│ updated 14:05:32                 │
│                                  │
│ srm-web            ▲ slowed      │
│ Memory 19.6 GiB of 20 soft       │
│ ██████████████████████▌▏░░░      │
│ peak 20.0 · hard 24.0 GiB        │
│ soft-limit hits 7297 rising      │
│ kills 0 · swap 0 · CPU 94 %      │
│ main   Evaluate · mapping 40 % › │
│ study  bike 2026-12-08 · 7/12 ›  │
│ quick  idle                      │
│ ──────────────────────────────── │
│ bike-full.service  ✓ OK          │
│ Memory 4.5 GiB of 20 soft        │
│ █████▌░░░░░░░░░░░░░░░░▏░░░       │
│ ──────────────────────────────── │
│ Machine 7.3 of 30.6 GiB used     │
│ Swap 4.8 of 33.0 GiB · load 6.5  │
│ Disk 254.7 GiB free · stop 60    │
├──────────────────────────────────┤
│ Gen │Search│ Runs │Cases│Settings│
└──────────────────────────────────┘
```

The bar drops under its name on the phone (the dataviz "meter list" rule).

### Recommendation

Option C. The chip answers "is the server fine?" on every page with one word. The page gives full width on a phone, a link the owner can bookmark, and one place for the refresh and Pause logic. A popover is 288 px wide at 375 px and has no room for the lanes (A). A sheet blocks the page under it and has no link (B). The chip sits under the brand at the top of the sidebar, because the sidebar does not stick and a chip at its foot would leave the screen on long pages.

### Components (base-nova)

- Chip: `Button` (`variant="ghost"`, `render={<Link to="/server" />}`) with a lucide icon (`CircleCheck`, `TriangleAlert`, `OctagonX`).
- Page: `Card`, `CardHeader`, `CardTitle`, `CardContent` per unit, machine and disk. `Separator`. `Button` for Pause updates.
- Meter: Base UI `Meter` (`@base-ui/react/meter`: `Meter.Root`, `Meter.Label`, `Meter.Track`, `Meter.Indicator`) inside `components/monitor/LimitMeter.tsx`. shadcn has no meter. `Progress` is not used, because it means task progress.

### Accessibility

- The chip is a link whose name is its visible text, for example "Server: slowed". The icon is `aria-hidden`. The target is at least 44 px high.
- `/server` renders `<title>Server · SRM designer</title>` (React 19 moves it to the head) and one `h1`. Each unit is a `section` with an `h2` (no `aria-label`, so it does not become a landmark).
- Every meter has `role="meter"` (Base UI), a label ("Memory") and an `aria-valuetext` such as "19.6 GiB of 20.0 GiB soft limit, hard limit 24.0 GiB". The same numbers are visible text beside the bar.
- Every state is an icon plus a word: "OK", "near limit", "slowed", "using swap", "hard limit hit", "near stop line", "search stops", "low memory", "no data". Amber and green differ by ΔE 13.1 for normal vision and 6.4 for deutan vision, so colour alone fails.
- Numbers refresh without speech. One visually hidden `role="status"` line speaks a change of state only, for example "bike-full: slowed".
- Pause updates is a `button` whose label changes to Resume updates. It has no `aria-pressed`, because a changing label and `aria-pressed` together confuse screen readers. This meets WCAG 2.2.2 for content that updates by itself.
- "updated 14:05:32" gives the clock time of the last good read and does not tick. After a failed read it says "Not updated since 14:05:32. The server did not answer." with a warning icon.
- Focus order: Pause, each unit with its lane links, machine, disk. No custom key handling.
- Contrast (computed): `--muted-foreground` text 5.5:1 on a card. Meter fill against its track: 10.8:1 neutral, 6.5:1 warn, 4.4:1 critical. The track is 1.5:1 against the card, so each scale end is a text label. Limit ticks are `--foreground`, taller than the bar, so they show over any fill. `--faint` (2.8:1) carries no text.

### Reduced motion

- Nothing on the page moves: no pulsing live dot and no ticking clock.
- The meter width may ease only under `motion-safe:`. The global rule in `index.css` also stops it under `reduce`.
- The chip never animates.

### Colour and threshold rules

| Item | OK (`--feasible` icon) | Warn (`--warn` icon and fill) | Critical (`--destructive` icon and fill) |
|---|---|---|---|
| Unit memory, unit with limits | under 80 % of the soft limit (16 GiB of 20) | "near limit" from 80 % of the soft limit, "slowed" at or above the soft limit or when soft-limit hits rose since the last read, "using swap" when the unit swap is above 0 | "hard limit hit" when `memory.events` max or oom_kill is above 0 since the unit started |
| Unit without limits | "no limit", no state colour | – | – |
| Disk that holds the study cache | 100 GiB free or more | "near stop line" under 100 GiB (40 GiB above the stop line, about one finalist's strokes) | "search stops" under 60 GiB |
| Machine memory | 10 % available or more | "low memory" under 10 % available | – |
| CPU, load, machine swap | text only | – | – |

A meter fills `--primary` (neutral) when OK, so the screen stays calm and colour means "look here". Text stays in `--foreground` and `--muted-foreground`. The chip shows the worst state of all rows. No blue anywhere.

## b) Generate form

The fields are the ones approved in spec section 6.1:

| Section | Fields |
|---|---|
| Top | Preset, Name |
| Load (hard minimum) | peak power, continuous power, bus voltage, maximum bus voltage, phase current |
| Box | outer diameter, total length, pole sets, material |
| Speed | one speed or ratio sweep |
| Cooling | jacket, end spray (refused) |
| Margin | the slider |
| Budget | designs per run, seeds, shortlist, per pole set, mesh, rate top |
| Actions | the estimate, Import setup, Generate |

### Option A: one column

Laptop:

```
┌──────────────┬──────────────────────────────────────────────────────────┐
│ SRM designer │ Generate                                                 │
│ ✓ Server: OK │ Preset [Bike ▾]   Name [bike 2026-12-08         ]        │
│ Generate     │ ┌ Load (hard minimum) ──────────────────────────┐        │
│ New search   │ │ Peak power         [  30 ] kW                 │        │
│ ...          │ │ Continuous         [  12 ] kW                 │        │
│              │ │ Bus [ 300 ] V      Max bus [ 420 ] V          │        │
│              │ │ Phase current ≤    [ 170 ] A                  │        │
│              │ └───────────────────────────────────────────────┘        │
│              │ ┌ Box ┐ ┌ Speed ┐ ┌ Cooling ┐ ┌ Margin ┐ ┌ Budget ┐ ...  │
│              │ (each a full-width card, stacked)                        │
│              │ [Import setup]                          [Generate]       │
└──────────────┴──────────────────────────────────────────────────────────┘
```

Phone: the same column. The buttons sit at the end of a long page.

### Option B: two columns of section cards and a sticky action bar (recommended)

Laptop:

```
┌──────────────┬──────────────────────────────────────────────────────────┐
│ SRM designer │ Generate                                                 │
│ ✓ Server: OK │ Preset [ Bike ▾ ]   Name [ bike 2026-12-08       ]       │
│ Generate     │ ┌ Load (hard minimum) ─────┐ ┌ Box ────────────────────┐ │
│ New search   │ │ Peak power     [ 30 ] kW │ │ Outer diam. ≤  [200] mm │ │
│ Runs         │ │ Continuous     [ 12 ] kW │ │ Total length ≤ [180] mm │ │
│ Cases        │ │ Bus           [ 300 ] V  │ │ Pole sets ☑ 6/4 ☑ 8/6   │ │
│ ──────────   │ │ Max bus       [ 420 ] V  │ │ ☑ 12/8 ☐ 16/12          │ │
│ Settings     │ │ Phase current ≤[ 170 ] A │ │ Material [10JNEX900 ▾]  │ │
│              │ └──────────────────────────┘ └─────────────────────────┘ │
│              │ ┌ Speed ───────────────────┐ ┌ Cooling ────────────────┐ │
│              │ │ ○ One speed ● Ratio sweep│ │ ☑ Jacket                │ │
│              │ │ Wheel    [ 1326 ] r/min  │ │ ☐ End spray             │ │
│              │ │ Base / top [ 0.333 ]     │ │   Refused: no oil data. │ │
│              │ │ Ratios   [ 8, 12, 15 ]   │ └─────────────────────────┘ │
│              │ └──────────────────────────┘                             │
│              │ ┌ Margin ──────────────────────────────────────────────┐ │
│              │ │ Margin                             1.232  [Reset]    │ │
│              │ │ 1.00 ├────────────────────────────●──────────┤ 1.30  │ │
│              │ │                       default 1.232 ┘                │ │
│              │ │ Sets the torque each stack is sized for.             │ │
│              │ │ Feasibility does not change.                         │ │
│              │ │ ▲ Below 1.232 the 12 % loss-torque allowance is not  │ │
│              │ │   covered.                                           │ │
│              │ └──────────────────────────────────────────────────────┘ │
│              │ ┌ Budget ▸ 200 designs per run, seeds 0 and 1, ────────┐ │
│              │ │ shortlist 12, 3 per pole set, screening, rate top 5  │ │
│              │ └──────────────────────────────────────────────────────┘ │
│              │══════════════════════════════════════════════════════════│
│              │ 72 runs of up to 12 designs, about 9 nights              │
│              │                         [Import setup]   [Generate]      │
└──────────────┴──────────────────────────────────────────────────────────┘
```

Phone:

```
┌──────────────────────────────────┐
│ ◎ SRM designer     ✓ Server: OK  │
├──────────────────────────────────┤
│ Generate                         │
│ Preset [ Bike ▾ ]                │
│ Name [ bike 2026-12-08       ]   │
│ ┌ Load (hard minimum) ─────────┐ │
│ │ Peak power        [  30 ] kW │ │
│ │ Continuous        [  12 ] kW │ │
│ │ Bus               [ 300 ] V  │ │
│ │ Max bus           [ 420 ] V  │ │
│ │ Phase current ≤   [ 170 ] A  │ │
│ └──────────────────────────────┘ │
│ ┌ Box ┐ ┌ Speed ┐ ┌ Cooling ┐    │
│ (stacked, same fields)           │
│ ┌ Margin ──────────────────────┐ │
│ │ Margin 1.232        [Reset]  │ │
│ │ ├───────────────●──────┤     │ │
│ │ 1.00      1.232       1.30   │ │
│ │ ▲ Below 1.232 the 12 % ...   │ │
│ └──────────────────────────────┘ │
│ ┌ Budget ▸ 200 designs, seeds  ┐ │
│ │ 0 and 1, screening, top 5    │ │
│ └──────────────────────────────┘ │
│ about 9 nights [Import][Generate]│ ← sticky, clear of the nav
├──────────────────────────────────┤
│ Gen │Search│ Runs │Cases│Settings│
└──────────────────────────────────┘
```

### Option C: a stepper

Laptop:

```
│ Generate                                                                 │
│ ① Load ─ ② Box ─ ③ Speed and cooling ─ ④ Margin ─ ⑤ Budget ─ ⑥ Check     │
│ ┌ Step 1 of 6 · Load (hard minimum) ───────────────────────────────┐     │
│ │ Peak power [ 30 ] kW   Continuous [ 12 ] kW   Bus [ 300 ] V ...  │     │
│ │                                       [Back]   [Next: Box]       │     │
│ └──────────────────────────────────────────────────────────────────┘     │
```

Phone:

```
│ Generate · step 1 of 6           │
│ Load (hard minimum)              │
│ Peak power        [  30 ] kW     │
│ ...                              │
│ [Back]              [Next: Box]  │
```

### Recommendation

Option B. It is the approved sketch (Load beside Box), it follows the New search page (`md:grid-cols-2` cards), and the whole form fits one laptop screen. On a phone the sections stack in the sketch's order and the sticky bar keeps the estimate and Generate in reach. A stepper (C) adds five clicks to a form that the Bike preset fills in one. Option A wastes the laptop width and puts Generate at the end of a long scroll.

Margin slider details:

- 1.00 to 1.30, `step` 0.01, `largeStep` 0.05, value shown to 3 decimals. A tick under the track marks the default (the preset's `stack_target`, 1.232 for 10JNEX900).
- The value goes to the shadcn `Slider` as a one-element array, `value={[margin]}`. The base wrapper counts thumbs from the array and draws two thumbs for a plain number.
- A 0.01 pointer step cannot land on 1.232 again, so a Reset button appears whenever the value differs from the default.
- The warning sits in an always-present `role="status"` line, so a screen reader speaks it when it appears. It warns only: Generate stays available.

### Components (base-nova)

- Sections: `Card`, `CardHeader`, `CardTitle`, `CardContent`.
- Form structure: `FieldSet`, `FieldLegend`, `FieldGroup`, `Field`, `FieldLabel`, `FieldDescription`, `FieldError`.
- Numbers with units: `InputGroup`, `InputGroupInput`, `InputGroupAddon`. Name and ratios: `Input`.
- Preset and Material: `Select`, `SelectTrigger`, `SelectValue`, `SelectContent`, `SelectGroup`, `SelectItem`.
- Speed mode and Mesh: `RadioGroup`, `RadioGroupItem`. Pole sets and cooling: `Checkbox`.
- Margin: `Slider`. Actions, Reset and the Budget summary toggle (a `Button` with `aria-expanded`, open choice 3): `Button`.
- New with the CLI in `web/`: `field`, `input-group`, `radio-group`, `checkbox`, `slider`, `toggle-group`.

The Budget field "preset" (screening or full) is labelled "Mesh". "Preset" then keeps one meaning on the page (Bike).

### Accessibility

- `<form aria-labelledby>` pointing at the `h1`. `<title>Generate · SRM designer</title>`.
- `FieldSet` with `FieldLegend` per section and for the pole-set checkboxes. Each checkbox label follows its box.
- Every input has a visible `FieldLabel`. The unit shows in the addon and is also in the label as visually hidden text ("Peak power, in kW"), so the spoken name carries it.
- The speed mode is a `RadioGroup` (2 options). The fields of the other mode are hidden, not disabled.
- End spray is a disabled checkbox with its reason as visible `FieldDescription` text, never a tooltip.
- Errors: `data-invalid` on the `Field`, `aria-invalid` on the control, the `FieldError` text linked by `aria-describedby`. After a failed Generate the first invalid field gets focus. An error clears when the user edits its field.
- Generate stays enabled with invalid input, so the server's 422 can mark the fields. It is disabled only while its request runs (no double post).
- Inputs use `inputMode="decimal"` and 16 px text below `md` (no iOS zoom).
- Slider: the thumb input is named "Margin" (`aria-labelledby` on the root), `aria-valuetext` gives 3 decimals (the root's `format`), arrows step 0.01, Page Up and Page Down step 0.05, Home and End go to 1.00 and 1.30. Reset is named "Reset margin to 1.232".
- Tab order follows the visual order, row by row.

### Reduced motion

Nothing in the form animates. The slider thumb and the warning appear without a transition. The global rule covers shadcn's built-in transitions.

## c) Study page

### Option A: gallery in one column, as approved (recommended)

Laptop:

```
┌──────────────┬──────────────────────────────────────────────────────────┐
│ SRM designer │ bike 2026-12-08   ● Running                    [Cancel]  │
│ ✓ Server: OK │ ratio 12 · jacket · seed 1  designs 7 of 12 · rated 0/5  │
│ Generate     │ ███████████░░░░░░░  about 3 h 10 min left                │
│ New search   │ ◌ Now mapping: 8/6 [outline]                             │
│ Runs         ├──────────────────────────────────────────────────────────┤
│ Cases        │ ☑ Feasible only  ☐ Rated only  Pole set [all ▾]          │
│ ──────────   │ Ratio [all ▾]  Sort [mass ▾] [▲]  [Ranges ▾]  31 of 79   │
│ Settings     ├──────────────────────────────────────────────────────────┤
│              │ x [mass▾] y [torque▾] colour [power▾] [Scatter|Parallel] │
│              │ ┌────────────────────────────────────────┐ ▇ power kW    │
│              │ │   ○      ●  ●                          │ ▇             │
│              │ │ ●    ●       ○     ◆                   │ ▇             │
│              │ └────────────────────────────────────────┘ ● 8/6 ■ 6/4   │
│              │ EM numbers are 15 to 19 % off measured motors, above     │
│              │ the 10 to 15 % target. Close designs compare better.     │
│              ├──────────────────────────────────────────────────────────┤
│              │ Designs                              [Pause updates]     │
│              │ ┌────────────────┐ ┌────────────────┐ ┌────────────────┐ │
│              │ │ [outline]      │ │ [outline]      │ │ [outline]      │ │
│              │ │ 8/6 · ratio 12 │ │ 6/4 · ratio 12 │ │ 12/8 · ratio 15│ │
│              │ │ ✓ Feasible     │ │ ✓ Feasible     │ │ ✗ Infeasible   │ │
│              │ │ 198 × 74 mm    │ │ 192 × 88 mm    │ │ 200 × 61 mm    │ │
│              │ │ 19.1 kg        │ │ 21.4 kg        │ │ 17.9 kg        │ │
│              │ │ 216 N·m        │ │ 230 N·m        │ │ 172 N·m        │ │
│              │ │ 33.0 kW        │ │ 31.2 kW        │ │ 30.8 kW        │ │
│              │ │ ripple –       │ │ ripple –       │ │ ripple –       │ │
│              │ │ rated 0.91/1.58│ │ unrated        │ │ unrated        │ │
│              │ │ binds: power   │ │ binds: OD      │ │ no stroke at   │ │
│              │ │                │ │                │ │ 19890 r/min    │ │
│              │ │ ☐ Compare      │ │ ☑ Compare      │ │ ☐ Compare      │ │
│              │ └────────────────┘ └────────────────┘ └────────────────┘ │
│              │ ════════════════════════════════════════════════════════ │
│              │ 2 of 6 selected   [Compare] [Open as cases] [Clear]      │
└──────────────┴──────────────────────────────────────────────────────────┘
```

Phone:

```
┌──────────────────────────────────┐
│ bike 2026-12-08        [Cancel]  │
│ ● Running · ratio 12 · jacket ·  │
│ seed 1 · designs 7 of 12         │
│ ███████░░░░░  about 3 h 10 min   │
│ ◌ Now mapping: 8/6 [outline]     │
│ ☑ Feasible only  ☐ Rated only    │
│ Pole set [all ▾]  Ratio [all ▾]  │
│ Sort [mass ▾] [▲]  [Ranges ▾]    │
│ 31 of 79 shown                   │
│ x [mass ▾] y [torque ▾]          │
│ colour [power ▾] [Scatter|Parall]│
│ ┌──────────────────────────────┐ │
│ │ ●  ○ ●   ◆                   │ │
│ └──────────────────────────────┘ │
│ EM numbers are 15 to 19 % off …  │
│ Designs          [Pause updates] │
│ ┌──────────────────────────────┐ │
│ │ [outline] 8/6 · ratio 12     │ │
│ │  96 px    ✓ Feasible         │ │
│ │           198×74 mm · 19.1 kg│ │
│ │           216 N·m · 33.0 kW  │ │
│ │           ripple –           │ │
│ │           rated 0.91/1.58    │ │
│ │           binds: power       │ │
│ │ ☐ Compare                    │ │
│ └──────────────────────────────┘ │
│ ...                              │
│ 2 selected [Compare][Cases] [×]  │ ← sticky, clear of the nav
├──────────────────────────────────┤
│ Gen │Search│ Runs │Cases│Settings│
└──────────────────────────────────┘
```

### Option B: split view on a laptop

```
┌ strip ──────────────────────────────────────────────────────────┐
├ filter row ─────────────────────────────────────────────────────┤
│ ┌ plot (sticky) ──────────────┐ ┌ card ┐ ┌ card ┐               │
│ │                             │ └──────┘ └──────┘               │
│ │                             │ ┌ card ┐ ┌ card ┐  (scrolls)    │
│ └─────────────────────────────┘ └──────┘ └──────┘               │
```

Phone: as Option A.

### Option C: tabs

```
┌ strip ─────────────────────────────────────┐
│ [Gallery] [Plot] [Compare (2)]             │
│ (one view at a time)                       │
```

Phone: the same tabs, one view per screen.

### Recommendation

Option A. It is the approved sketch, it is one layout for every width, and the filter row scopes the plot and the cards together (the dataviz "one filter row above everything it scopes" rule). Option B keeps the plot in view but halves the card columns at 1280 px and needs a second scroll container. Option C hides the plot from the cards, and the plot is where the owner spots the good corner.

Details of the recommended page:

- Progress strip: status word, run key as plain words ("ratio 12 · jacket · seed 1"), "designs 7 of 12 · rated 0 of 5", a `Progress` bar on designs, the time left ("about 3 h 10 min left"), and "Now mapping: 8/6" with a still outline and the existing `SrmSpinner`. Cancel while active. Resume when interrupted, cancelled or failed. "Copy as new study" on a 409 that names the run hash. The strip sticks to the top from `md` up. It does not stick on a phone, where it would take a quarter of the screen.
- Filter row: in a `<search>` element. Feasible only, Rated only, Pole set, Ratio, Sort with a direction button, and a Ranges popover with a min and a max input per goal. The count "31 of 79 shown" follows.
- Plot: x, y and colour selects and a `ToggleGroup` (Scatter, Parallel). Scatter: filled markers for feasible designs, hollow (`-open`) for infeasible ones, one marker shape per pole set with a legend, colour on `INFERNO_SCALE` with a titled colour bar, a 1 px outline on every marker so the darkest inferno stop stays visible (as `ParetoPlot`), a heavier `--primary` outline on selected designs, `hovermode: "closest"`. A click on a point opens that design's sheet. Parallel plot: the goals with at least one value, the same colour goal, and its axis brushes write the same ranges as the Ranges popover. Its label, tick and range fonts take the theme colours.
- The accuracy note sits under the plot as two short sentences: "EM numbers are 15 to 19 % off measured motors, above the 10 to 15 % target. Close designs compare better than these absolute values."
- Cards: one per design, 1 column on a phone, 2 from `sm`, 3 from `lg`, 4 from `xl`. Each card is a container: wide cards put the outline beside the numbers, narrow cards stack them. Cards off screen use `content-visibility: auto` with an intrinsic size, so a gallery of hundreds stays fast.
- Live updates: a new card appears as each design line arrives. Pause updates holds new lines and changes to "Show 3 new designs". The progress strip keeps updating.
- Selection bar: appears from one selected design, sticky at the bottom: "2 of 6 selected", Compare, Open as cases, Clear. A disabled button shows its reason as visible text ("This imported study has no spec"), never as a tooltip on a disabled button, which keyboard and touch users cannot reach.
- Compare: a `Dialog` with a `table`: one column per design, one row per number, the first column sticky. The wrapper scrolls sideways on a phone.
- Design sheet: `SheetContent side="right"`, full width on a phone, `sm:max-w-lg` from `sm`. Title in plain words ("8/6, ratio 12, jacket, seed 1") with the key in brackets. Then feasibility and binding limit, a larger outline, all numbers, failed and not-run limits, notes, loss points, the winding, and the actions (open choice 2). The accuracy line closes it.

Sheet and compare dialog, laptop:

```
                              ┌ 8/6, ratio 12, jacket, seed 1 ──── [×] ┐
                              │ (12-jacket-1-c42)                      │
                              │ ✓ Feasible · binds: power              │
                              │ [ outline, 200 px ]                    │
                              │ OD × stack    198 × 74 mm              │
                              │ Mass          19.1 kg                  │
                              │ Torque        216 N·m at base speed    │
                              │ Power         33.0 kW at top speed     │
                              │ Rated         0.91 / 1.58 kW/kg        │
                              │ Limits        bending not run          │
                              │ Loss points   (table)                  │
                              │ Winding       24 turns, 2 paths        │
                              │ [Open as case] [Setup file] [DXF]      │
                              │ EM numbers are 15 to 19 % off …        │
                              └────────────────────────────────────────┘
┌ Compare designs ────────────────────────────────────────────── [×] ┐
│               8/6 · r12      6/4 · r12      8/6 · r15              │
│ OD × stack    198 × 74 mm    192 × 88 mm    170 × 90 mm            │
│ Mass          19.1 kg        21.4 kg        18.6 kg                │
│ Torque        216 N·m        230 N·m        175 N·m                │
│ Power         33.0 kW        31.2 kW        32.1 kW                │
│ Ripple        –              –              –                      │
│ Rated         0.91 / 1.58    unrated        unrated                │
│ Binds         power          OD             torque                 │
│ EM numbers are 15 to 19 % off measured motors (target 10 to 15 %). │
└────────────────────────────────────────────────────────────────────┘
```

Phone: the sheet fills the screen. The compare table keeps its first column and scrolls the design columns sideways inside its region.

### Components (base-nova)

`Badge` (status, feasibility: variant `ok` with `CircleCheck`, variant `outline` with a cross icon), `Progress`, `Button`, `Card` with `CardHeader`, `CardContent`, `CardFooter`, `Checkbox`, `Select` parts, `ToggleGroup`, `ToggleGroupItem`, `Popover`, `PopoverTrigger`, `PopoverContent` (Ranges), `Input`, `Field` parts (Ranges inputs), `Dialog`, `DialogContent`, `DialogTitle`, `DialogDescription` (Compare), `Table`, `TableCaption`, `TableHeader`, `TableBody`, `TableRow`, `TableHead`, `TableCell`, `Sheet`, `SheetContent`, `SheetHeader`, `SheetTitle`, `SheetDescription`, `SheetFooter`, `Separator`. The plots use `Plot` and `plotTheme` from `components/PlotlyPlot.tsx`. New with the CLI: `toggle-group` (added in the Generate task with the others).

### Accessibility

- `<title>bike 2026-12-08 · Study · SRM designer</title>`. The study name is the `h1`.
- Strip: status as a word. The `Progress` bar has the name "Designs done" and the value text "7 of 12". The counts line is `aria-live="polite"` (a design ends every 10 to 20 min, so it seldom speaks). The outline beside "Now mapping: 8/6" is `aria-hidden`, because the text says it.
- Filters: each control has a label. The "31 of 79 shown" count is a polite live region that changes only when a filter changes.
- Plot: a `figure` whose `figcaption` names the axes and the colour ("Mass against torque, colour shows power"). The Plotly SVG is not keyboard friendly, so the card list is its text twin: every point is a card with the same numbers. The Ranges popover gives labelled min and max inputs, the keyboard and touch path for the parallel-plot brushes.
- Cards: a `ul` of `li`. The title is a `button` inside an `h3` named "8/6, ratio 12, jacket, seed 1". Its hit area stretches over the card, and the Compare checkbox sits above it. The checkbox name includes the design ("Compare 8/6, ratio 12, jacket, seed 1"). Selection shows as the checked box plus a border colour, with no layout shift. Feasibility is a word and an icon. The outline image has `alt` "8/6 lamination", `width`, `height` and `loading="lazy"`.
- Selection bar: `role="group"` named "Selected designs". The count is a polite live region.
- Sheet and Dialog: a title names each. Focus moves in, Esc closes, focus returns to the card button or the Compare button.
- Compare table: a `caption`, `th scope="col"` per design and `th scope="row"` per number. The scroll wrapper has `role="region"`, `tabIndex={0}` and `aria-labelledby` the caption, so a keyboard can scroll it.
- Contrast: hollow markers use `--muted-foreground` (5.5:1 on the page).
- Pause updates satisfies WCAG 2.2.2 for the live gallery.

### Reduced motion

- A new card fades in (opacity, 150 ms, no movement) only inside `motion-safe:`. The default is static.
- The strip shows a still outline. `SrmSpinner` already holds a still 8/6 under `reduce`.
- No Plotly `transition` in any layout, no animated relayout, no smooth scrolling.
- shadcn sheet and dialog slides stop under the global rule.

## d) Studies list

### Option A: table on a laptop, card list on a phone (recommended)

Laptop:

```
┌──────────────┬──────────────────────────────────────────────────────────┐
│ SRM designer │ Studies                                       [Generate] │
│ ✓ Server: OK │ Name               Status   Origin    Designs Feas. Rated│
│ Generate     │ bike 2026-12-08 ›   Running  Generated    7      3     0 │
│ ...          │                     8 Dec 09:12              [Delete]    │
│              │ bike full 2026-12-05 › Done  Imported    79     24    10 │
│              │                     7 Dec 21:40              [Delete]    │
└──────────────┴──────────────────────────────────────────────────────────┘
```

(Created and the Delete button are their own columns at full width.)

Phone:

```
┌──────────────────────────────────┐
│ Studies              [Generate]  │
│ ┌──────────────────────────────┐ │
│ │ bike 2026-12-08    Running   │ │
│ │ Generated · 7 designs ·      │ │
│ │ 3 feasible · 0 rated         │ │
│ │ 8 Dec 09:12                  │ │
│ │ [Open]            [Delete]   │ │
│ └──────────────────────────────┘ │
│ ┌──────────────────────────────┐ │
│ │ bike full 2026-12-05  Done   │ │
│ │ Imported · 79 designs · ...  │ │
│ └──────────────────────────────┘ │
```

### Option B: study cards with the best design's outline

```
┌ [outline] bike 2026-12-08 ┐ ┌ [outline] bike full 2026-12-05 ┐
│ Running · 7 designs       │ │ Done · 79 designs              │
│ lightest feasible 18.6 kg │ │ lightest feasible 17.9 kg      │
└───────────────────────────┘ └────────────────────────────────┘
```

Phone: one card per row.

### Option C: one table that scrolls sideways on a phone

```
│ Name ▸ Status ▸ Origin ▸ Designs ▸ … │  ← scrolls inside its region
```

### Recommendation

Option A. It matches the Runs page, so the owner reads both lists the same way. Option B needs a "best design" rule that stage 2 defines (the Pareto finalists). Option C makes the phone user scroll sideways for the status.

### Components (base-nova)

`Table`, `TableCaption`, `TableHeader`, `TableBody`, `TableRow`, `TableHead`, `TableCell`, `Button` (Open as `render={<Link />}`, Delete), `JobStatusBadge`, shadcn `alert-dialog` for the Delete confirmation (new with the CLI), sonner `toast` for a 409. Origin reads "Generated" or "Imported".

### Accessibility

- `<title>Studies · SRM designer</title>`, one `h1`, a visually hidden table caption "Studies".
- The name is the link to the study. Delete has a visually hidden suffix with the study name, so each Delete has its own name.
- The Delete confirmation is an alert dialog that names the study and puts first focus on Cancel.
- An empty list shows one line and a Generate button, as the Runs page does.

### Reduced motion

No motion on the page. The alert dialog's fade stops under the global rule.

## Monitor API contract and tests

### `GET /api/monitor`

Cookie auth, as every `/api` route. It reads files and `statvfs` only. It starts no subprocess and calls no `systemctl`.

```json
{
  "sampled_at": 412873.52,
  "units": [
    {"name": "srm-web.service", "own": true,
     "memory_bytes": 373870592, "memory_peak_bytes": 489140224,
     "memory_high_bytes": 21474836480, "memory_max_bytes": 25769803776,
     "soft_hits": 0, "hard_hits": 0, "oom_kills": 0,
     "swap_bytes": 0, "swap_max_bytes": 4294967296,
     "cpu_usage_usec": 223171315},
    {"name": "bike-full.service", "own": false,
     "memory_bytes": 5883170816, "memory_peak_bytes": 21477134336,
     "memory_high_bytes": 21474836480, "memory_max_bytes": 25769803776,
     "soft_hits": 7297, "hard_hits": 0, "oom_kills": 0,
     "swap_bytes": 0, "swap_max_bytes": 4294967296,
     "cpu_usage_usec": 1072942896478}
  ],
  "machine": {"memory_total_bytes": 32827301888, "memory_available_bytes": 25036460032,
              "swap_total_bytes": 35433476096, "swap_free_bytes": 30308442112,
              "load_1m": 6.45, "load_5m": 6.88, "load_15m": 6.75, "cpus": 16},
  "disks": [{"labels": ["map cache", "study cache"],
             "paths": ["/home/server/srm-forge/cache-bike", "/home/server/srm-forge/cache-bike-studies"],
             "free_bytes": 273461862400, "total_bytes": 361444810752, "stop_bytes": 64424509440}],
  "lanes": [{"lane": "main", "job": null, "queued": 0, "study_id": null},
            {"lane": "quick", "job": null, "queued": 0, "study_id": null},
            {"lane": "study", "job": {"id": "…", "kind": "study", "status": "running", "…": "…"},
             "queued": 1, "study_id": "…"}]
}
```

| Field | Unit | Source | Note |
|---|---|---|---|
| `sampled_at` | s | `time.monotonic()` | Only differences mean anything |
| `units[].name`, `own` | – | cgroup directory name. `own` marks the cgroup named in `/proc/self/cgroup` | Own unit first, then limited siblings by name |
| `memory_bytes` | B | `memory.current` | Includes reclaimable file cache |
| `memory_peak_bytes` | B | `memory.peak` | null when the file is missing |
| `memory_high_bytes`, `memory_max_bytes` | B | `memory.high`, `memory.max` | null for `max` (no limit) |
| `soft_hits`, `hard_hits`, `oom_kills` | count | `memory.events` high, max, oom_kill | Since the unit started |
| `swap_bytes`, `swap_max_bytes` | B | `memory.swap.current`, `memory.swap.max` | null when missing or `max` |
| `cpu_usage_usec` | µs | `cpu.stat` usage_usec | Cumulative |
| `machine.*_bytes` | B | `/proc/meminfo` kB × 1024 | MemTotal, MemAvailable, SwapTotal, SwapFree |
| `machine.load_*` | – | `/proc/loadavg` | 1, 5 and 15 min |
| `machine.cpus` | count | `cpuN` lines of `/proc/stat` | |
| `disks[]` | B | `os.statvfs`, free = `f_bavail × f_frsize` (as `shutil.disk_usage`) | One entry per filesystem of the map cache and the study cache. A folder that does not exist yet uses its nearest existing parent. `stop_bytes` = `MIN_FREE_BYTES` on the study cache's filesystem, else null |
| `lanes[]` | – | `JobRunner.lane_states()` | Per lane: the running `JobOut` (null when idle), the queued count, and `study_id` for a study job |

Cost per request: about 30 small file reads, 2 `statvfs` calls and one store row per busy lane. Under 1 ms.

### Per-unit CPU %

The browser computes it from two responses: CPU % = 100 × (u₂ − u₁) / ((t₂ − t₁) × 10⁶ × cpus), where u is `cpu_usage_usec` of the same unit name, t is `sampled_at` and cpus is `machine.cpus`. It is null with no earlier sample, when t₂ ≤ t₁, or when u₂ < u₁ (the unit restarted). At a 5 s refresh it is the mean over the last 5 s. The server keeps no state, so a laptop and a phone each get a correct value.

### Refresh and pause

- The page refreshes every 5 s, the chip every 30 s. Both use the query key `["monitor"]`, so the chip shows the page's fresher data while the page is open.
- A hidden tab does not refresh (TanStack Query's default `refetchIntervalInBackground: false`). Returning to the tab refreshes once (`refetchOnWindowFocus`).
- Pause updates freezes the shown snapshot (the chip's 30 s reads go on in the background).
- After a failed read the page keeps the last numbers and shows the stale line.

### Tests

Backend, `tests/web/test_web_monitor.py` (the readers take a `root` path, so the tests build a fake `/sys` and `/proc` tree under `tmp_path`):

1. Own unit first, then siblings with a limit. Units without limits (`max`) and scopes such as `tmux-spawn-*.scope` without limits are left out. bike-full's fields equal the written numbers (20 GiB, 24 GiB, 7297 hits, 0 kills).
2. `max` and missing optional files (`memory.peak`, `memory.swap.*`) read as null. A unit whose `memory.current` vanished is skipped.
3. No cgroup v2 line in `/proc/self/cgroup` gives no units.
4. Machine numbers from fake `meminfo`, `loadavg` and `stat` (kB × 1024, floats, CPU count).
5. Two cache paths on one filesystem give one disk entry with both labels and the stop line. A missing study cache folder uses its parent.
6. The route needs the login cookie (401 without it), answers 200 with every lane, and still answers with `subprocess.Popen` patched to raise.
7. `JobRunner.lane_states()` with a running study, a running evaluate and one queued evaluate (`tests/web/test_web_jobs.py`).

Frontend (vitest, the repo's `createRoot` and `act` helpers):

1. `lib/monitor.test.ts`: each verdict branch, the disk margin, the worst-state order, `cpuPercent` (50 % for 8 × 10⁶ µs over 1 s on 16 CPUs, null after a restart), `gib` formatting.
2. `ServerChip.test.tsx`: a link to `/server` whose text holds "Server:" and the state word. The icon is `aria-hidden`.
3. `ServerPage.test.tsx`: meters with `role="meter"` and the GiB value text, lanes with links, the status line speaks once per change of state, Pause freezes the numbers and relabels the button.

## Open choices

1. Put a status chip at the top of the sidebar (in the header on a phone) that opens a new Server page, with no new nav item, so the phone nav stays at 5 items. Recommendation: yes.
2. Move Export setup and Export DXF from the selection bar into each design's side sheet. The bar keeps Compare, Open as cases and Clear. Reason: both exports act on one design, so in the bar they stay dead until exactly one card is ticked. Recommendation: yes.
3. Fold the Budget section into one summary line ("200 designs per run, seeds 0 and 1, screening, rate top 5") that opens on a tap. The Bike preset fills it. Recommendation: yes.
4. Warn at 80 % of the 20 GiB soft limit (16 GiB) and when the disk has under 100 GiB free (40 GiB above the 60 GiB stop line). Recommendation: yes.

## Sources

Skills loaded with the Skill tool on 2026-12-07: `shadcn`, `modern-web-guidance`, `ui-ux-pro-max:ui-ux-pro-max`, `ui-ux-pro-max:design-system`, `dataviz`.

- shadcn: `SKILL.md` rules (forms, composition, base versus radix, styling). Component index at ui.shadcn.com/docs/components (read 2026-12-07: no meter). Base slider source (`apps/v4/registry/bases/base/ui/slider.tsx`): thumbs are counted from an array value. Base UI 1.8.0 typings and code in `web/node_modules/@base-ui/react` (`meter`, `slider/thumb`: the thumb takes its name from the root's `aria-labelledby` and its value text from `format` or `getAriaValueText`).
- modern-web-guidance guide ids: `progress`, `efficient-background-processing`, `slider`, `card`, `dialog`, `responsive-table`, `motion`, `animate-element-entry-exit`, `accessibility`, `forms`, `color`, `toolbar`.
- ui-ux-pro-max: `--design-system` for a dark engineering dashboard. Its pattern "Real-Time / Operations" gave the live label with an update time, the stale state and the pause. Its palette, fonts and effects are overruled (rule 1). UX rows "Content Jumping", "Color Only", "Submit Feedback", "Auto-Rotating Content Controls", "Sticky Navigation". Chart rows "Correlation / Distribution" (range inputs replace brushing) and "Performance vs Target" (bullet). Stack `shadcn` rows "Use Field for input structure" and "Display field errors".
- design-system: three-layer tokens. The repo's semantic tokens in `web/src/index.css` are the layer every new part uses. No new tokens are needed.
- dataviz: `choosing-a-form.md` (meter list, stat tile), `marks-and-anatomy.md` (meter fill carries severity, markers of at least 8 px), `interaction.md` (tooltips never gate, one filter row), `anti-patterns.md`. `scripts/validate_palette.js` run on `LINE_COLORS` and the status trio, dark mode, surfaces `#0a0a0a` and `#111111`.
- Server facts: `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/{srm-web,bike-full}.service/*`, `/proc/meminfo`, `/proc/loadavg`, `/proc/pressure/*`, `systemctl --user show srm-web.service -p MemoryHigh -p MemoryMax -p MemorySwapMax`, `df` of `/`, all read on 2026-12-07.
- Contrast: WCAG ratios of the theme tokens computed from `web/src/index.css`.
