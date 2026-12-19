"""Tests for build.py. Run from the project folder:  python -m unittest

Every track here is simulated and written to a temporary folder; nothing goes into data/.
"""
import io, json, math, random, re, struct, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build  # noqa: E402

START = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)
UBX_START = datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)
M_PER_DEG = 111195.0


def simulate(n, lat=60.3, lon=24.6, step_m=5.0, dt=2.0, start=START, heights=True):
    """A straight ride north: n points, step_m metres apart, dt seconds apart."""
    return [(lat + i * step_m / 111195, lon, start + timedelta(seconds=i * dt),
             (50 + i * .1) if heights else None) for i in range(n)]


def gpx(path, *segments):
    segs = "".join(
        "<trkseg>" + "".join(
            f'<trkpt lat="{a:.7f}" lon="{b:.7f}">' + (f"<ele>{e:.1f}</ele>" if e is not None else "")
            + f"<time>{t:%Y-%m-%dT%H:%M:%SZ}</time></trkpt>" for a, b, t, e in seg) + "</trkseg>"
        for seg in segments)
    path.write_text('<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1">'
                    f"<trk>{segs}</trk></gpx>", encoding="utf-8")
    return path


def csv_semicolons(path, points):
    comma = lambda x: str(x).replace(".", ",")
    lines = ["Latitude;Longitude;Time;Altitude"] + [
        f"{comma(round(a, 7))};{comma(round(b, 7))};{t:%Y-%m-%d %H:%M:%S};{'' if e is None else comma(round(e, 1))}"
        for a, b, t, e in points]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def fletcher(body):
    """The UBX checksum, written out byte by byte as in the u-blox interface description."""
    a = b = 0
    for x in body:
        a = (a + x) & 0xFF
        b = (b + a) & 0xFF
    return bytes((a, b))


def ubx_frame(cls, msg_id, payload):
    body = bytes((cls, msg_id)) + len(payload).to_bytes(2, "little") + payload
    return b"\xb5\x62" + body + fletcher(body)


def nav_pvt(t, lat, lon, height=100.0, vel=(0.0, 0.0, 0.0), fix=3, fix_ok=True, valid=0b0111,
            carr=2, corr=1, hacc=0.014, vacc=0.02, sacc=0.06, pdop=1.2, course=0.0, course_acc=5.0,
            invalid_llh=False, nano=None, sec=None, length=92):
    """One UBX-NAV-PVT message at time t, packed field by field at the offsets of the u-blox
    interface description. vel is (north, east, down) in m/s; accuracies are in m and m/s."""
    p = bytearray(length)
    nano = t.microsecond * 1000 if nano is None else nano
    struct.pack_into("<IHBBBBBB", p, 0, 0, t.year, t.month, t.day, t.hour, t.minute,
                     t.second if sec is None else sec, valid)
    struct.pack_into("<Ii", p, 12, 30, nano)                                  # tAcc, nano
    struct.pack_into("<BBBB", p, 20, fix, int(fix_ok) | carr << 6, 0, 24)     # fixType, flags, flags2, numSV
    struct.pack_into("<iiii", p, 24, round(lon * 1e7), round(lat * 1e7),
                     round(height * 1000) + 18000, round(height * 1000))      # lon, lat, height, hMSL
    struct.pack_into("<II", p, 40, round(hacc * 1000), round(vacc * 1000))
    struct.pack_into("<iiiii", p, 48, *(round(v * 1000) for v in vel),
                     round(math.hypot(vel[0], vel[1]) * 1000), round(course * 1e5))   # vel NED, gSpeed, headMot
    struct.pack_into("<II", p, 68, round(sacc * 1000), round(course_acc * 1e5))
    struct.pack_into("<HH", p, 76, round(pdop * 100), int(invalid_llh) | corr << 1)  # pDOP, flags3
    return ubx_frame(0x01, 0x07, bytes(p))


