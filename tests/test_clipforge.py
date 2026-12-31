import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import clipforge as c


class Units(unittest.TestCase):
    def test_timestamps(self):
        self.assertEqual(c.timestamp("01:01:02.5"), 3662.5)
        self.assertEqual(c.timestamp("12:30.25"), 750.25)
        for bad in ("", "NaN", "-6", "00:61", "1.5:22", "inf", "0:0:0:0"):
            with self.subTest(bad=bad), self.assertRaises(c.ClipError):
                c.timestamp(bad)

    def test_clamp(self):
        self.assertEqual(c.interval(c.Marker(1, "", 3, 10), 5), (0., 5))
        with self.assertRaises(c.ClipError):
            c.interval(c.Marker(5, "", 1, 1), 5)

    def test_safe_name(self):
        self.assertEqual(c.safe_label("../../nice / shot"), "nice-shot")
        self.assertNotIn("/", c.safe_label("汉字/测试"))

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "markers.csv"
            p.write_text('time,label,before,after\n00:10,"one,two",,3\n', encoding="utf-8")
            self.assertEqual(c.read_markers(p, 4, 5), [c.Marker(10, "one,two", 4, 3)])
            p.write_text("where,label\n0,one\n")
            with self.assertRaises(c.ClipError):
                c.read_markers(p, 4, 5)

    def test_sizes(self):
        self.assertEqual(c.output_size("720x1280"), (720, 1280))
        for bad in ("7x100", "300x401", "4000x4097", "foo"):
            with self.assertRaises(c.ClipError):
                c.output_size(bad)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg not installed")
class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.source = cls.root / "synthetic source.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi",
                        "-i", "testsrc2=size=320x180:rate=12:duration=5",
                        "-f", "lavfi", "-i",
                        "aevalsrc=if(between(t\\,2\\,3)\\,0.5*sin(2*PI*440*t)\\,0):s=8000:d=5",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        str(cls.source)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(Path(c.__file__)), *map(str, args)],
                              text=True, capture_output=True)

    def test_audio_candidates(self):
        out = self.root / "scan.csv"
        result = self.run_cli("scan", self.source, "--out", out, "--count", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        with out.open() as f:
            found = list(csv.DictReader(f))
        self.assertEqual(len(found), 1)
        self.assertTrue(2 <= float(found[0]["time"]) <= 3)
        self.assertNotEqual(self.run_cli("scan", self.source, "--out", out).returncode, 0)

    def test_render_fit_and_crop(self):
        markers = self.root / "test-markers.csv"
        markers.write_text("time,label,before,after\n2.5,a,1,1\n")
        out = self.root / "fit"
        dry = self.run_cli("render", self.source, markers, "--out", out, "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertFalse(out.exists())
        for mode in ("fit", "crop"):
            dst = self.root / mode
            cmd = ["render", self.source, markers, "--out", dst, "--size", "180x320",
                   "--mode", mode]
            if mode == "crop":
                cmd += ["--mute"]
            ret = self.run_cli(*cmd)
            self.assertEqual(ret.returncode, 0, ret.stderr)
            clip = dst / "001-a.mp4"
            details = json.loads(subprocess.check_output(["ffprobe", "-v", "error",
                "-show_format", "-show_streams", "-of", "json", str(clip)]))
            stream = next(s for s in details["streams"] if s["codec_type"] == "video")
            self.assertEqual((stream["width"], stream["height"]), (180, 320))
            self.assertAlmostEqual(float(details["format"]["duration"]), 2.0, delta=0.2)
            self.assertEqual(any(s["codec_type"] == "audio" for s in details["streams"]), mode == "fit")
            previous = clip.read_bytes()
            self.assertNotEqual(self.run_cli(*cmd).returncode, 0)
            self.assertEqual(clip.read_bytes(), previous)

    def test_blur_trim_and_validation(self):
        markers = self.root / "blur-markers.csv"
        markers.write_text("time,label,before,after\n2.5,blur,1,1\n")
        out = self.root / "blur"
        cmd = ["render", self.source, markers, "--out", out, "--size", "180x320", "--mode", "blur", "--trim-bottom", "12"]
        ret = self.run_cli(*cmd)
        self.assertEqual(ret.returncode, 0, ret.stderr)
        clip = out / "001-blur.mp4"
        data = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_format",
                  "-show_streams", "-of", "json", str(clip)]))
        stream = next(s for s in data["streams"] if s["codec_type"] == "video")
        self.assertEqual((stream["width"], stream["height"]), (180, 320))
        self.assertTrue(any(s["codec_type"] == "audio" for s in data["streams"]))
        self.assertAlmostEqual(float(data["format"]["duration"]), 2.0, delta=0.2)
        for invalid in ("-2", "3", "180"):
            path = self.root / f"badtrim-{invalid}"
            result = self.run_cli("render", self.source, markers, "--out", path, "--trim-bottom", invalid)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(path.exists())

    def test_render_with_legacy_console_encoding(self):
        markers = self.root / "legacy-console.csv"
        markers.write_text("time,label,before,after\n2.5,精彩,1,1\n", encoding="utf-8")
        out = self.root / "测试输出"
        env = dict(os.environ, PYTHONIOENCODING="cp1252:strict")
        cli = [sys.executable, str(Path(c.__file__)), "render", str(self.source),
               str(markers), "--out", str(out), "--size", "180x320"]
        for extra in (["--dry-run"], []):
            result = subprocess.run(cli + extra, env=env, capture_output=True,
                                    encoding="cp1252")
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((out / "001-精彩.mp4").exists())
        failed = subprocess.run(cli, env=env, capture_output=True, encoding="cp1252")
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Refusing to overwrite", failed.stderr)
        self.assertNotIn("UnicodeEncodeError", failed.stderr)

    def test_preflight(self):
        markers = self.root / "invalid.csv"
        markers.write_text("time,label\n2,valid\n999,invalid\n")
        out = self.root / "invalid"
        ret = self.run_cli("render", self.source, markers, "--out", out)
        self.assertNotEqual(ret.returncode, 0)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
