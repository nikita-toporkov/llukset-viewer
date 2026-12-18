# Task: add multiple tracks and a speed filter to the GPS viewer

## Goal

Extend this working single-track viewer so that a visitor can:

1. tick and untick several GPS tracks
2. filter points by speed

Build on the existing files. Do not rewrite the project from scratch.

## What exists now

| File | Role |
|---|---|
| `build.py` | Reads one GPX or CSV from `data/`, calculates distance and smoothed speed, writes `site/index.html` |
| `template.html` | The page: Leaflet map, two SVG charts (speed, height), slider, play button, time/distance switch. `__TITLE__` and `__DATA__` are filled in by `build.py` |
| `.github/workflows/deploy.yml` | Runs `build.py` on each push to `main` and publishes `site/` to GitHub Pages |
| `data/track.gpx` | A simulated sample, not a real ride |
| `README.md` | Instructions for the user |

Each point is a row: `[lat, lon, seconds, metres, km/h, height or null, segment number]`.
Seconds and metres count from the start of the track. A new segment number means a
recording gap: lines must break there, and the gap adds no distance.

Read all of these files, run `python build.py`, and look at the page before changing anything.

## Constraints

- The site stays static. Python runs only at build time; everything interactive is JavaScript in the browser.
- `build.py` uses only the Python standard library (3.11+).
- The page stays one HTML file with plain JavaScript. Leaflet from the CDN is the only library; keep its `integrity` attributes.
- Keep the OpenStreetMap attribution visible.
- Everything that works now keeps working: time/distance switch, play, dragging on charts, tapping the map, dark mode, phone layout, keyboard control of the slider.

## Part 1: multiple tracks

### build.py

- Process every `.gpx` and `.csv` in `data/`, sorted by filename. Also accept several files as command-line arguments. Exit with a clear message if there are none.
- Treat each file as one separate trip, with its own start time and distance of zero.
- Apply `--trim`, `--smooth` and `--max-points` to each track separately.
- Change `__DATA__` to a list of `{"name": ..., "points": [...]}`. Use the filename without its extension as the name.
- Names are now text inside a `<script>` block, so escape `<` as `\u003c` in the JSON. In the page, insert names with `textContent`, never `innerHTML`.
- If one file can't be read, stop the build and name that file.

### Page

- Show one checkbox per track, with its colour and name. Tick the first 5 at the start and leave the rest unticked.
- With only one track, hide the checkboxes.
- Colour now means the track, not the measurement. Use the same colour for a track on the map, both charts and the checkbox. It must not change when other tracks are hidden.
- Colours in order (light / dark mode):
  1. `#257de0` / `#338ced`
  2. `#f47230` / `#e76624`
  3. `#00b894` / `#00a888`
  4. `#f2a600` / `#d28e05`
  5. `#ee7fac` / `#e24d8b`

  From the sixth track, repeat the colours with a dashed line.
- Draw all ticked tracks on the same two charts. Keep speed and height as separate charts; never put both on one chart with two y-axes.
- The x-axis covers the longest ticked track. The y-axes cover all tracks, so they don't jump when one is ticked.
- The slider sets one shared time or distance from the start. Every ticked track shows a dot at that value on the map and both charts. A track that is already over keeps its dot at its last point and is marked "finished".
- List the current speed and height for each ticked track next to its name.
- When switching between time and distance, keep the first ticked track at the same place.
- Tapping the map jumps to the nearest point on any ticked track.
- Fit the map to the tracks at the start only. Ticking a box must not move the map.
- If nothing is ticked, show "Tick a track to see it" and disable the slider and play button.

## Part 2: speed filter

- Add a minimum and a maximum speed control, with the values shown in km/h. The range runs from 0 to the highest speed in all tracks, rounded up. Add a Reset button.
- Use two labelled range inputs. Do not let the minimum go above the maximum.
- Points outside the range fade to grey on the map and both charts. Do not remove them, and do not close up the time or distance axis.
- Draw the faded route underneath and the matching parts in colour on top. A stretch between two points is coloured only if both points match.
- For each ticked track, show the distance and time of the coloured stretches, for example "12.4 km, 38 min in range". Do not count recording gaps.
- If nothing matches, say so and keep the faded route visible.
- The filter affects all ticked tracks. The dots and the slider ignore it.

## Performance and layout

- It should stay smooth with 5 tracks of 4,000 points. Moving the slider must move only the dots, cursor lines and numbers, never redraw the lines. Limit filter redraws to one per animation frame.
- On a 390 px wide phone, nothing may scroll sideways, and the slider stays reachable at the bottom. Put the checkboxes and filter in a section that can be collapsed.
- `template.html` scopes its chart styling to `figure svg`. Keep that: a plain `svg` rule also hits Leaflet's drawing layer and makes the track disappear.

## Checks before you finish

1. Write tests with Python's `unittest` in `tests/` for: GPX with two segments, CSV with semicolons and decimal commas, missing heights, several files, trimming, and a filename containing `</script>` or `&`. Generate simulated tracks in the tests. Don't add test tracks to `data/`.
2. Build a page with 3 simulated tracks of different lengths and open it in a real browser. Try each feature above, at phone and desktop widths, in light and dark mode. Check that the console has no errors.
3. Build with only `data/track.gpx` and check that the page still works as it did.
4. Serve it with `python -m http.server -d site` and check that the OpenStreetMap background loads. This has not been tested yet.
5. Check that the action versions in `deploy.yml` exist. The workflow has never been run.

Update `README.md` with the new features. Keep its privacy warning: `--trim` changes only the page, so in a public repo the original files in `data/` still show where a track starts.

Do not push or publish anything without asking me. At the end, tell me what you changed and what you could not test.
