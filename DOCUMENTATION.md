# llukset-viewer: internal documentation

Code-level reference for this repository: architecture, data contracts, invariants (many enforced by
tests) and where each kind of change goes. User-visible behaviour is specified in `README.md` and is
not repeated here.

**Keeping this file current**
- One numbered section per module. A change to a module updates its section in the same commit:
  `build.py` → §4–5, `template.html` → §6, tests → §7, publishing → §8. New how-tos go in §9, newly
  found pitfalls in §10, and every change adds one line to §11.
- Point at code by file plus function, constant or `// ---- Section` marker (all greppable), never by
  line number.
- If this file and the code disagree, the code wins: fix this file.

## 1. Overview
- Static GPS-track viewer. `build.py` (Python ≥ 3.11, standard library only) reads track files and
  fills `template.html` into one self-contained page, `site/index.html`. No backend, bundler, npm or
  Python packages.
- Inputs: u-blox UBX logs (NAV-PVT), GPX, CSV. One file = one track, named by its file stem.
- Page: Leaflet map, linked SVG charts (speed, height, UBX receiver values), a timeline strip, one
  shared cursor in three modes (Time = wall clock, Distance, Spot = compare passes through a point),
  EN/FI texts, hover hints.
- Page runtime dependencies: Leaflet 1.9.4 from jsDelivr (SRI-pinned) and OpenStreetMap tiles. If
  either fails, the page shows a note and the charts still work.

## 2. Files
| Path | Role |
|---|---|
| `build.py` | CLI: read → analyse → embed JSON → `site/index.html` |
| `template.html` | The whole page: HTML, CSS, one inline script; placeholders `__TITLE__`, `__DATA__` |
| `tests/test_build.py` | unittest suite for `build.py`, plus static checks on `template.html` (`tests/__init__.py` is empty, for discovery) |
| `.github/workflows/deploy.yml` | GitHub Pages: on push to `main`, build from `data/*.ubx` (plus `presets.json`) and publish `site/` |
| `README.md` | User-facing spec of every feature; update it with any visible change |
| `presets.json` | Optional `{name: link}`; each name becomes `site/<name>/index.html`, a redirect to `../#…` |
| `data/` | Real recordings, `*.ubx`, tracked and published. Filenames are `area_base_rider_date` with riders as letters, never names. Tests never use it |
| `site/` | Build output (gitignored) |
| `.gitignore` | Keeps `site/` and `__pycache__/` out of git |
| `gps-viewer-demo.html` | Old standalone prototype with one embedded simulated track; not built or referenced. Leave it alone unless asked |
| `LICENSE` | MIT |

## 3. Commands
```sh
python build.py                     # every data/*.ubx, sorted by filename; GPX/CSV there are only counted
python build.py a.gpx b.ubx c.csv   # exactly these files, in this order, kinds mixed
python -m http.server -d site       # preview on http://localhost:8000 (file:// can leave map tiles blank)
python -m unittest                  # from the repo root
```
Options: `--title` (browser tab only, default `GPS tracks`), `--smooth S` (GPX/CSV speed window,
default 20 s), `--trim M` (metres cut from both ends of each track, default 0), `--max-points N`
(GPX/CSV cap, default 4000), hidden `--out PATH` (used by tests). One bad file stops the build with
`sys.exit("Could not read <file>: <why>")`, and nothing is written.

