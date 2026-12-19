#!/usr/bin/env python3
"""Turn GPS tracks (GPX, CSV or u-blox UBX) into one interactive page: site/index.html.

  python build.py                       uses every .ubx log in data/
  python build.py a.gpx b.ubx           uses these files, in this order (GPX and CSV only this way)
  python build.py --trim 300            cuts 300 m off both ends of each track

If presets.json exists ({"preset1": "<a link copied from the page, or just its #... part>"}),
each name also gets a short address, site/preset1/, that opens the page with those settings.

Each file is one trip. CSV needs columns for latitude, longitude, time and height.
A .ubx file is a u-blox receiver log: its NAV-PVT messages are used at the full recorded rate,
with the receiver's own speed and accuracy values.
Needs Python 3.11+ and no extra packages.
"""
import argparse, csv, itertools, json, math, re, struct, sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
PRESETS = HERE / "presets.json"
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


# u-blox UBX-NAV-PVT: class 0x01, id 0x07, a 92-byte payload on u-blox 8 / M8 and later.
# Little-endian fields from offset 0 to 79: iTOW, year, month, day, hour, min, sec, valid, tAcc,
# nano, fixType, flags, flags2, numSV, lon, lat, height, hMSL, hAcc, vAcc, velN, velE, velD,
# gSpeed, headMot, sAcc, headAcc, pDOP, flags3.
NAV_PVT = struct.Struct("<IHBBBBBBIiBBBBiiiiIIiiiiiIIHH")
NAV_PVT_HEAD = b"\xb5\x62\x01\x07"           # sync characters, class, id
NAV_PVT_LEN = 92
# The receiver's own values for each point, in this order. The page gets them as columns.
UBX_FIELDS = ("carr", "hAcc", "vAcc", "sAcc", "corrAge", "pDOP", "course", "courseAcc")


def ubx_checksum(body):
    """8-bit Fletcher checksum over class, id, length and payload, as 2 bytes."""
    return bytes((sum(body) & 0xFF, sum(itertools.accumulate(body)) & 0xFF))


def nav_pvt_messages(data):
    """(payload length, payload) of every NAV-PVT message whose checksum is right. Anything else
    in the file is skipped: other UBX messages, NMEA text, broken bytes, a cut-off last message.
    After a bad checksum the search goes on from the next byte, not from the end of the frame."""
    i = data.find(NAV_PVT_HEAD)
    while i >= 0:
        n = int.from_bytes(data[i + 4:i + 6], "little")
        body, check = data[i + 2:i + 6 + n], data[i + 6 + n:i + 8 + n]
        if len(check) == 2 and ubx_checksum(body) == check:
            yield n, body[4:]
            i = data.find(NAV_PVT_HEAD, i + 8 + n)
        else:
            i = data.find(NAV_PVT_HEAD, i + 1)


