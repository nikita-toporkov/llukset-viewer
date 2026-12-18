#!/usr/bin/env python3
"""Turn GPS tracks (GPX or CSV) into one interactive page: site/index.html.

  python build.py                       uses every .gpx and .csv in data/
  python build.py a.gpx b.csv           uses these files, in this order
  python build.py --trim 300            cuts 300 m off both ends of each track

Each file is one trip. CSV needs columns for latitude, longitude, time and height.
Needs Python 3.11+ and no extra packages.
"""
import argparse, csv, json, math, re, sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SUFFIXES = (".gpx", ".csv")
COLUMNS = {
    "lat": ("lat", "latitude"),
    "lon": ("lon", "lng", "long", "longitude"),
    "time": ("time", "timestamp", "datetime", "date_time", "utc"),
    "ele": ("ele", "elevation", "height", "altitude", "alt"),
}


class TrackError(Exception):
    """A track file that can't be used. The message says why."""


def parse_time(text):
    text = text.strip()
    try:
        value = float(text)                      # Unix seconds or milliseconds
        return value / 1000 if value > 1e11 else value
    except ValueError:
        t = datetime.fromisoformat(text)
        return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


def read_gpx(path):
    """One list of points per track segment. A new segment means a recording gap."""
    segments = []
    for seg in ET.parse(path).getroot().iterfind(".//{*}trkseg"):
        points = []
        for p in seg.iterfind("{*}trkpt"):
            time, ele = p.findtext("{*}time"), p.findtext("{*}ele")
            if time:
                points.append((float(p.get("lat")), float(p.get("lon")),
                               parse_time(time), float(ele) if ele and ele.strip() else None))
        segments.append(points)
    return segments


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        header = f.readline()
        f.seek(0)
        # Decide from the header line, which holds no numbers: with decimal commas
        # the data rows contain more commas than semicolons.
        delimiter = next((d for d in ";\t" if d in header), ",")
        rows = csv.DictReader(f, delimiter=delimiter)
        found = {}
        for key, names in COLUMNS.items():
            found[key] = next((c for c in rows.fieldnames or [] if c.strip().lower() in names), None)
        missing = [k for k in ("lat", "lon", "time") if not found[k]]
        if missing:
            raise TrackError(f"no column found for {missing}. Columns are {rows.fieldnames}; "
                             "add your names to COLUMNS in build.py")
        num = lambda s: float(s.strip().replace(",", "."))
        points = []
        for r in rows:
            if r[found["lat"]] and r[found["lon"]] and r[found["time"]]:
                ele = (r[found["ele"]] or "").strip() if found["ele"] else ""
                points.append((num(r[found["lat"]]), num(r[found["lon"]]),
                               parse_time(r[found["time"]]), num(ele) if ele else None))
        return [points]


def metres(a, b):
    """Great-circle distance between two points."""
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2)
    return 12742000 * math.asin(math.sqrt(min(1, h)))


def analyse(segments, window, trim):
    """Rows of [lat, lon, seconds, metres, km/h, height, segment number]."""
    rows, dist = [], 0.0
    for n, seg in enumerate(segments):
        clean = []
        for p in sorted(seg, key=lambda p: p[2]):
            if not clean or p[2] > clean[-1][2]:     # drop repeated timestamps
                clean.append(p)
        if len(clean) < 2:
            continue
        along = [dist]
        for a, b in zip(clean, clean[1:]):
            along.append(along[-1] + metres(a, b))
        dist = along[-1]
        lo = hi = 0
        for i, p in enumerate(clean):
            # Speed = distance / time over a window, because raw GPS jitters.
            while clean[lo][2] < p[2] - window / 2:
                lo += 1
            while hi < len(clean) - 1 and clean[hi][2] < p[2] + window / 2:
                hi += 1
            a, b = (lo, hi) if hi > lo else (max(0, i - 1), min(len(clean) - 1, i + 1))
            speed = (along[b] - along[a]) / (clean[b][2] - clean[a][2]) * 3.6
            rows.append([p[0], p[1], p[2], along[i], speed, p[3], n])
    if trim and rows:
        rows = [r for r in rows if trim <= r[3] <= dist - trim]
    if len(rows) < 2:
        raise TrackError("fewer than 2 usable points. Each point needs a position and a time"
                         + (", and --trim may have cut away the whole track" if trim else ""))
    t0, d0 = rows[0][2], rows[0][3]
    return [[round(r[0], 6), round(r[1], 6), round(r[2] - t0, 1), round(r[3] - d0, 1),
             round(r[4], 2), None if r[5] is None else round(r[5], 1), r[6]] for r in rows]


def thin(rows, max_points):
    """Keep at most about max_points rows, always including the last one."""
    step = max(1, math.ceil(len(rows) / max(2, max_points)))
    return rows[::step] + ([rows[-1]] if (len(rows) - 1) % step else [])


def load_track(path, smooth, trim, max_points):
    """One file -> {"name": ..., "points": [...]}. Raises TrackError naming the file."""
    read = read_gpx if path.suffix.lower() == ".gpx" else read_csv
    try:
        rows = analyse(read(path), smooth, trim)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, ET.ParseError, TrackError) as e:
        raise TrackError(f"Could not read {path.name}: {e}") from e
    return {"name": path.stem, "points": thin(rows, max_points)}


def find_tracks(paths):
    """The files given, or else every .gpx and .csv in data/, sorted by filename."""
    if paths:
        return list(paths)
    folder = DATA
    files = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUFFIXES),
                   key=lambda p: p.name) if folder.is_dir() else []
    if not files:
        raise TrackError(f"No .gpx or .csv files found in {folder}. "
                         "Put your tracks there or name them on the command line.")
    return files


def page_json(tracks):
    """JSON that is safe inside a <script> block: no '<' can end it early."""
    return json.dumps(tracks, separators=(",", ":")).replace("<", "\\u003c")


def render(template, title, tracks):
    """Fill __TITLE__ and __DATA__ in one pass, so neither can inject the other."""
    esc = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    data = page_json(tracks)
    return re.sub("__TITLE__|__DATA__", lambda m: esc if m[0] == "__TITLE__" else data, template)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tracks", nargs="*", type=Path, help="track files (default: all in data/)")
    ap.add_argument("--title", default="GPS tracks")
    ap.add_argument("--trim", type=float, default=0, help="metres to cut from each end of each track")
    ap.add_argument("--smooth", type=float, default=20, help="speed window in seconds")
    ap.add_argument("--max-points", type=int, default=4000, help="most points kept per track")
    ap.add_argument("--out", type=Path, default=HERE / "site" / "index.html", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    try:
        tracks = [load_track(p, args.smooth, args.trim, args.max_points)
                  for p in find_tracks(args.tracks)]
    except TrackError as e:
        sys.exit(str(e))

    html = render((HERE / "template.html").read_text(encoding="utf-8"), args.title, tracks)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"{args.out}: {len(tracks)} track{'s' * (len(tracks) != 1)}")
    for t in tracks:
        p = t["points"][-1]
        print(f"  {t['name']}: {len(t['points'])} points, {p[3] / 1000:.1f} km, {p[2] / 60:.0f} min")


if __name__ == "__main__":
    main()