## 4. build.py
Pipeline: `find_tracks` → reader → `analyse` → `thin` (GPX/CSV only) → `load_track` → `render` → write.
- **Readers** (`READERS`, by lower-case suffix; any other suffix → `read_csv`) return segments: lists
  of `(lat, lon, unix_s, height|None)` points. UBX points add `(kmh, receiver_tuple)`. A new segment =
  a recording gap: no line and no distance across it.
  - `read_gpx`: one segment per `<trkseg>`; namespace-agnostic; points without `<time>` dropped.
  - `read_csv`: delimiter from the header line (`;` or tab if present, else `,`); decimal commas;
    columns matched case-insensitively by the `COLUMNS` aliases (lat, lon, time required; height
    optional); one segment.
  - `parse_time`: a number = Unix s (ms if > 1e11); else ISO 8601; no zone = UTC.
  - `read_ubx`: finds `b5 62 01 07` frames and checks the Fletcher checksum (`ubx_checksum`). After a
    bad frame it resyncs from the next byte. Other messages, NMEA and garbage are skipped.
    - Payloads under 92 bytes (pre-M8) are skipped. A file that has only those gets an explanatory
      error.
    - An epoch is kept only with fixType 3 or 4, gnssFixOK, a valid date and time, and not
      invalidLlh. `sec = 60` (leap second) and negative `nano` are handled.
    - Each point gets hMSL as height and the 3D speed √(velN²+velE²+velD²) in km/h.
    - Each point also gets the receiver tuple, in `UBX_FIELDS` order:
      - carr: flags bits 6–7; 0 none, 1 float, 2 fixed
      - hAcc and vAcc in m; sAcc in km/h
      - corrAge: flags3 bits 1–4, the raw code
      - pDOP
      - course: headMot, 0–360°; courseAcc in °
    - A new segment starts when a step exceeds max(1 s, 2.5 × median step).
- **`analyse`** works per segment:
  - Sort by time, drop repeated timestamps, and skip segments with < 2 points.
  - Distance: cumulative great-circle distance (`metres`).
  - Speed: UBX as measured. GPX/CSV: distance/time over a centred `--smooth` window.
  - `--trim` keeps rows with `trim ≤ m ≤ total − trim`. Time and distance then restart at 0 from the
    first kept row, and that row's Unix time is `start`.
  - Rounding:
    - GPX/CSV: 6 dp degrees, 0.1 s, 0.1 m, 0.1 m height.
    - UBX: 7 dp degrees, 1 ms, 1 cm, 1 mm height.
    - Speed: 0.01 km/h.
- **`thin`**: GPX/CSV only, every k-th row plus the last. UBX keeps every point.
- **`load_track`**: rows with 8 items (receiver data) become the 7-column `points` plus `ubx`
  columns, and are never thinned.
- **Presets** (`PRESETS`, `read_presets`, `preset_page`): `presets.json` maps a name
  (`[A-Za-z0-9_-]+`) to a link; only its `#…` part is kept. `main` writes `<out dir>/<name>/index.html`,
  which calls `location.replace("../#…")` (plus a plain link). A bad file stops the build like a bad
  track. Tests point `build.PRESETS` at their temp dir.
- **`render`**: one regex pass fills `__TITLE__` (HTML-escaped) and `__DATA__` (compact JSON with
  `<` written as `\u003c`). This way neither can inject the other or end the script.

## 5. Data contract (build.py → page)
`__DATA__` is an array of tracks in file order:
```
{"name": stem, "start": unix_s_utc,
 "points": [[lat, lon, s, m, kmh, height|null, segment], ...],
 "ubx": {"carr": [...], "hAcc": [...], ..., "courseAcc": [...]}}   // UBX only: one value per point, UBX_FIELDS order
```
In the page, each row is extended in place (top of the script):

| Index | Constant | Value |
|---|---|---|
| 0, 1 | | lat, lon |
| 2 | `SEC` | s from the track's start (pass rows: from crossing the spot) |
| 3 | `DIST` | m from the start (pass rows: clean distance) |
| 4 | | km/h (pass rows: raw speed) |
| 5 | | height or null |
| 6 | | segment; lines never join across segments |
| 7 | `SPOT` | m from the spot (passes only) |
| 8 | `GAP` | s lost to the reference (passes only) |
| 9–16 | `XF` order; `CARR` 9, `CORR` 13, `COURSE` 15 | UBX receiver values; null for GPX/CSV |
| 17 | `CLK` = `TIME` | timeline seconds: wall clock with gaps over 60 s cut out |

