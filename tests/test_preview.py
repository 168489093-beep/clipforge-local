from pathlib import Path
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest

import clipforge as core
import clipforge_gui as gui
import clipforge_preview as preview


def dimensions(png):
    assert png.startswith(preview.PNG_SIGNATURE)
    return struct.unpack(">II", png[16:24])


class PreviewUnits(unittest.TestCase):
    def test_preview_time_bounds(self):
        self.assertEqual(preview.frame_timestamp(-1., 5.), 0)
        self.assertEqual(preview.frame_timestamp(4., 5.), 4.)
        self.assertAlmostEqual(preview.frame_timestamp(5., 5.), 4.9)
        self.assertEqual(preview.frame_timestamp(0.05, .08), 0.)
        with self.assertRaises(core.ClipError):
            preview.frame_timestamp(float("nan"), 5.)
        self.assertEqual(preview.PreviewInfo(5, 320, 181).max_trim, 164)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class PreviewIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.source = cls.root / "source.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi",
                        "-i", "testsrc2=size=320x240:rate=24:duration=3",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(cls.source)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_preview_composition_and_no_file_writes(self):
        before = self.source.read_bytes()
        existing = set(self.root.iterdir())
        info = preview.inspect_source(self.source)
        self.assertEqual((info.width, info.height), (320, 240))
        self.assertAlmostEqual(info.duration, 3., places=1)
        request = preview.PreviewRequest(1.5, "blur", (180, 320), 0)
        original, rendered = preview.preview_pair(self.source, info, request)
        original2, trimmed = preview.preview_pair(self.source, info, preview.PreviewRequest(1.5, "blur", (180, 320), 30))
        self.assertEqual(original, original2)
        self.assertNotEqual(rendered, trimmed)
        for mode in ("fit", "crop"):
            _, framed = preview.preview_pair(self.source, info, preview.PreviewRequest(1.5, mode, (180, 320), 0))
            self.assertEqual(dimensions(framed), dimensions(rendered))
            self.assertNotEqual(framed, rendered)
        self.assertEqual(dimensions(original), (480, 360))
        self.assertEqual(dimensions(rendered), (242, 430))
        self.assertEqual(before, self.source.read_bytes())
        self.assertEqual(existing, set(self.root.iterdir()))

    def test_invalid_trim_rejected(self):
        info = preview.inspect_source(self.source)
        for trim in (-2, 1, info.max_trim + 2):
            with self.subTest(trim=trim), self.assertRaises(core.ClipError):
                preview.preview_pair(self.source, info, preview.PreviewRequest(1.5, "blur", (180, 320), trim))

    @unittest.skipUnless(os.environ.get("DISPLAY") or sys.platform != "linux", "Desktop display required")
    def test_desktop_preview_scrub_adjust_apply(self):
        root = gui.tk.Tk()
        try:
            app = gui.ClipForgeApp(root)
            root.update()
            app.source.set(str(self.source));app.out.set(str(self.root / "no-write"))
            app.time.set("1.5");app.label.set("gameplay");app.before.set("1");app.after.set("1")
            app.add()
            app.table.selection_set(app.table.get_children()[0])
            app.size.set("180x320")
            app.trim_bottom.set("12")
            window = app.open_preview()
            self.assertIsNotNone(window)
            def wait_ready(predicate):
                deadline = time.monotonic() + 30
                while not predicate() and time.monotonic() < deadline:
                    root.update();time.sleep(.02)
                self.assertTrue(predicate(), window.status.get())
            wait_ready(lambda: window.last_rendered is not None)
            self.assertEqual(window.last_rendered.trim, 12)
            self.assertEqual(len(window.images), 2)
            self.assertAlmostEqual(window.last_rendered.time, 1.5, places=2)
            window.jump("start")
            wait_ready(lambda: window.last_rendered is not None)
            self.assertAlmostEqual(window.last_rendered.time, .5, places=2)
            window.adjust_trim(2)
            window.adjust_trim(2)
            window.mode.set("crop");window.changed()
            wait_ready(lambda: window.last_rendered is not None)
            self.assertEqual(window.last_rendered.trim, 16)
            self.assertEqual(window.last_rendered.mode, "crop")
            window.jump("end")
            wait_ready(lambda: window.last_rendered is not None)
            self.assertAlmostEqual(window.last_rendered.time, 2.45, places=2)
            window.apply()
            self.assertEqual(app.mode.get(), "crop")
            self.assertEqual(app.trim_bottom.get(), "16")
            self.assertFalse((self.root / "no-write").exists())
        finally:
            root.destroy()