def ubx_ride(n, hz=10, speed=5.0, climb=0.0, start=UBX_START, lat=62.9, lon=27.6, each=None, **kw):
    """A ride north at speed m/s, rising climb m/s: n NAV-PVT messages, hz per second.
    each(i) can change any field of message i."""
    frames = []
    for i in range(n):
        f = dict(kw, **(each(i) if each else {}))
        v = f.pop("speed", speed)
        frames.append(nav_pvt(start + timedelta(seconds=i / hz), lat + i * speed / hz / M_PER_DEG, lon,
                              height=100 + i * climb / hz, vel=(v, 0.0, -climb), **f))
    return frames


def ubx(path, frames):
    path.write_bytes(b"".join(frames))
    return path


class Folder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self._presets, build.PRESETS = build.PRESETS, self.dir / "presets.json"   # none unless a test writes one

    def tearDown(self):
        build.PRESETS = self._presets
        self._tmp.cleanup()

    def build(self, *args):
        """Run build.py's main() and return the page data parsed back out of the HTML."""
        out, printed = self.dir / "site" / "index.html", io.StringIO()
        with redirect_stdout(printed):
            build.main([*map(str, args), "--out", str(out)])
        self.printed = printed.getvalue()
        html = out.read_text(encoding="utf-8")
        script = html.split("<script>", 1)[1].rsplit("</script>", 1)[0]
        self.assertNotIn("</script", script.lower(), "data must not be able to close the script block")
        return json.loads(re.search(r"const T = (\[.*?\])\.map\(", script, re.S).group(1)), html

    def build_fails(self, *args):
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            build.main([*map(str, args), "--out", str(self.dir / "out.html")])
        return str(cm.exception.code)


class GpxSegments(Folder):
    def test_gap_between_segments_adds_no_distance(self):
        first = simulate(50)
        second = simulate(50, lat=60.31, start=START + timedelta(hours=1))   # 1 km away, an hour later
        tracks, _ = self.build(gpx(self.dir / "two.gpx", first, second))
        pts = tracks[0]["points"]
        self.assertEqual({p[6] for p in pts}, {0, 1})
        i = next(i for i, p in enumerate(pts) if p[6] == 1)
        self.assertEqual(pts[i][3], pts[i - 1][3], "the jump across the gap must add no distance")
        self.assertAlmostEqual(pts[-1][3], 2 * 49 * 5, delta=1)
        self.assertAlmostEqual(pts[i][2], 3600, delta=1, msg="time keeps counting across the gap")
        self.assertEqual(pts[0][2:4], [0.0, 0.0])

    def test_speed(self):
        tracks, _ = self.build(gpx(self.dir / "steady.gpx", simulate(100, step_m=5, dt=2)))
        for p in tracks[0]["points"]:
            self.assertAlmostEqual(p[4], 9.0, delta=0.05)   # 5 m every 2 s = 9 km/h


class CsvFormat(Folder):
    def test_semicolons_and_decimal_commas(self):
        path = csv_semicolons(self.dir / "ride.csv", simulate(60))
        self.assertIn(";", path.read_text().splitlines()[1])
        self.assertIn(",", path.read_text().splitlines()[1])
        tracks, _ = self.build(path)
        pts = tracks[0]["points"]
        self.assertEqual(len(pts), 60)
        self.assertAlmostEqual(pts[0][0], 60.3, places=5)
        self.assertAlmostEqual(pts[0][1], 24.6, places=5)
        self.assertAlmostEqual(pts[-1][3], 59 * 5, delta=1)
        self.assertAlmostEqual(pts[0][5], 50.0)

    def test_missing_column_names_the_file(self):
        (self.dir / "bad.csv").write_text("a,b,c\n1,2,3\n4,5,6\n", encoding="utf-8")
        msg = self.build_fails(self.dir / "bad.csv")
        self.assertIn("bad.csv", msg)
        self.assertIn("lat", msg)


