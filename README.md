# GPS track viewer

A map with linked speed and height charts for one or more tracks. Moving the slider moves
every track's point on the map and in both charts.

## Use your own tracks
Put your `.ubx` receiver logs in `data/`. Each file is one trip, and its name (without the
extension) is the track's name on the page. Tracks are listed in filename order.
For now `python build.py` reads only the `.ubx` logs in `data/` and says how many GPX and CSV
files it left out. GPX and CSV tracks still work when you name them, and the kinds can be
mixed: `python build.py ride.gpx log.ubx`.
A CSV needs columns for latitude, longitude, time and height. Commas, semicolons and decimal
commas all work, and the height may be missing. A `.ubx` file is a u-blox receiver log: see
[u-blox receiver logs](#u-blox-receiver-logs-ubx) below.

## What the page does
- **Tracks:** each track has a checkbox with its colour and name. All of them are ticked at the
  start. A track keeps its colour on the map, in the charts and in the list. From the ninth
  track on, the colours repeat with a dashed line. With only one track, there are no checkboxes.
  Under each name: how far and how long the track recorded, for example "12.4 km, 38 min";
  recording gaps don't count. To leave a whole file out of the page, untick its box on the
  [timeline](#timeline).
- **Slider and play:** in Time mode the slider sets one moment on the clock, the same for every
  ticked track, so riders recorded together move together, as they rode. In Distance mode it sets
  one distance from each track's start. A track that hasn't started yet waits at its first point
  and says "not yet"; one that is already over stays at its last point and says "finished".
  Next to each name you see that track's speed and height at that moment.
  You can also drag along a chart or tap the map to jump.
- **Buttons beside the slider:** ■ stops and goes back to the start (in Spot mode, to the spot).
  |◀ and ▶| move one epoch back or forward: to the previous or next recorded point of the first
  ticked track (in Spot mode, the first ticked pass). Under the slider, Time mode shows the clock
  time to a tenth of a second (13:48:39.5) and the date; distances show centimetres. So every
  step is visible.
- **Time or distance:** the switch at the top changes the charts' horizontal axis. The Time axis
  is the clock, as on the [timeline](#timeline): it runs from the first ticked track's start to
  the last one's end, more than a minute with no recording is cut out (a dashed line marks the
  cut), and its labels are clock times with the date where a new day begins. Time recorded only
  by a file left out on the timeline is cut out too.
- **Layout:** the [timeline](#timeline) runs across the top. Under it come the tick boxes for
  the [receiver data](#u-blox-receiver-logs-ubx) charts (when a UBX log is shown), the
  Time / Distance / Spot switch, the [Hints](#hints) box and the [EN | FI](#language) switch.
  The page shows no title; it stays only in the browser tab.
  Where there's no room for the boxes beside the switch (under 600 px), they go on a line of
  their own under it. On a wide screen (1000 px or more), the charts fill
  the left half. The right half has the map, three quarters of its width, with the spot and
  RTK controls beside it, and under them the track list (the pass list in Spot mode). The map's
  row is as tall as the controls need, at least half the height; the list takes the rest and
  scrolls on its own if it doesn't fit. That half stays on screen while you scroll the charts.
  A narrower screen, like a phone, shows one column: the map, the charts, the track list, then
  the spot and RTK controls. The speed and height charts are twice as tall as the receiver
  charts. Each chart's title has its unit.

## Hints
Rest the mouse on a control and, after half a second, a small box under it says what the
control is, what it does and how to use it. Every control has one: the Time / Distance / Spot
switch, the receiver data tick boxes, the file boxes on the timeline, the spot buttons and
fields, the RTK buttons, each row of the track and pass lists and its *reference* button, the
play buttons, the slider, the map's zoom buttons and the language switch. The map itself and the
charts have none, so nothing covers them.

- A hint fits the moment: the slider's hint says what it measures in the mode you are in, and
  a button that is greyed out says what it needs first, such as "Set a spot first".
- Move straight on to the next control and its hint opens at once. A click, a key, scrolling
  or moving away closes it; a control you just clicked shows no hint until the mouse leaves it.
- Tab to a control with the keyboard and its hint opens too.
- Untick **Hints** at the top right and they stop. The browser remembers this for your next
  visit to the page.
- Some hover text isn't help, so it shows even with Hints off: a track's or pass's full name in
  the list, how many passes go the other way on *Flip direction*, and the timeline's names and
  clock times.
- Phones have no mouse to rest on a control, so they show no hints and no Hints box.

## Language
**EN | FI** at the top right switches the page between English and Finnish: the buttons and
fields, the lists and readouts, the chart titles and axes, the messages and the hints. Finnish
writes decimals with a comma and dates as day and month (12,4 km on 15.12.); English with a
point and a short month (12.4 km on 15 Dec).

- On the first visit the page follows the browser: Finnish if the browser's language is
  Finnish, English otherwise. Once you choose, the browser remembers your choice.
- Switching changes only the words. The mode, the spot, the ticks and the slider's place stay
  as they were.
- Passes are named in the page's language: "ride · pass 3" or "ride · ohitus 3".
- The receiver's own names stay in English in both languages: the Receiver data (UBX) tick
  boxes and their charts' titles (RTK solution, Horizontal accuracy, pDOP, Course arrow on the
  map and the rest), and the RTK solutions float and fixed (in Finnish the RTK buttons read
  Kaikki, Float + fixed and Vain fixed). The hints of those tick boxes are in Finnish, and so is
  the key under the correction-age chart.
- These never change: file names, the browser tab's title (`--title`) and the map's
  © OpenStreetMap credit.

## Timeline
A thin band at the top of the page shows every recording's height against the clock. It stays
on screen while you scroll, and works as a map of when things were recorded rather than a
detailed chart.

- **Rows:** recordings made at the same time get rows of their own; ones that don't overlap
  share a row. Each line has its recording's name above its start; hover the line for the full
  name and its clock times.
- **Leave a file out:** each file has a small tick box at the start of its line, in its colour.
  Untick it and the rest of the page ignores that file: it leaves the track list, the map and
  the charts, and nothing is worked out from it any more: not the charts' axes, the Time axis
  (time that only this file recorded is cut out) or Spot mode's passes. Its line and name stay
  on the timeline, grey and faint, so you can tick it back. It
  comes back as it was: ticked or unticked in the track list and, at the same spot, with its
  passes' ticks and the reference. Leaving a file out never changes the other tracks' or
  passes' colours. In Time mode the slider keeps its clock time; if only the file left out
  recorded at that time, the slider moves to the cut that replaces it. With only one file,
  there are no boxes.
- **Gaps cut out:** more than a minute with no recording is left out and marked by a dashed
  line, so nothing is spent on empty time. The axis shows clock times in your time zone, with
  the date where a new day begins.
- **Scale:** each line fills its row from its own lowest to its highest point, so the shape of
  the ride shows. Read heights from the Height chart.
- **Colours:** each line has its track's colour, the same as in the list, the charts and on the
  map; an unticked track's line is faded, and a file left out is grey. In Spot mode the lines
  turn grey, so the only colours are the pass windows.
- **Cursor:** a short mark in each shown track's colour (each pass's in Spot mode) shows where
  the slider is. In Time mode every track is at the same moment, so the marks of recordings
  made together stand one above the other.
- **Click or drag** on a row (Time and Distance mode) to move the slider to that moment of the
  recording on that row. A track that wasn't ticked gets ticked. Files left out don't count:
  the click goes to the nearest file in use on that row, or does nothing if there is none.
- **Spot mode:** each pass's window is a box in its colour on its recording's row, with the
  pass number ("pass 2" is 2) above it, or low inside it when the place above is taken. A filled
  box is a ticked pass. Click a box to tick or untick its pass; double-click it to tick only
  that pass and untick all the others; hover it to see the pass's name
  and when it went through the spot, and to highlight it in the pass list. Clicking outside the
  boxes does nothing in Spot mode.

## u-blox receiver logs (UBX)
A `.ubx` file is read from its UBX-NAV-PVT messages (u-blox 8 / M8 and later). Other UBX
messages, NMEA lines and damaged bytes in the file are skipped. Every message with a 3D fix
and a valid date and time becomes a point: nothing is thinned, so a 10 Hz log keeps all 10
points a second. More than 1 s without a point is a recording gap (with slow logging,
2.5 recording intervals). The receiver's height above mean sea level (hMSL) is the height.

- **Speed** is the receiver's own 3D speed, from its north, east and down velocity. It is shown
  as measured, without smoothing, in every mode. The receiver logs velocities and the speed
  accuracy in mm/s; the page shows both in km/h (mm/s × 0.0036). Distance is measured along the map, so on a
  steep slope the speed is a little higher than distance divided by time.
- **Receiver data:** below the speed and height charts, one chart for each of the receiver's
  values. Untick a value under "Receiver data (UBX)", at the top beside the Time / Distance /
  Spot switch, to hide its chart.

  | Chart | From NAV-PVT | Unit |
  |---|---|---|
  | RTK solution | flags carrSoln | code: 0 none, 1 float, 2 fixed |
  | Horizontal accuracy | hAcc | m |
  | Vertical accuracy | vAcc | m |
  | Speed accuracy | sAcc | km/h, like the speed |
  | Last correction age | flags3 lastCorrectionAge | code, as recorded |
  | pDOP | pDOP | |
  | Course | headMot (heading of motion) | degrees, 0 = north |
  | Course accuracy | headAcc | degrees |

  Last correction age is the receiver's code, not seconds: 0 none, 1 under 1 s, 2 1–2 s,
  3 2–5 s, 4 5–10 s, 5 10–15 s, 6 15–20 s, 7 20–30 s, 8 30–45 s, 9 45–60 s, 10 60–90 s,
  11 90–120 s, 12 and above 120 s or more. The chart repeats this key.
- **RTK solution:** its chart is titled with the codes, "0 - None, 1 - Float, 2 - Fixed". The
  track list says "RTK fixed", "RTK float" or "no RTK" at the slider's moment. The buttons
  *All*, *Float + fixed* and *Fixed only*, beside the map under the spot controls, choose which
  points are in colour: with *Fixed only* or *Float + fixed*, the rest of the line turns grey on
  the map and in the charts. *All* colours every point.
  With *Fixed only* or *Float + fixed*, the line under a UBX track's name
  says how far and how long it had that solution, for example "3.1 km, 9 min with RTK fixed".
- **Course arrow:** the track's dot on the map becomes an arrow pointing along the course.
  Untick "Course arrow on the map" to get the dot back.
- No point of a UBX log is skipped as a GPS jump: "Ignore jumps over" applies only to GPX and
  CSV tracks, and is hidden while none is in use. The RTK solution buttons likewise show only
  while a UBX log is in use.
- Charts draw at most a few points per pixel column, and the map leaves out points within 5 cm
  of its line. Both look the same as drawing every point; the data itself keeps every point.
  An hour at 10 Hz adds about 3.3 MB to the page.

## Compare passes at one spot
Pick a spot to see how every ride went through it, lined up metre by metre.

1. Click **Set spot on map**, then click the map. Or move the slider and click **Spot here**,
   which uses the first ticked ride's current position.
2. The arrow shows the direction being compared, taken from the first ride through the spot.
   It is half see-through, so the lines under it stay visible. **Flip direction** compares the
   rides going the other way instead; hover it to see how many passes go that way. When no
   ride passes in the arrow's direction, the message under the map says so, with that count.
3. The page switches to **Spot**: the horizontal axis now runs from 10 m before the spot to
   70 m after it. Each time a ride goes through the spot counts as one pass, for example
   "track2 · pass 3".

What you see:
- **Speed:** a UBX track shows the receiver's own speed, as in the other modes. GPX and CSV
  speeds are raw here (the title says "Speed, raw"): from one point to the next, without
  smoothing, so short braking and accelerating stay visible. They are also noisier.
- **Time lost to reference:** how far each pass falls behind (above 0) or gains (below 0)
  against the reference pass, counted from the spot. After the spot it is the time lost since
  the spot; before the spot, the time lost between that point and the spot. Every line goes
  through 0 at the spot, so waiting at a start before the spot doesn't count after it. Choose the reference with the "reference" button in the pass list.
  With UBX tracks the chart sits right under the RTK solution chart. Untick "Time lost to
  reference" in the chart ticks at the top (shown in Spot mode) to hide it.
- Every pass that moves through the spot (5 km/h or more) is ticked at the start; slower ones
  can be ticked too. "Partial" means the ride started or ended inside the window.
- Each pass has its own colour, the same on the map, in the charts and in the list. From the
  ninth pass on, the colours repeat with a dashed line.
- A file left out on the [timeline](#timeline) has no passes and doesn't count for the arrow's
  direction or the count of passes going the other way. The other passes keep their ticks and colours. If
  the reference was one of its passes, another pass stands in until the file is back, unless
  you choose a new reference meanwhile.
- **Moving the spot along the reference:** in Spot mode, **Spot here** puts the new spot where
  the reference pass is at the slider's moment, even when that pass isn't ticked. The arrow
  follows the reference's direction of travel there, and that ride's pass through the new spot
  stays the reference. So you can walk the spot along your chosen rider's line: move the
  slider, then click Spot here.

Settings: **Before** and **After** set the window (10 m and 70 m at first; the arrows step 5 m),
and **Radius** is how close a ride must come to the spot to count (0.5 m at first; the arrows
step 0.05 m). All three go down to 0.01 m; a small window shows its distances with more decimals. **Ignore jumps over** skips GPS points that would mean an impossible
speed, such as 30 m in one second (GPX and CSV tracks only).

The page address remembers the spot, which files are ticked on the timeline and which passes
are ticked (`…#spot=…&use=…&pass=…`), so you can send a link that opens just like that.

### Presets
To give a setup a short address such as `…/preset1`, set it up on the page, copy the address,
and add it to `presets.json` next to `build.py`:

    {
      "preset1": "http://localhost:8000/#spot=…&use=…&pass=…",
      "rider-a-only": "#use=ride1"
    }

Each build then also writes `site/preset1/`, which opens the page with those settings. Names may
use letters, digits, `-` and `_`. A preset names files and passes by filename and pass number, so
it fits only a build with the same files.

Good to know: distances come from GPS, and every rider's measured distance differs slightly.
Close to the spot the passes line up well; far from it they can drift by a few metres. At low
speed, GPS jitter makes measured distances longer than the real ones.

## Preview on your computer
    python build.py
    python -m http.server -d site
Then open http://localhost:8000. Opening the file directly may leave the map background blank.

## Publish
The published page is built from the `.ubx` logs in `data/` (see the `python build.py` line in
`.github/workflows/deploy.yml`), with a page for each preset in `presets.json`. The logs are in
the repo, so anyone can download them: keep names and other personal details out of filenames.

1. Push this folder to a GitHub repo with a `main` branch.
2. In the repo, set Settings > Pages > Source to "GitHub Actions".
3. Run the workflow from the Actions tab, or push again.

## Options for build.py
- `python build.py a.gpx b.ubx` uses these files, in this order, instead of the `.ubx` logs in
  `data/`. For now this is how GPX and CSV tracks get on the page.
- `--title "Sunday rides"` sets the title in the browser tab (the page itself shows none)
- `--smooth 20` sets the speed averaging window in seconds (GPX and CSV; UBX has measured speed)
- `--trim 300` cuts 300 m from both ends of every track
- `--max-points 4000` keeps at most this many points per GPX or CSV track, so the page stays
  fast. UBX logs always keep every point.

To use an option on the published page, add it to the `python build.py` line in
`.github/workflows/deploy.yml`.

**Privacy:** `--trim` only changes the page. In a public repo, the original files in `data/`
still show where you started.

## Tests
    python -m unittest
