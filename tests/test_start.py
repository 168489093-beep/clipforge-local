import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import start_clipforge as start


class StartupTests(unittest.TestCase):
    def test_missing_ffmpeg_has_actionable_message(self):
        with patch.object(start.shutil, "which", return_value=None):
            messages = start.check_runtime()
        self.assertIn("ffmpeg was not found on PATH.", messages)
        self.assertIn("ffprobe was not found on PATH.", messages)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_check_and_generate_demo(self):
        script = str(Path(start.__file__))
        result = subprocess.run([sys.executable, script, "--check"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with tempfile.TemporaryDirectory() as root:
            new_dir = Path(root) / "demo with spaces"
            result = subprocess.run([sys.executable, script, "--demo", str(new_dir)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            video = new_dir / "demo-pattern.mp4"
            self.assertTrue(video.is_file())
            before = video.read_bytes()
            with (new_dir / "markers.csv").open(newline="") as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 2)
            self.assertNotEqual(subprocess.run([sys.executable, script, "--demo", str(new_dir)],
                                              capture_output=True).returncode, 0)
            self.assertEqual(video.read_bytes(), before)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_demo_with_legacy_console_encoding(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252:strict")
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "测试素材"
            cmd = [sys.executable, str(Path(start.__file__)), "--demo", str(folder)]
            result = subprocess.run(cmd, env=env, capture_output=True, encoding="cp1252")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((folder / "demo-pattern.mp4").exists())
            failed = subprocess.run(cmd, env=env, capture_output=True, encoding="cp1252")
            self.assertNotEqual(failed.returncode, 0)
            self.assertNotIn("UnicodeEncodeError", failed.stderr)