class MissingHeights(Folder):
    def test_gpx_without_heights(self):
        tracks, html = self.build(gpx(self.dir / "flat.gpx", simulate(30, heights=False)))
        self.assertTrue(all(p[5] is None for p in tracks[0]["points"]))

    def test_csv_with_some_heights_missing(self):
        pts = simulate(30)
        pts = [(a, b, t, None if i % 3 == 0 else e) for i, (a, b, t, e) in enumerate(pts)]
        tracks, _ = self.build(csv_semicolons(self.dir / "gaps.csv", pts))
        heights = [p[5] for p in tracks[0]["points"]]
        self.assertIsNone(heights[0])
        self.assertIsNotNone(heights[1])

    def test_csv_without_height_column(self):
        path = self.dir / "noele.csv"
        path.write_text("lat,lon,time\n" + "".join(f"{a},{b},{t.isoformat()}\n" for a, b, t, _ in simulate(20)))
        tracks, _ = self.build(path)
        self.assertTrue(all(p[5] is None for p in tracks[0]["points"]))


class SeveralFiles(Folder):
    def test_data_folder_gives_its_ubx_logs_sorted_by_name(self):
        data = self.dir / "data"; data.mkdir()
        ubx(data / "b_later.ubx", ubx_ride(40, start=UBX_START + timedelta(days=3)))
        ubx(data / "a_first.ubx", ubx_ride(80))
        ubx(data / "c_third.UBX", ubx_ride(20, lat=61))
        gpx(data / "d_ride.gpx", simulate(30))
        csv_semicolons(data / "e_ride.csv", simulate(30))
        (data / "notes.txt").write_text("not a track")
        build.DATA, saved = self.dir / "data", build.DATA
        try:
            tracks, _ = self.build()
        finally:
            build.DATA = saved
        self.assertEqual([t["name"] for t in tracks], ["a_first", "b_later", "c_third"])
        for t in tracks:
            self.assertEqual(t["points"][0][2:4], [0.0, 0.0], "every trip starts at zero time and distance")
        self.assertEqual([len(t["points"]) for t in tracks], [80, 40, 20])
        self.assertIn("Left out 2 GPX/CSV files", self.printed)

    def test_data_folder_with_only_gpx_and_csv_says_to_name_them(self):
        data = self.dir / "data"; data.mkdir()
        gpx(data / "ride.gpx", simulate(30))
        csv_semicolons(data / "ride2.csv", simulate(30))
        build.DATA, saved = data, build.DATA
        try:
            msg = self.build_fails()
        finally:
            build.DATA = saved
        self.assertIn("No .ubx files", msg)
        self.assertIn("2 GPX/CSV files are only used when named on the command line", msg)

    def test_files_on_command_line_keep_their_order(self):
        a = gpx(self.dir / "zz.gpx", simulate(10))
        b = csv_semicolons(self.dir / "aa.csv", simulate(12))
        tracks, _ = self.build(a, b)
        self.assertEqual([t["name"] for t in tracks], ["zz", "aa"])

    def test_no_files_is_a_clear_error(self):
        (self.dir / "data").mkdir()
        build.DATA, saved = self.dir / "data", build.DATA
        try:
            msg = self.build_fails()
        finally:
            build.DATA = saved
        self.assertIn("No .ubx files", msg)

    def test_one_unreadable_file_stops_the_build_and_is_named(self):
        good = gpx(self.dir / "good.gpx", simulate(10))
        broken = self.dir / "broken.gpx"
        broken.write_text("<gpx><trk><trkseg><trkpt lat=", encoding="utf-8")
        msg = self.build_fails(good, broken)
        self.assertIn("broken.gpx", msg)
        self.assertFalse((self.dir / "out.html").exists())

    def test_too_few_points_names_the_file(self):
        msg = self.build_fails(gpx(self.dir / "one.gpx", simulate(1)))
        self.assertIn("one.gpx", msg)

    def test_max_points_per_track(self):
        tracks, _ = self.build(gpx(self.dir / "long.gpx", simulate(1000)),
                               gpx(self.dir / "short.gpx", simulate(50)), "--max-points", "100")
        long_, short = tracks
        self.assertLessEqual(len(long_["points"]), 101)
        self.assertEqual(long_["points"][-1][3], round(999 * 5, 1), "the last point is always kept")
        self.assertEqual(len(short["points"]), 50)


