from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import clipforge as core
import clipforge_gui as gui


class MontageUnits(unittest.TestCase):
    def test_chronological_windows(self):
        markers = [core.Marker(4, "second", .5, 1), core.Marker(1, "first", 2, .5)]
        self.assertEqual(core.montage_windows(markers, 5), [(0., 1.5), (3.5, 5.)])

    def test_overlap_and_single_selection_rejected(self):
        for markers in ([core.Marker(1, "single", .5, .5)],
                        [core.Marker(1, "a", .5, 1), core.Marker(2, "b", .5, .5)]):
            with self.subTest(markers=markers), self.assertRaises(core.ClipError):
                core.montage_windows(markers, 5.)
        self.assertEqual(core.montage_windows([core.Marker(1, "a", 1, 1),
                                               core.Marker(2.5, "b", .5, .5)], 5),
                         [(0., 2.), (2., 3.)])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class MontageIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.source = cls.root / "source.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi",
                        "-i", "testsrc2=size=320x240:rate=24:duration=6",
                        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                        "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        str(cls.source)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check_montage(self, out, audio):
        result = out / "montage.mp4"
        self.assertEqual(list(out.iterdir()), [result])
        data = json.loads(subprocess.check_output(["ffprobe", "-v", "error",
                          "-show_format", "-show_streams", "-of", "json", str(result)]))
        video = next(s for s in data["streams"] if s["codec_type"] == "video")
        self.assertEqual((video["width"], video["height"]), (180, 320))
        self.assertAlmostEqual(float(data["format"]["duration"]), 2.5, delta=.2)
        self.assertEqual(any(s["codec_type"] == "audio" for s in data["streams"]), audio)
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(result), "-f", "null", "-"], check=True)
        return result

    def test_cli_montage_dry_run_audio_and_overwrite(self):
        csv = self.root / "join.csv"
        csv.write_text("time,label,before,after\n4,second,.75,.75\n1,first,.5,.5\n")
        out = self.root / "cli-output"
        command = [sys.executable, str(Path(core.__file__)), "render", str(self.source), str(csv),
                   "--out", str(out), "--size", "180x320", "--mode", "blur", "--montage"]
        source_before = self.source.read_bytes()
        result = subprocess.run(command + ["--dry-run"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2.500s", result.stdout)
        self.assertFalse(out.exists())
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        video = self.check_montage(out, True)
        before = video.read_bytes()
        denied = subprocess.run(command, capture_output=True, text=True)
        self.assertNotEqual(denied.returncode, 0)
        self.assertEqual(video.read_bytes(), before)
        self.assertEqual(self.source.read_bytes(), source_before)

    def test_mute_montage(self):
        out = self.root / "mute-output"
        core.render_montage(self.source, out / "montage.mp4", [(0.5, 1.5), (3.25, 4.75)],
                           "fit", (180, 320), 20, True)
        self.check_montage(out, False)

    @unittest.skipUnless(os.environ.get("DISPLAY") or sys.platform != "linux", "Desktop display required")
    def test_gui_only_selected_markers_are_joined(self):
        root = gui.tk.Tk()
        try:
            app = gui.ClipForgeApp(root)
            root.update()
            errors = []; app.error = lambda err: errors.append(str(err))
            out = self.root / "gui-output"
            app.source.set(str(self.source));app.out.set(str(out));app.size.set("180x320")
            for m in [("1","first",".5",".5"),("2.0","not-selected","2","3"),("4","second",".75",".75")]:
                for var, val in zip((app.time, app.label, app.before, app.after), m):
                    var.set(val)
                app.add()
            rows = app.table.get_children()
            app.table.selection_set(rows[0], rows[2])
            def settle():
                deadline=time.monotonic()+40
                while app.busy and time.monotonic()<deadline:
                    root.update();time.sleep(.02)
                self.assertFalse(app.busy)
                self.assertEqual(errors, [])
            app.start_montage(True);settle()
            self.assertFalse(out.exists())
            app.start_montage(False);settle()
            self.check_montage(out, True)
            self.assertEqual(len(app.markers()),3)
        finally:
            root.destroy()