def read_ubx(path):
    """u-blox log -> segments of points (lat, lon, time, height, km/h, receiver values).

    Every NAV-PVT epoch with a 3D fix and a valid date and time is kept, at the recorded rate.
    The speed is the receiver's 3D speed from velN, velE and velD. A time gap starts a new
    segment, as a new <trkseg> does in GPX."""
    found = short = 0
    points = []
    for n, payload in nav_pvt_messages(Path(path).read_bytes()):
        if n < NAV_PVT_LEN:
            short += 1
            continue
        found += 1
        (_, year, month, day, hour, minute, sec, valid, _, nano, fix, flags, _, _, lon, lat, _, hmsl,
         hacc, vacc, vn, ve, vd, _, head, sacc, head_acc, pdop, flags3) = NAV_PVT.unpack_from(payload)
        # 3D fix (or 3D + dead reckoning), gnssFixOK, date and time valid, position not flagged invalid
        if fix not in (3, 4) or not flags & 1 or valid & 3 != 3 or flags3 & 1:
            continue
        try:   # sec is 60 during a leap second; nano can be negative
            t = datetime(year, month, day, hour, minute, min(sec, 59), tzinfo=timezone.utc).timestamp()
        except ValueError:
            continue
        t += sec - min(sec, 59) + nano / 1e9
        receiver = ((flags >> 6) & 3,                 # carrSoln: 0 no RTK, 1 float, 2 fixed
                    round(hacc / 1000, 3),            # m
                    round(vacc / 1000, 3),            # m
                    round(sacc * 0.0036, 3),          # mm/s -> km/h, like the speed
                    (flags3 >> 1) & 15,               # lastCorrectionAge code, as recorded
                    round(pdop / 100, 2),
                    round(head / 1e5 % 360, 2),       # course (headMot), degrees
                    round(head_acc / 1e5, 2))         # degrees
        points.append((lat / 1e7, lon / 1e7, t, hmsl / 1000,
                       math.sqrt(vn * vn + ve * ve + vd * vd) * 0.0036, receiver))
    if not points:
        if found:
            raise TrackError(f"none of its {found} NAV-PVT messages has a 3D fix with a valid "
                             "date and time")
        if short:
            raise TrackError(f"its NAV-PVT messages are shorter than {NAV_PVT_LEN} bytes: only "
                             "u-blox 8 / M8 and later receivers are supported")
        raise TrackError("no UBX NAV-PVT messages found. The receiver must log NAV-PVT (class 0x01, "
                         "id 0x07)")
    points.sort(key=lambda p: p[2])
    # A gap: more than 1 s without a point, or 2.5 recording intervals if that is longer (slow rates)
    steps = sorted(b[2] - a[2] for a, b in zip(points, points[1:]) if b[2] > a[2])
    gap = max(1.0, 2.5 * steps[len(steps) // 2]) if steps else 1.0
    segments = [[points[0]]]
    for a, b in zip(points, points[1:]):
        if b[2] - a[2] > gap + 1e-6:
            segments.append([])
        segments[-1].append(b)
    return segments


READERS = {".gpx": read_gpx, ".csv": read_csv, ".ubx": read_ubx}
SUFFIXES = tuple(READERS)


def metres(a, b):
    """Great-circle distance between two points."""
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2)
    return 12742000 * math.asin(math.sqrt(min(1, h)))


def analyse(segments, window, trim):
    """Rows of [lat, lon, seconds, metres, km/h, height, segment number], and the clock time of
    the first row (Unix seconds, UTC): the seconds in the rows count from there.

    Points from a receiver log (UBX) bring their own speed, which is kept as it is, and their
    receiver values, which become an 8th item of the row. Their rows keep finer rounding:
    positions to 1e-7 degrees (about 1 cm), time to the millisecond."""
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
            if len(p) > 4:                           # measured by the receiver: no smoothing
                rows.append([p[0], p[1], p[2], along[i], p[4], p[3], n, p[5]])
                continue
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
    deg, sec, dist_m, height_m = (7, 3, 2, 3) if len(rows[0]) > 7 else (6, 1, 1, 1)   # decimals
    return [[round(r[0], deg), round(r[1], deg), round(r[2] - t0, sec), round(r[3] - d0, dist_m),
             round(r[4], 2), None if r[5] is None else round(r[5], height_m), *r[6:]] for r in rows], round(t0, 3)


def thin(rows, max_points):
    """Keep at most about max_points rows, always including the last one."""
    step = max(1, math.ceil(len(rows) / max(2, max_points)))
    return rows[::step] + ([rows[-1]] if (len(rows) - 1) % step else [])


def load_track(path, smooth, trim, max_points):
    """One file -> {"name": ..., "start": ..., "points": [...]}. Raises TrackError naming the file.

    "start" is the clock time of the first point, in Unix seconds (UTC); the timeline at the top
    of the page lines the tracks up by it. A receiver log (UBX) keeps every point and adds
    "ubx": {field: [one value per point]}."""
    read = READERS.get(path.suffix.lower(), read_csv)
    try:
        rows, start = analyse(read(path), smooth, trim)
    except (OSError, ValueError, TypeError, KeyError, struct.error, csv.Error, ET.ParseError,
            TrackError) as e:
        raise TrackError(f"Could not read {path.name}: {e}") from e
    if len(rows[0]) == 7:
        return {"name": path.stem, "start": start, "points": thin(rows, max_points)}
    return {"name": path.stem, "start": start, "points": [r[:7] for r in rows],
            "ubx": {k: [r[7][j] for r in rows] for j, k in enumerate(UBX_FIELDS)}}


def find_tracks(paths):
    """The files given, or else the .ubx logs in data/, sorted by filename, and how many GPX and
    CSV files data/ has. For now those are only used when named on the command line."""
    if paths:
        return list(paths), 0
    folder = DATA
    found = ([p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUFFIXES]
             if folder.is_dir() else [])
    files = sorted((p for p in found if p.suffix.lower() == ".ubx"), key=lambda p: p.name)
    other = len(found) - len(files)
    if not files:
        raise TrackError(f"No .ubx files found in {folder}. " + (
            f"Its {other} GPX/CSV file{'s' * (other != 1)} are only used when named on the command line."
            if other else "Put your receiver logs there or name track files on the command line."))
    return files, other


def page_json(tracks):
    """JSON that is safe inside a <script> block: no '<' can end it early."""
    return json.dumps(tracks, separators=(",", ":")).replace("<", "\\u003c")


def render(template, title, tracks):
    """Fill __TITLE__ and __DATA__ in one pass, so neither can inject the other."""
    esc = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    data = page_json(tracks)
    return re.sub("__TITLE__|__DATA__", lambda m: esc if m[0] == "__TITLE__" else data, template)


def read_presets(path):
    """presets.json: {name: link}. Returns [(name, "#...")]; only the link's #... part is kept."""
    if not path.exists():
        return []
    try:
        presets = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise TrackError(f"Could not read {path.name}: {e}") from None
    if not isinstance(presets, dict):
        raise TrackError(f"{path.name} must be an object: {{\"preset1\": \"#spot=...\"}}")
    out = []
    for name, link in presets.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise TrackError(f"{path.name}: preset name {name!r} may use only letters, digits, - and _")
        if not isinstance(link, str) or "#" not in link:
            raise TrackError(f"{path.name}: preset {name!r} needs a link with a #... part")
        out.append((name, "#" + link.split("#", 1)[1]))
    return out


def preset_page(hash_):
    """A tiny page in site/<name>/ that opens ../ with the preset's settings."""
    target = "../" + hash_
    href = target.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
    js = json.dumps(target).replace("<", "\\u003c")
    return ('<!DOCTYPE html>\n<meta charset="utf-8">\n<title>GPS tracks</title>\n'
            f'<script>location.replace({js})</script>\n<a href="{href}">Open the tracks</a>\n')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tracks", nargs="*", type=Path, help="track files (default: the .ubx logs in data/)")
    ap.add_argument("--title", default="GPS tracks")
    ap.add_argument("--trim", type=float, default=0, help="metres to cut from each end of each track")
    ap.add_argument("--smooth", type=float, default=20,
                    help="speed window in seconds (GPX and CSV; UBX has the receiver's own speed)")
    ap.add_argument("--max-points", type=int, default=4000,
                    help="most points kept per GPX or CSV track (UBX keeps every point)")
    ap.add_argument("--out", type=Path, default=HERE / "site" / "index.html", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    try:
        files, other = find_tracks(args.tracks)
        tracks = [load_track(p, args.smooth, args.trim, args.max_points) for p in files]
        presets = read_presets(PRESETS)
    except TrackError as e:
        sys.exit(str(e))

    html = render((HERE / "template.html").read_text(encoding="utf-8"), args.title, tracks)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"{args.out}: {len(tracks)} track{'s' * (len(tracks) != 1)}")
    for name, hash_ in presets:
        page = args.out.parent / name / "index.html"
        page.parent.mkdir(exist_ok=True)
        page.write_text(preset_page(hash_), encoding="utf-8")
        print(f"  preset {name}/ -> {hash_}")
    for t in tracks:
        p = t["points"][-1]
        print(f"  {t['name']}: {len(t['points'])} points, {p[3] / 1000:.1f} km, {p[2] / 60:.0f} min")
    if other:
        print(f"Left out {other} GPX/CSV file{'s' * (other != 1)} in {DATA}: "
              "name them on the command line to use them.")


if __name__ == "__main__":
    main()