class Trimming(Folder):
    def test_trim_each_track_separately(self):
        a = gpx(self.dir / "a.gpx", simulate(201))           # 1000 m
        b = gpx(self.dir / "b.gpx", simulate(401, lat=61))   # 2000 m
        tracks, html = self.build(a, b, "--trim", "300")
        for t, length in zip(tracks, (1000, 2000)):
            pts = t["points"]
            self.assertEqual(pts[0][2:4], [0.0, 0.0], "trimmed track restarts at zero")
            self.assertAlmostEqual(pts[-1][3], length - 600, delta=6)
            self.assertGreater(pts[0][0], 60.3 if t["name"] == "a" else 61, "start was cut away")
        self.assertNotIn("60.300000,", html, "the original start point must not be on the page")

    def test_trim_longer_than_track_names_file(self):
        msg = self.build_fails(gpx(self.dir / "tiny.gpx", simulate(20)), "--trim", "500")
        self.assertIn("tiny.gpx", msg)
        self.assertIn("--trim", msg)


class UbxLogs(Folder):
    def test_checksum(self):
        data = bytes(random.Random(1).randrange(256) for _ in range(500))
        for n in (0, 1, 2, 96, 500):
            self.assertEqual(build.ubx_checksum(data[:n]), fletcher(data[:n]))

    def test_every_point_kept_with_the_receivers_3d_speed(self):
        path = ubx(self.dir / "ride.ubx", ubx_ride(600, hz=10, speed=5.0, climb=1.2))
        tracks, _ = self.build(path, "--max-points", "100", "--smooth", "60")
        t = tracks[0]
        pts = t["points"]
        self.assertEqual(len(pts), 600, "every point is kept, whatever --max-points says")
        self.assertEqual(list(t["ubx"]), list(build.UBX_FIELDS))
        for field, column in t["ubx"].items():
            self.assertEqual(len(column), 600, field)
        self.assertEqual(pts[1][2], 0.1)
        self.assertEqual(pts[-1][2], 59.9)
        speed = math.sqrt(5 ** 2 + 1.2 ** 2) * 3.6            # from north and down velocity
        for p in pts:
            self.assertAlmostEqual(p[4], speed, delta=0.006)
        self.assertAlmostEqual(pts[-1][3], 599 * 0.5, delta=0.05)    # 0.5 m apart on the map
        self.assertAlmostEqual(pts[0][5], 100.0, places=3)
        self.assertAlmostEqual(pts[-1][5], 100 + 599 * 0.12, places=3)
        self.assertEqual({p[6] for p in pts}, {0})
        self.assertEqual(pts[1][0], round(round((62.9 + 0.5 / M_PER_DEG) * 1e7) / 1e7, 7),
                         "positions keep the receiver's 1e-7 degrees")

    def test_speed_is_not_smoothed(self):
        frames = ubx_ride(100, hz=10, each=lambda i: {"speed": 2.0 if i < 50 else 8.0})
        tracks, _ = self.build(ubx(self.dir / "step.ubx", frames), "--smooth", "20")
        speeds = [p[4] for p in tracks[0]["points"]]
        self.assertEqual(speeds[49], 7.2)
        self.assertEqual(speeds[50], 28.8, "the speed changes at once, with no 20 s ramp")

    def test_receiver_values(self):
        frames = [nav_pvt(UBX_START, 62.9, 27.6, carr=2, corr=1),
                  nav_pvt(UBX_START + timedelta(seconds=.1), 62.9, 27.6, carr=1, corr=3, hacc=.052,
                          vacc=.078, sacc=.17, pdop=1.52, course=359.88, course_acc=180),
                  nav_pvt(UBX_START + timedelta(seconds=.2), 62.9, 27.6, carr=0, corr=0, course=-10),
                  nav_pvt(UBX_START + timedelta(seconds=.3), 62.9, 27.6, corr=12)]
        tracks, _ = self.build(ubx(self.dir / "values.ubx", frames))
        u = tracks[0]["ubx"]
        self.assertEqual(u["carr"], [2, 1, 0, 2])
        self.assertEqual(u["corrAge"], [1, 3, 0, 12], "the correction age code, as recorded")
        self.assertEqual(u["hAcc"], [.014, .052, .014, .014])
        self.assertEqual(u["vAcc"], [.02, .078, .02, .02])
        self.assertEqual(u["sAcc"], [.216, .612, .216, .216], "speed accuracy in km/h, like the speed")
        self.assertEqual(u["pDOP"], [1.2, 1.52, 1.2, 1.2])
        self.assertEqual(u["course"], [0, 359.88, 350, 0], "course in 0..360 degrees")
        self.assertEqual(u["courseAcc"], [5, 180, 5, 5])

    def test_garbage_other_messages_and_nmea_are_skipped(self):
        noise = [b"$GNGGA,080000.00,6254.00000,N,02736.00000,E,4,24,0.6,100.0,M,18.0,M,1.0,0000*5C\r\n",
                 ubx_frame(0x01, 0x35, bytes(200)),           # NAV-SAT
                 ubx_frame(0x02, 0x15, bytes(range(256)) * 2),  # RXM-RAWX
                 b"\xb5\x62\x01\x07\xff\xff\x00",             # a false start with a silly length
                 bytes(random.Random(2).randrange(256) for _ in range(300))]
        frames = ubx_ride(50)
        data = b"".join(f + noise[i % len(noise)] for i, f in enumerate(frames))
        tracks, _ = self.build(ubx(self.dir / "mixed.ubx", [data]))
        self.assertEqual(len(tracks[0]["points"]), 50)

    def test_bad_checksum_is_skipped(self):
        frames = ubx_ride(30)
        frames[10] = frames[10][:-1] + bytes([frames[10][-1] ^ 0xFF])     # checksum byte
        frames[20] = frames[20][:40] + bytes([frames[20][40] ^ 1]) + frames[20][41:]   # payload byte
        tracks, _ = self.build(ubx(self.dir / "bad.ubx", frames))
        times = [p[2] for p in tracks[0]["points"]]
        self.assertEqual(len(times), 28)
        self.assertNotIn(1.0, times)
        self.assertNotIn(2.0, times)

    def test_cut_off_last_message(self):
        data = b"".join(ubx_ride(30))[:-40]
        tracks, _ = self.build(ubx(self.dir / "cut.ubx", [data]))
        self.assertEqual(len(tracks[0]["points"]), 29)

    def test_epochs_without_a_usable_fix_are_skipped(self):
        at = lambda s: UBX_START + timedelta(seconds=s)
        frames = [nav_pvt(at(0), 62.9, 27.6), nav_pvt(at(.1), 62.9, 27.6, fix=0),
                  nav_pvt(at(.2), 62.9, 27.6, fix=2), nav_pvt(at(.3), 62.9, 27.6, fix=1),
                  nav_pvt(at(.4), 62.9, 27.6, fix_ok=False), nav_pvt(at(.5), 62.9, 27.6, valid=0b001),
                  nav_pvt(at(.6), 62.9, 27.6, valid=0b010), nav_pvt(at(.7), 62.9, 27.6, invalid_llh=True),
                  nav_pvt(at(.8), 62.9, 27.6, fix=4), nav_pvt(at(.9), 62.9, 27.6)]
        tracks, _ = self.build(ubx(self.dir / "fixes.ubx", frames))
        self.assertEqual([p[2] for p in tracks[0]["points"]], [0, .8, .9],
                         "only 3D fixes (also with dead reckoning) with gnssFixOK, date and time")

    def test_negative_nano_and_leap_second(self):
        frames = [nav_pvt(UBX_START, 62.9, 27.6),
                  nav_pvt(UBX_START + timedelta(seconds=1), 62.9, 27.6, nano=-50_000_000)]
        tracks, _ = self.build(ubx(self.dir / "nano.ubx", frames))
        self.assertEqual(tracks[0]["points"][1][2], .95)
        eve = datetime(2016, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        frames = [nav_pvt(eve, 62.9, 27.6), nav_pvt(eve.replace(microsecond=500000), 62.9, 27.6),
                  nav_pvt(eve, 62.9, 27.6, sec=60), nav_pvt(eve, 62.9, 27.6, sec=60, nano=500_000_000)]
        tracks, _ = self.build(ubx(self.dir / "leap.ubx", frames))
        self.assertEqual([p[2] for p in tracks[0]["points"]], [0, .5, 1, 1.5])

    def test_time_gap_starts_a_new_segment(self):
        first = ubx_ride(50, hz=10)
        later = ubx_ride(50, hz=10, start=UBX_START + timedelta(seconds=30), lat=62.91)
        tracks, _ = self.build(ubx(self.dir / "gap.ubx", first + later))
        pts = tracks[0]["points"]
        self.assertEqual([p[6] for p in pts], [0] * 50 + [1] * 50)
        self.assertEqual(pts[50][3], pts[49][3], "the jump across the gap adds no distance")
        # at 10 per second, 1.1 s without a point is a gap, 0.5 s is not
        skip = lambda gone: [f for i, f in enumerate(ubx_ride(100, hz=10)) if i not in gone]
        tracks, _ = self.build(ubx(self.dir / "short.ubx", skip(range(20, 24))),
                               ubx(self.dir / "long.ubx", skip(range(20, 30))))
        self.assertEqual({p[6] for p in tracks[0]["points"]}, {0})
        self.assertEqual({p[6] for p in tracks[1]["points"]}, {0, 1})

    def test_slow_and_changing_rates_have_no_gaps(self):
        every_2_s = ubx_ride(60, hz=.5)
        changing, t = [], UBX_START
        for i in range(100):          # 10 and 5 per second in turn, like the receiver does
            changing.append(nav_pvt(t, 62.9 + i * 1e-5, 27.6))
            t += timedelta(seconds=.1 if i % 3 else .2)
        tracks, _ = self.build(ubx(self.dir / "slow.ubx", every_2_s), ubx(self.dir / "both.ubx", changing))
        for track in tracks:
            self.assertEqual({p[6] for p in track["points"]}, {0}, track["name"])

    def test_trim_keeps_the_receiver_columns_in_step(self):
        frames = ubx_ride(400, hz=10, speed=5.0, each=lambda i: {"hacc": i / 1000})   # 0.5 m apart
        tracks, _ = self.build(ubx(self.dir / "trim.ubx", frames), "--trim", "50.25")
        t = tracks[0]
        self.assertEqual(len(t["ubx"]["hAcc"]), len(t["points"]))
        self.assertEqual(t["ubx"]["hAcc"][0], .101, "the first kept point is 50.5 m in: number 101")
        self.assertEqual(t["points"][0][2:4], [0, 0])

    def test_gpx_csv_and_ubx_named_together(self):
        data = self.dir / "data"; data.mkdir()
        a = gpx(data / "a.gpx", simulate(300))
        b = ubx(data / "b.UBX", ubx_ride(300))
        c = csv_semicolons(data / "c.csv", simulate(20))
        build.DATA, saved = data, build.DATA
        try:
            alone, _ = self.build()
        finally:
            build.DATA = saved
        self.assertEqual([t["name"] for t in alone], ["b"], "the folder gives only its UBX log")
        tracks, _ = self.build(a, b, c, "--max-points", "100")
        self.assertEqual([t["name"] for t in tracks], ["a", "b", "c"])
        self.assertEqual([("ubx" in t) for t in tracks], [False, True, False])
        self.assertLessEqual(len(tracks[0]["points"]), 101, "GPX is still thinned")
        self.assertEqual(len(tracks[1]["points"]), 300, "UBX is not")

    def test_no_usable_epochs_names_the_file(self):
        frames = [nav_pvt(UBX_START + timedelta(seconds=i), 62.9, 27.6, fix=0) for i in range(5)]
        msg = self.build_fails(ubx(self.dir / "nofix.ubx", frames))
        self.assertIn("nofix.ubx", msg)
        self.assertIn("3D fix", msg)

    def test_no_nav_pvt_names_the_file(self):
        path = self.dir / "text.ubx"
        path.write_bytes(b"$GNRMC,080000.00,A,6254.0,N,02736.0,E,0.0,,021226,,,R*77\r\n" * 20)
        msg = self.build_fails(path)
        self.assertIn("text.ubx", msg)
        self.assertIn("NAV-PVT", msg)

    def test_older_short_nav_pvt_is_explained(self):
        frames = [nav_pvt(UBX_START + timedelta(seconds=i), 62.9, 27.6, length=84) for i in range(5)]
        msg = self.build_fails(ubx(self.dir / "old.ubx", frames))
        self.assertIn("old.ubx", msg)
        self.assertIn("u-blox 8", msg)


class StartTime(Folder):
    """Each track says when its first point was recorded, so the page can line tracks up by the
    clock: the timeline at the top."""

    def test_every_kind_of_file_has_its_clock_start(self):
        tracks, _ = self.build(gpx(self.dir / "a.gpx", simulate(20, start=START + timedelta(minutes=5))),
                               ubx(self.dir / "b.ubx", ubx_ride(50, start=UBX_START + timedelta(seconds=.3))),
                               csv_semicolons(self.dir / "c.csv", simulate(20)))
        expected = [START + timedelta(minutes=5), UBX_START + timedelta(seconds=.3), START]
        for t, when in zip(tracks, expected):
            self.assertAlmostEqual(t["start"], when.timestamp(), places=3,
                                   msg=f"{t['name']} (a CSV time without a zone counts as UTC)")

    def test_seconds_count_from_the_start(self):
        tracks, _ = self.build(gpx(self.dir / "late.gpx", simulate(20, dt=2.0)))
        t = tracks[0]
        self.assertEqual(t["points"][0][2], 0)
        self.assertEqual(t["start"] + t["points"][-1][2], (START + timedelta(seconds=38)).timestamp())

    def test_trim_moves_the_start_to_the_first_kept_point(self):
        frames = ubx_ride(400, hz=10, speed=5.0)               # 0.5 m apart
        tracks, _ = self.build(ubx(self.dir / "trim.ubx", frames), "--trim", "50.25")
        self.assertAlmostEqual(tracks[0]["start"], (UBX_START + timedelta(seconds=10.1)).timestamp(), places=3,
                               msg="point number 101, 10.1 s into the log, is the first one kept")


class Names(Folder):
    def test_ampersand_in_filename(self):
        tracks, html = self.build(gpx(self.dir / "Run & ride.gpx", simulate(10)))
        self.assertEqual(tracks[0]["name"], "Run & ride")

    def test_script_tag_in_name_cannot_break_out(self):
        # Windows can't store "<" or ">" in a filename, so build the page from a track whose
        # name has them, as a file on Linux or macOS would produce.
        name = 'evil</script><script>alert(1)</script> & "co"'
        rows, _ = build.analyse([[(a, b, t.timestamp(), e) for a, b, t, e in simulate(10)]], 20, 0)
        html = build.render("<title>__TITLE__</title><script>const T = __DATA__.map(x => x);</script>",
                            "T", [{"name": name, "points": rows}])
        script = html.split("<script>", 1)[1].rsplit("</script>", 1)[0]
        self.assertNotIn("<", script)
        self.assertIn("\\u003c/script>", script)
        data = json.loads(re.search(r"const T = (\[.*\])\.map", script).group(1))
        self.assertEqual(data[0]["name"], name, "the browser gets the exact name back")

    def test_title_is_escaped_and_cannot_inject_data(self):
        html = build.render("<title>__TITLE__</title><h1>__TITLE__</h1><script>const T = __DATA__;</script>",
                            "A <b> & __DATA__", [])
        self.assertIn("<title>A &lt;b&gt; &amp; __DATA__</title>", html)
        self.assertIn("const T = [];", html)

    def test_template_has_placeholders(self):
        template = (build.HERE / "template.html").read_text(encoding="utf-8")
        self.assertEqual(template.count("__DATA__"), 1)
        self.assertEqual(template.count("__TITLE__"), 1)    # the browser tab's title; the page shows none
        self.assertIn("<title>__TITLE__</title>", template)
        self.assertIn("textContent = t.name", template)
        self.assertNotIn("innerHTML = t.name", template)

    def test_template_help_goes_through_the_hints(self):
        template = (build.HERE / "template.html").read_text(encoding="utf-8")
        # Hover help is in the hint box, which the Hints box turns off: no control may carry the
        # browser's own tooltip as well, or it would still show (and show twice with hints on).
        self.assertNotRegex(template, r'\stitle=["\']')
        self.assertNotIn(".title =", template)
        self.assertIn('<div id="tip" role="tooltip" hidden></div>', template)
        self.assertIn('id="hints" checked', template)
        self.assertIn("e.textContent = s", template)    # hint text goes in as text: names come from filenames

    def test_template_texts_are_in_the_language_table(self):
        template = (build.HERE / "template.html").read_text(encoding="utf-8")
        a = template.index("const TX = {")
        table = template[a:template.index("\n};", a)]
        keys = set(re.findall(r"(?m)(?:^\s+|,\s)([A-Za-z]\w*): \[", table))
        english = {k: v.replace("\\'", "'") for k, v in re.findall(r"\b(\w+): \['((?:[^'\\]|\\.)*)', '", table)}
        self.assertGreater(len(keys), 100)
        # The page's own elements: each names its text, and holds the English until the script runs
        named = re.findall(r'data-tx="(\w+)"[^>]*>([^<]*)<', template)
        self.assertGreater(len(named), 15)
        for key, text in named:
            self.assertEqual(text, english.get(key), key)
        labels = re.findall(r'aria-label="([^"]*)"[^>]*?data-tx-aria="(\w+)"', template)
        self.assertEqual(len(labels), template.count("data-tx-aria="))
        for text, key in labels:
            self.assertEqual(text, english.get(key), key)
        # and every text the script asks for by name
        for key in re.findall(r"\btx\('(\w+)'", template):
            self.assertIn(key, keys)



class Presets(Folder):
    def test_each_preset_gets_a_page_that_opens_its_link(self):
        (self.dir / "presets.json").write_text(json.dumps({
            "preset1": "http://localhost:8000/#spot=60.1,24.9,90,10,70,0.5,60&use=a%2Cb&pass=a%2Cb:2",
            "only-files": "#use=x"}), encoding="utf-8")
        self.build(gpx(self.dir / "a,b.gpx", simulate(50)))
        page = (self.dir / "site" / "preset1" / "index.html").read_text(encoding="utf-8")
        self.assertIn('location.replace("../#spot=60.1,24.9,90,10,70,0.5,60&use=a%2Cb&pass=a%2Cb:2")', page)
        self.assertIn('href="../#spot=60.1,24.9,90,10,70,0.5,60&amp;use=a%2Cb&amp;pass=a%2Cb:2"', page)
        self.assertTrue((self.dir / "site" / "only-files" / "index.html").exists())

    def test_no_presets_file_no_pages(self):
        self.build(gpx(self.dir / "a.gpx", simulate(50)))
        self.assertEqual([p.name for p in (self.dir / "site").iterdir()], ["index.html"])

    def test_bad_presets_stop_the_build(self):
        track = gpx(self.dir / "a.gpx", simulate(50))
        for bad, why in [("{", "Could not read"), ('["#use=a"]', "must be an object"),
                         ('{"../x": "#use=a"}', "may use only"), ('{"p": "use=a"}', "needs a link")]:
            (self.dir / "presets.json").write_text(bad, encoding="utf-8")
            self.assertIn(why, self.build_fails(track))


if __name__ == "__main__":
    unittest.main()
