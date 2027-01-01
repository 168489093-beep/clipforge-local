"""Regression tests for source changes and safe export finalization."""
import errno
import os
import sys
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import clipforge as core
import clipforge_gui as gui


class Value:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class FakeRows:
    """Headless table adapter for exercising the real source-switch callbacks."""
    def __init__(self):
        self.rows = {"first": ("2", "red-first", "1", "1"),
                     "second": ("8", "red-second", "1", "1")}

    def get_children(self):
        return tuple(self.rows)

    def item(self, row, option):
        return self.rows[row]

    def delete(self, *rows):
        for row in rows:
            del self.rows[row]


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class MaintenanceRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        for folder, color in (("a", "red"), ("b", "blue")):
            sub = cls.root / folder
            sub.mkdir()
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            f"color=c={color}:s=160x90:r=10:d=12", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", str(sub / "source.mp4")], check=True)
        cls.a, cls.b = cls.root / "a/source.mp4", cls.root / "b/source.mp4"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def app(self):
        app = gui.ClipForgeApp.__new__(gui.ClipForgeApp)
        app.root = Mock()
        app.error = Mock()
        app.source, app.out = Value(), Value()
        app._active_source = app._auto_output = None
        app.table = FakeRows()
        app.accept_source(self.a)
        return app

    def test_picker_cancel_preserves_source_markers_and_output(self):
        app = self.app()
        old_out = app.out.get()
        with patch.object(gui.filedialog, "askopenfilename", return_value=str(self.b)), \
                patch.object(gui.messagebox, "askyesnocancel", return_value=None) as decision:
            app.pick_video()
        decision.assert_called_once()
        self.assertEqual(Path(app.source.get()), self.a.resolve())
        self.assertEqual(len(app.markers()), 2)
        self.assertEqual(app.out.get(), old_out)

    def test_clear_then_no_stale_render_plan(self):
        app = self.app()
        with patch.object(gui.messagebox, "askyesnocancel", return_value=False):
            app.source.set(str(self.b))
            self.assertEqual(app.source_path(), self.b.resolve())
        self.assertEqual(app.markers(), [])
        self.assertEqual(Path(app.out.get()), self.b.resolve().parent / "clipforge-output")
        with self.assertRaises(core.ClipError):
            gui.build_jobs(self.b, Path(app.out.get()), app.markers())

    def test_deliberate_reuse_and_manual_output(self):
        app = self.app()
        custom = self.root / "chosen-output"
        with patch.object(gui.filedialog, "askdirectory", return_value=str(custom)):
            app.pick_folder()
        with patch.object(gui.messagebox, "askyesnocancel", return_value=True) as decision:
            app.source.set(str(self.b))
            source = app.source_path()
            self.assertEqual(app.source_path(), source)  # reselecting same source isn't a new decision
        decision.assert_called_once()
        self.assertEqual(Path(app.out.get()), custom)
        self.assertEqual(len(app.markers()), 2)
        a, b, target = gui.build_jobs(source, custom, app.markers())[0]
        core.render_one(source, target, a, b, "crop", (90, 160), 20, True)
        pixel = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(target),
                                         "-frames:v", "1", "-vf", "scale=1:1",
                                         "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
        self.assertGreater(pixel[2], 200)  # deliberate reuse actually exports blue recording

    @unittest.skipUnless(os.environ.get("DISPLAY") or sys.platform != "linux", "Desktop display required")
    def test_native_gui_switch_prompt_and_auto_folder(self):
        root = gui.tk.Tk()
        try:
            app = gui.ClipForgeApp(root)
            app.source.set(str(self.a))
            app.time.set("2"); app.before.set("1"); app.after.set("1"); app.label.set("first")
            app.add()
            old_out = app.out.get()
            with patch.object(gui.filedialog, "askopenfilename", return_value=str(self.b)), \
                    patch.object(gui.messagebox, "askyesnocancel", return_value=None):
                app.pick_video()
            self.assertEqual(app.source_path(), self.a.resolve())
            self.assertEqual(len(app.markers()), 1)
            self.assertEqual(app.out.get(), old_out)
            with patch.object(gui.messagebox, "askyesnocancel", return_value=False):
                app.source.set(str(self.b))
                self.assertEqual(app.source_path(), self.b.resolve())
            self.assertEqual(app.markers(), [])
            self.assertEqual(Path(app.out.get()), self.b.resolve().parent / "clipforge-output")
        finally:
            root.destroy()

    def test_unsupported_destination_fails_before_encoding_both_modes(self):
        original = core.subprocess.run
        for montage in (False, True):
            target = self.root / f"unsupported-{montage}" / "target.mp4"
            encodes = []
            def track(command, *args, **kwargs):
                if Path(command[0]).stem.lower() == "ffmpeg":
                    encodes.append(command)
                return original(command, *args, **kwargs)
            with self.subTest(montage=montage), patch.object(
                Path, "hardlink_to", side_effect=OSError(getattr(errno, "EOPNOTSUPP", errno.ENOSYS), "simulated unsupported")
            ), patch.object(core.subprocess, "run", side_effect=track):
                with self.assertRaisesRegex(core.ClipError, "internal drive"):
                    if montage:
                        core.render_montage(self.a, target, [(1, 3), (7, 9)], "fit", (90, 160), 20, True)
                    else:
                        core.render_one(self.a, target, 1, 3, "fit", (90, 160), 20, True)
                self.assertEqual(encodes, [])
                self.assertEqual(list(target.parent.iterdir()), [])

    def test_late_target_is_never_overwritten_both_modes(self):
        real_link = Path.hardlink_to
        for montage in (False, True):
            target = self.root / f"late-{montage}" / "target.mp4"
            def inject(destination, staging):
                if destination == target:
                    destination.write_bytes(b"existing sentinel")
                return real_link(destination, staging)
            with self.subTest(montage=montage), patch.object(Path, "hardlink_to", new=inject):
                with self.assertRaisesRegex(core.ClipError, "Refusing to overwrite"):
                    if montage:
                        core.render_montage(self.a, target, [(1, 3), (7, 9)], "fit", (90, 160), 20, True)
                    else:
                        core.render_one(self.a, target, 1, 3, "fit", (90, 160), 20, True)
                self.assertEqual(target.read_bytes(), b"existing sentinel")
                self.assertEqual(list(target.parent.iterdir()), [target])

    def test_permission_and_space_errors_not_mislabeled(self):
        for number in (errno.EACCES, errno.ENOSPC):
            with self.subTest(number=number), patch.object(Path, "hardlink_to", side_effect=OSError(number, "specific error")):
                with self.assertRaisesRegex(core.ClipError, "specific error") as error:
                    core.finalize_no_overwrite(self.a, self.root / "denied.mp4")
                self.assertNotIn("does not support", str(error.exception))


if __name__ == "__main__":
    unittest.main()
