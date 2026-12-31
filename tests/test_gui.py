from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import clipforge as core
import clipforge_gui as gui


class MarkerTests(unittest.TestCase):
    def test_marker_defaults_and_rejects_zero_clip(self):
        marker = gui.parse_marker(("01:00.5", " aim ", "", ""))
        self.assertEqual(marker, core.Marker(60.5, "aim", 5, 10))
        with self.assertRaises(core.ClipError):
            gui.parse_marker(("0", "", "0", "0"))

    def test_backup_roundtrip_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "markers.csv"
            original = [core.Marker(1.5, "汉字, label", 0.5, 2)]
            gui.save_markers(p, original)
            self.assertEqual(core.read_markers(p, 5, 10), original)
            before = p.read_bytes()
            with self.assertRaises(FileExistsError):
                gui.save_markers(p, [core.Marker(2, "new", 2, 2)])
            self.assertEqual(p.read_bytes(), before)

    def test_batch_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            with patch.object(core, "probe", return_value=(10., False)):
                with self.assertRaises(core.ClipError):
                    gui.build_jobs(Path("source.mp4"), output, [])
                with self.assertRaises(core.ClipError):
                    gui.build_jobs(Path("source.mp4"), output, [core.Marker(15, "bad", 1, 1)])
                self.assertEqual(gui.build_jobs(Path("source.mp4"), output, [core.Marker(1, "good", 5, 5)])[0][:2], (0., 6.))
                self.assertFalse(output.exists())


@unittest.skipUnless(os.environ.get("DISPLAY") or sys.platform != "linux", "Desktop display required (CI supplies Xvfb)")
@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class DesktopSmoke(unittest.TestCase):
    def test_gui_marker_to_mp4(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / "fixture.mp4", Path(tmp) / "clips"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi",
                            "-i", "testsrc2=size=320x180:rate=12:duration=3",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)], check=True)
            root = gui.tk.Tk()
            try:
                app = gui.ClipForgeApp(root)
                root.update()
                errors = []
                app.error = lambda error: errors.append(str(error))
                app.source.set(str(src))
                app.out.set(str(out))
                app.time.set("1.5")
                app.label.set("gui-test")
                app.before.set("0.5")
                app.after.set("0.5")
                app.add()
                self.assertEqual(len(app.markers()), 1)
                app.size.set("180x320")
                app.mode.set("blur")
                app.trim_bottom.set("12")
                app.mute.set(True)
                app.start_render(False)
                deadline = time.monotonic() + 25
                while app.busy and time.monotonic() < deadline:
                    root.update()
                    time.sleep(0.025)
                self.assertFalse(app.busy, "Background export did not settle")
                self.assertEqual(errors, [])
                self.assertTrue((out / "001-gui-test.mp4").exists())
                self.assertIn("Exported 1 clips", app.log.get("1.0", "end"))
                self.assertTrue(all(str(b.cget("state")) == "normal" for b in app.buttons))
            finally:
                root.destroy()


if __name__ == "__main__":
    unittest.main()
