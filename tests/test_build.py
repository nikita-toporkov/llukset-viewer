"""Tests for build.py. Run from the project folder:  python -m unittest

Every track here is simulated and written to a temporary folder; nothing goes into data/.
"""
import io, json, math, re, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build  # noqa: E402

START = datetime(2026, 5, 1, 9, 0, tzinfo=timezone.utc)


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


class Folder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def build(self, *args):
        """Run build.py's main() and return the page data parsed back out of the HTML."""
        out = self.dir / "site" / "index.html"
        with redirect_stdout(io.StringIO()):
            build.main([*map(str, args), "--out", str(out)])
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
    def test_each_file_is_its_own_trip_sorted_by_name(self):
        data = self.dir / "data"; data.mkdir()
        csv_semicolons(data / "b_later.csv", simulate(40, start=START + timedelta(days=3)))
        gpx(data / "a_first.gpx", simulate(80))
        gpx(data / "c_third.GPX", simulate(20, lat=61))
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
        self.assertIn("No .gpx or .csv", msg)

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


class Names(Folder):
    def test_ampersand_in_filename(self):
        tracks, html = self.build(gpx(self.dir / "Run & ride.gpx", simulate(10)))
        self.assertEqual(tracks[0]["name"], "Run & ride")

    def test_script_tag_in_name_cannot_break_out(self):
        # Windows can't store "<" or ">" in a filename, so build the page from a track whose
        # name has them, as a file on Linux or macOS would produce.
        name = 'evil</script><script>alert(1)</script> & "co"'
        rows = build.analyse([[(a, b, t.timestamp(), e) for a, b, t, e in simulate(10)]], 20, 0)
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
        self.assertGreaterEqual(template.count("__TITLE__"), 2)
        self.assertIn("textContent = t.name", template)
        self.assertNotIn("innerHTML = t.name", template)


if __name__ == "__main__":
    unittest.main()
