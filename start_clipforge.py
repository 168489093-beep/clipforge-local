#!/usr/bin/env python3
"""Check runtime prerequisites and launch ClipForge; no automatic installation."""
from __future__ import annotations

import argparse
import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path

from console_utils import configure_console


def configure_macos_path() -> None:
    if sys.platform == "darwin":
        # Finder and non-login shells may not inherit Homebrew's PATH.
        entries = os.environ.get("PATH", "").split(os.pathsep)
        for directory in ("/opt/homebrew/bin", "/usr/local/bin"):
            if Path(directory).is_dir() and directory not in entries:
                entries.append(directory)
        os.environ["PATH"] = os.pathsep.join(entries)


def check_runtime() -> list[str]:
    issues: list[str] = []
    if sys.version_info < (3, 10):
        issues.append("Python 3.10 or newer is required.")
    try:
        import tkinter  # noqa: F401
    except (ImportError, OSError):
        issues.append("Tkinter is missing. Install Tk for this Python version.")
    for name in ("ffmpeg", "ffprobe"):
        executable = shutil.which(name)
        if not executable:
            issues.append(f"{name} was not found on PATH.")
            continue
        try:
            flag = "-encoders" if name == "ffmpeg" else "-version"
            result = subprocess.run([executable, "-hide_banner", flag],
                                    capture_output=True, text=True, errors="replace", timeout=15)
            if result.returncode != 0:
                issues.append(f"{name} did not start successfully.")
            elif name == "ffmpeg" and "libx264" not in result.stdout:
                issues.append("FFmpeg needs the libx264 encoder.")
        except (OSError, subprocess.TimeoutExpired) as exc:
            issues.append(f"{name} could not be checked: {exc}")
    return issues


def create_demo(directory: Path) -> tuple[Path, Path]:
    """Create a new folder with original, generated test-pattern media."""
    directory.mkdir(parents=True, exist_ok=False)
    video = directory / "demo-pattern.mp4"
    markers = directory / "markers.csv"
    try:
        subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-nostdin", "-v", "error",
                        "-n", "-f", "lavfi", "-i", "testsrc2=size=640x480:rate=24:duration=12",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
                       check=True, timeout=60)
        with markers.open("x", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["time", "label", "before", "after"])
            writer.writerow([4, "first-clip", 2, 2])
            writer.writerow([8, "second-clip", 2, 2])
    except (OSError, subprocess.SubprocessError):
        # Only remove files we created in our new directory.
        for path in (video, markers):
            path.unlink(missing_ok=True)
        try:
            directory.rmdir()
        except OSError:
            pass
        raise
    return video, markers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Check software dependencies without opening the UI")
    group.add_argument("--demo", metavar="NEW_FOLDER", type=Path, help="Generate a silent test-pattern video and two marker rows")
    args = parser.parse_args(argv)
    configure_macos_path()
    problems = check_runtime()
    if problems:
        print("ClipForge runtime check failed / 运行环境检查失败:", file=sys.stderr)
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        print("See docs/quick-start.md for installation help.", file=sys.stderr)
        return 1
    if args.check:
        print(f"ClipForge dependency check passed (Python {sys.version.split()[0]}).")
        return 0
    if args.demo:
        try:
            video, markers = create_demo(args.demo)
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"Could not generate demo: {exc}", file=sys.stderr)
            return 1
        print(f"Demo created: {video}\nMarkers: {markers}")
        return 0
    try:
        import clipforge_gui
        clipforge_gui.main()
    except Exception as exc:
        # Catch startup failure (e.g. missing display), without installing anything.
        print(f"ClipForge could not launch: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    configure_console()
    raise SystemExit(main())