`mode` is the x-axis column itself: Time 17, Distance 3, Spot 7. The mode buttons carry it in
`data-m`, and the code reads `row[mode]` everywhere.

## 6. template.html
- CSS is in one `<style>` block, and the script is one inline (non-module) script.
- Top-level code runs in order. Its sections are marked `// ---- Name`: Texts, Timeline, Raw speed,
  Map, Lists, Charts, Timeline at the top, RTK filter, Spot, One shared value, Hints, Language.
- Start-up happens at the end: `applyLang(); ticked(); openHash(true)`.

### 6.1 DOM
| Area | Elements |
|---|---|
| Timeline | `#strip` › `#tlbase` (lines, axis), `#tlwin` (pass windows), `#tlcur` (cursor marks), `.use` file tick boxes |
| Header | `#xsel`/`#xboxes` (UBX chart ticks), `.mode button[data-m]` (`#mspot` = Spot), `#lhints`/`#hints`, `.lang button[data-l]` |
| Right column | `#map`; `.ctl` with `fieldset.spot` (`#spick`, `#shere`, `#sflip`, `#sclear`, `#sbefore`, `#safter`, `#sradius`, `#ljump`/`#sjump`) and `#fcarr` (buttons `data-c` 0/1/2, `#fnone`); `#note`, `#empty`; `#panel` › `#tracks`, `#passes` |
| Charts | `#cs` speed, `#ch` height (figure `#fh`), `#cg` time lost (figure `#fg`), `#xfigs` UBX charts |
| Play bar | `#bstop`, `#bback`, `#play`, `#bfwd`, `#slider` (0–1000), `#where` › `#wt`, `#wd` |
| Hint box | `#tip` |

### 6.2 State
- `T[]` holds one object per file:
  - Base fields: `{name, start, P (rows), last, i, cls/color/dash, use (timeline tick: file in use),
    on (ticked in the list; all at start), ok (RTK mask), rx (UBX), join (1 where points i
    and i+1 share a segment)}`.
  - Fields added later:
    - `cut` and `lane` (timeline)
    - `raw`, `cd`, `good` and `piece` (`cleanTrack`)
    - Leaflet layers and list elements
    - `r`: the row at the cursor
- `passes[]` exists in Spot mode: `{pass: true, track, n, name, P, tc (crossing time, s from the
  track's start), D (clean distance at the crossing), full, through, atSpot, ...}`.
