# GPS track viewer

A map with linked speed and height charts for one or more tracks. Moving the slider moves
every track's point on the map and in both charts.

## Use your own tracks
Put your `.gpx` or `.csv` files in `data/`. Each file is one trip, and its name (without
`.gpx` or `.csv`) is the track's name on the page. Tracks are listed in filename order.
A CSV needs columns for latitude, longitude, time and height. Commas, semicolons and decimal
commas all work, and the height may be missing.

## What the page does
- **Tracks:** each track has a checkbox with its colour and name. The first 5 are ticked at the
  start. A track keeps its colour on the map, in both charts and in the list. From the sixth
  track on, the colours repeat with a dashed line. With only one track, there are no checkboxes.
- **Slider and play:** the slider sets one time, or one distance, from the start, the same for
  every ticked track. A track that is already over stays at its last point and says
  "finished". Next to each name you see that track's speed and height at that moment.
  You can also drag along a chart or tap the map to jump.
- **Time or distance:** the switch at the top changes the charts' horizontal axis.
- **Speed filter:** set a minimum and maximum speed. Parts of a route outside that range turn
  grey on the map and in both charts. Each track shows how far and how long it was inside the
  range, for example "12.4 km, 38 min in range". Recording gaps don't count. Reset brings back
  the full range.
- On a phone, the track list and filter sit in a section you can fold away.

## Preview on your computer
    python build.py
    python -m http.server -d site
Then open http://localhost:8000. Opening the file directly may leave the map background blank.

## Publish
1. Push this folder to a GitHub repo with a `main` branch.
2. In the repo, set Settings > Pages > Source to "GitHub Actions".
3. Run the workflow from the Actions tab, or push again.

## Options for build.py
- `python build.py a.gpx b.csv` uses these files, in this order, instead of everything in `data/`
- `--title "Sunday rides"` sets the page title
- `--smooth 20` sets the speed averaging window in seconds
- `--trim 300` cuts 300 m from both ends of every track
- `--max-points 4000` keeps at most this many points per track, so the page stays fast

To use an option on the published page, add it to the `python build.py` line in
`.github/workflows/deploy.yml`.

**Privacy:** `--trim` only changes the page. In a public repo, the original files in `data/`
still show where you started.

## Tests
    python -m unittest