- Globals:
  - `mode`, `cur` (cursor value in the mode's column), `playing`
  - `spot {at, dir, before, after, radius, jump, ref}`
  - `carrMin` (0 all, 1 float + fixed, 2 fixed)
  - `rxOn`, `arrowsOn`, `LANG`/`LI`, `hintsOn`
- `items()` returns the passes in Spot mode, otherwise the `used()` tracks. `shown()` returns the
  items with `on`.
- `look(i)` gives the colours `--c1`…`--c8`, dashed from the 9th item. Tracks take colours in file
  order and passes in pass order. Leaving a file out never recolours the others.

### 6.3 Update cycle (keep `go` cheap)
- `refresh(v)` runs after any tick or setting change:
  - It updates the map layers (`place`), the messages and the button states.
  - Then it calls `draw()` and `go(v, true)`.
  - It never moves the map: `fitBounds` runs only at load and when a `#spot` link opens.
- `draw()` redraws every active chart (axes, grid, grey lines), then calls `paintFilter()` and
  `tlDraw()`.
- `refilter()` and `paintFilter()` redraw only the coloured (RTK-filtered) lines and the "km, min"
  line under each track.
- `go(v)` interpolates each shown item at `cur` (`atBy`). It then moves the map markers, the chart
  cursors and dots, the readouts, the timeline marks and the slider.
- Each chart is three stacked SVGs in `.plot`:
  - base: grid, axes, grey lines
  - `.lit`: coloured lines
  - `.over`: cursor and dots

  `pathD` keeps at most the first, lowest, highest and last point per pixel column. Coordinates are
  in tenths of a pixel under `scale(.1)`.
- Each item on the map has:
  - a white casing, a grey `faded` line and the coloured `lit` runs
  - a dot, or for UBX a course arrow

  `mapKeep` thins the lines (Douglas–Peucker, 5 cm). Colours come from CSS classes, so they follow
  dark mode.

### 6.4 Modes, axis, playback
- Time: x = `CLK`, from the first shown track's start to the last one's end.
- Distance: x = `DIST`, from 0.
- Spot: x = `SPOT`, from −before to +after.
- `setMode` keeps the lead (first shown) item in place between Time and Distance. Leaving Spot
  returns to that ride's moment, and entering Spot starts at the spot.
- Play runs the whole axis in 40 s (`requestAnimationFrame`), and the map pans to keep the lead item
  visible.
- `step(±1)` moves to the previous or next recorded point of the lead item.
- Stop goes back to the start (in Spot mode, to the spot).

### 6.5 Timeline (`tl`, `TL`)
- The timeline is on when every track has a finite `start`, which build.py always provides.
- `stretches(list)` merges recordings that are less than `TL.cut` (60 s) apart.
  - `tl.pieces` covers all files (the strip).
  - `tl.axis` covers only the files in use (Time mode).
  - `clkOf` and `clockOf` convert between clock and timeline seconds.
  - `setAxis()` rewrites every row's `CLK`.
- Rows are assigned greedily, earliest recording first.
- Drawing:
  - `tlBase` redraws only when the width changes; setting `tl.w = 0` forces it.
  - `tlDraw` draws the pass windows and the marks.
  - `tlMove`, called from `go`, moves the marks.
  - `tlJump` handles click and drag.
- File ticks: `useBox` → `useFile(t, on)`.
  - A file left out drops out of the lists, map, charts, y-ranges, Time axis and passes, but stays
    grey on the strip.
  - Its ticks, passes and reference come back with it.

### 6.6 GPX/CSV cleaning (`cleanTrack`)
- Speed is the raw point-to-point speed.
- A step faster than `spot.jump` ("Ignore jumps over", default 60 km/h) is skipped. After 3 skips in
  a row, the next fast step starts a new piece instead.
- The output is `raw`, `cd` (clean distance), `good` and `piece`.
- UBX tracks keep the receiver speed, and nothing is skipped.
- `cleanTrack` reruns for all tracks when `jump` changes.

### 6.7 Spot mode (`findPasses`, `rebuildPasses`, `computeGaps`)
- Finding visits: each track piece is checked in local metres around the spot (`toXY`).
  - A segment closer than `radius` starts a visit.
  - The visit closes when the ride gets more than 2 × radius away.
  - `heading` takes the direction from 15 m before to 15 m after the crossing.
- Direction:
  - For a new spot, `spot.dir` comes from the first pass of a ticked ride (otherwise any ride in use).
  - Passes with heading · dir > 0 count, and `otherWay` counts the rest.
- Pass rows cover `[D − before, D + after]`. Their ends are interpolated with `lerpRow`: the RTK and
  correction-age codes come from the nearer point, and the course turns the short way round.
- Default ticks, per ride: the passes moving ≥ 5 km/h at the spot, otherwise the ride's quickest full
  pass.
- Reference:
  - The default is the quickest full pass overall.
  - `refChoice` keeps the current reference across file toggles.
  - `refWanted` carries it to a new spot set with Spot here along the reference.
  - `passTicks` keeps the ticks across file toggles.
- `GAP = sign(x) · ((t − t_at_spot) − (t_ref(x) − t_ref_at_spot))`. It is 0 at the spot, and a
  positive value means time lost.
- Passes of left-out files are still found, so the colours stay put, and are then dropped.
- `sbefore`, `safter`, `sradius` and `sjump` clamp and round to 0.01. When a spot is set, a change
  rebuilds the passes with `keep`, so their ticks and the reference stay (matched by ride and
  crossing time; a `jump` change can move a crossing, and such a pass gets its default tick).
- Timeline pass windows (`tlPasses`): a click toggles the pass, and a second click on the same
  pass within 400 ms (`winClick`) ticks only it. This is hand-made because each click redraws
  the windows, so the browser's `dblclick` is unreliable there. Both call `saveHash`.

### 6.8 UBX extras and RTK filter
- `XCHARTS` has one small chart per receiver value (`k` = row index).
  - They are ticked in `#xsel`, which shows while a UBX track is shown.
  - The same row of ticks has "Course arrow on the map".
  - The receiver's names stay in English (`lang="en"`).
- `gapBox`/`gapLab`: the Time lost chart's (`#fg`) tick, placed after RTK solution's in `#xboxes`;
  with UBX data `#fg` is moved into `#xfigs` under the RTK chart. `draw()` shows `#xsel` when UBX
  is shown or in Spot mode with passes, hiding the gap tick outside Spot mode and the receiver
  ticks without UBX. The gap tick's text follows the page language (`gapLab.lang` in `applyLang`).
- The RTK buttons set `carrMin`. `ok[i]` is true for a GPX/CSV point, or when `carr ≥ carrMin`.
  Stretches that fail stay grey on the map and in the charts.
- `fitControls()` shows the jump field only while a GPX/CSV file is in use, and the RTK buttons only
  while a UBX file is in use.

### 6.9 Texts, hints, persistence
- Texts:
  - Every UI string lives in `TX` as `key: ['English', 'Finnish']`, as strings or functions.
  - `tx(key, ...args)` returns the text in the current language.
  - `num()` writes Finnish decimal commas, and `day()`/`hm()` format dates and times.
- Static elements:
  - `data-tx="key"` holds plain text only, because `applyLang` replaces its `textContent`.
  - Accessible names use `aria-label="English" data-tx-aria="key"`.
  - `setLang` also renames and re-renders the passes, redraws the timeline and calls `refresh`.
- Hints:
  - Register with `hint(el, () => ({h, b, i}))`: heading, help and info.
  - `h` and `b` show only with Hints on; `i` always shows.
  - One `#tip` box is driven by global pointer and focus listeners (500 ms delay, touch ignored).
  - Never use `title` attributes. SVG `<title>` children (the timeline's hover text) are fine.
- Persistence:
  - `localStorage`, always wrapped in try/catch: `gps-track-viewer.lang`, `gps-track-viewer.hints`.
  - URL: `#` + `&`-joined parts, any of them left out:
    - `spot=lat,lon,bearing,before,after,radius,jump`
    - `use=name,…`: the files in use, written only when some are left out
    - `pass=name:n,…`: the ticked passes (pass number `n` as in the list), written whenever a spot is set
    - Names are `encodeURIComponent`'d.
  - `saveHash` writes it (`replaceState`) from `rebuildPasses`, `useFile` and a pass's tick box.
    `openHash` reads it at load and on `hashchange`: it applies `use` (via `useFile`; names that match
    no file are ignored), then the spot; `pass` goes through `ticksWanted`, which `rebuildPasses`
    applies after its default ticks. What a link leaves out goes back to the default. Old
    `#spot=…`-only links still work.

### 6.10 Layout and style
- CSS variables come in a light set and a `prefers-color-scheme: dark` set.
- One column by default: `.side`, `.top` and `.plots` are `display: contents`.
- From 1000 px:
  - The page is a grid with the charts on the left.
  - A sticky right column holds the map (3/4 width) next to `.ctl`, and `#panel` below them.
- Under 600 px, a container query puts the UBX ticks on their own line.
- `hover: none` hides the Hints box.

## 7. Tests (`tests/test_build.py`)
- Setup:
  - unittest only.
  - Every track is simulated in a temp dir (`simulate`, `gpx`, `csv_semicolons`). `nav_pvt` and
    `ubx_ride` pack real NAV-PVT frames.
  - Data-folder tests swap `build.DATA`.
  - `Folder.build()` runs `main()` with `--out` and reads the JSON back with the regex
    `const T = (\[.*?\])\.map\(`, so that line's shape must stay.
- Covered:
  - segments and gaps, speed, CSV formats, missing heights
  - file order and the data-folder rules
  - errors that name the file
  - `--max-points`, `--trim`, start times
  - escaping of names and title
  - UBX parsing: checksum, noise, a cut-off frame, the fix filter, leap second, negative nano, the
    gap rule, receiver values and units, no thinning, no smoothing
- Static checks on the template:
  - exactly one `__DATA__` and one `<title>__TITLE__</title>`
  - names go in via `textContent = t.name`, never `innerHTML = t.name`
  - no `title="…"` and no `.title =`
  - `#tip` and `id="hints" checked` exist, and hint text goes in via `e.textContent = s`
  - `TX` has more than 100 keys
  - each `data-tx` element's inline text equals its key's English text; so does each
    `data-tx-aria` element's `aria-label`, which must come before `data-tx-aria`
  - every `tx('key'` call in the script has a `TX` entry
- The page's JavaScript behaviour has no automated tests.

## 8. Publishing and privacy
- `deploy.yml` runs on a push to `main` or by hand:
  - Python 3.13.
  - `python build.py --title "…"`: every `data/*.ubx`, sorted by name, plus the preset pages.
  - It uploads `site/` to GitHub Pages.

  Options for the public page go on that build line.
- The UBX logs are public in the repo, even when `--trim` hides their ends on the page. Rider
  names must not appear in filenames, presets or docs (they are letters: M, P).

## 9. How to change things
| Change | Where |
|---|---|
| New input format | A reader returning segments of 4-tuples, registered in `READERS` (6-tuples mean receiver data and are treated like UBX); decide whether `find_tracks` picks it up from `data/`; tests; README "Use your own tracks" |
| New UBX receiver value | `read_ubx` tuple and `UBX_FIELDS` → `XF` (same order) → `CLK` (= 9 + `XF.length`) and the Time button's `data-m` → an `XCHARTS` entry and its `about…` text → `lerpRow` if it is a code or an angle → tests, README table |
| New UI text | A `TX` entry in both languages; markup with `data-tx`/`data-tx-aria` and the English inline; `tx('key')` in the script |
| New control | Markup + `hint(el, …)`; if it applies to one kind of file, show/hide it in `fitControls` |
| New chart | A `charts` (or `XCHARTS`) entry + a `.plot` with base, `.lit` and `.over` SVGs |
| Spot defaults or link format | `spot`, the inputs' `value`, `saveHash` and `openHash`, README |
| A preset | `presets.json` (a link copied from the page) |
| Public page options | The build line in `deploy.yml` |

After any change: run `python -m unittest`, update README for visible behaviour, and update this
file for internals.

## 10. Pitfalls and known issues
- Column numbers are literals in several places: `CLK = 17`, `data-m="17"`, the `XCHARTS` `k`
  values and `.slice(9)` in pass rows. Moving a column means updating all of them.
- Preset and link pass numbers depend on the spot, direction and radius, and file names on the
  build's files: a link made on one build may tick other passes, or none, on another.
- Unknown file extensions are read as CSV.
- `python build.py` without arguments ignores GPX/CSV files in `data/` (the README says "for now").
  The deploy uses only the UBX logs.

## 11. Changelog
Newest first, one line each: date, change, sections updated.
- 2026-12-19: Every track ticked at start, not only the first 5 (§6.2).
- 2026-12-19: Publish the UBX rides instead of the GPX ones; UBX logs renamed and tracked; first preset (§2, §8).
- 2026-12-19: Before/After/Radius/Jump keep pass ticks; double-click a timeline pass window to tick only it (§6.7).
- 2026-12-19: Time lost chart tickable, under the RTK solution chart (§6.8).
- 2026-12-19: Links carry file (`use=`) and pass (`pass=`) ticks; `presets.json` pages; fractional jump links open (§2, §4, §6.9, §9, §10).
- 2026-12-19: File created, describing commit `fa4b45a` (branch `spot-comparison`).
