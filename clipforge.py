#!/usr/bin/env python3
"""Local, marker-based video highlight cutting and batch vertical export."""
from __future__ import annotations

import argparse
import csv
import errno
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from array import array
from dataclasses import dataclass
from pathlib import Path

from console_utils import configure_console

VERSION = "0.6.1"


class ClipError(Exception):
    """An actionable input or rendering error."""


@dataclass(frozen=True)
class Marker:
    time: float
    label: str
    before: float
    after: float


def timestamp(value: str) -> float:
    """Parse seconds or MM:SS[.sss] / HH:MM:SS[.sss]."""
    fields = str(value).strip().split(":")
    if not 1 <= len(fields) <= 3:
        raise ClipError(f"Invalid time: {value!r}")
    try:
        parts = [float(p) for p in fields]
    except ValueError as exc:
        raise ClipError(f"Invalid time: {value!r}") from exc
    if any(not math.isfinite(x) or x < 0 for x in parts):
        raise ClipError(f"Invalid time: {value!r}")
    if len(parts) > 1 and (
        any(x >= 60 for x in parts[1:])
        or any(not x.is_integer() for x in parts[:-1])
    ):
        raise ClipError(f"Invalid clock time: {value!r}")
    result = sum(x * 60 ** (len(parts) - i - 1) for i, x in enumerate(parts))
    if not math.isfinite(result):
        raise ClipError(f"Invalid time: {value!r}")
    return result


def read_markers(path: Path, before: float, after: float) -> list[Marker]:
    items = []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or "time" not in reader.fieldnames:
            raise ClipError("CSV must contain a 'time' column (seconds or clock time).")
        for number, row in enumerate(reader, 2):
            if not any(row.values()):
                continue
            if None in row:
                raise ClipError(f"CSV row {number}: too many columns; quote labels containing commas.")
            try:
                t = timestamp(row.get("time") or "")
                a = timestamp(row.get("before") or str(before))
                b = timestamp(row.get("after") or str(after))
                if a + b <= 0:
                    raise ClipError("Clip length must be greater than zero.")
                items.append(Marker(t, (row.get("label") or "").strip(), a, b))
            except ClipError as e:
                raise ClipError(f"CSV row {number}: {e}") from e
    if not items:
        raise ClipError("No markers found.")
    return items


def interval(marker: Marker, duration: float) -> tuple[float, float]:
    if not 0 <= marker.time < duration:
        raise ClipError(f"Marker {marker.time:g}s lies outside the source ({duration:g}s).")
    start = max(0., marker.time - marker.before)
    end = min(duration, marker.time + marker.after)
    if end - start < 0.05:
        raise ClipError(f"Marker {marker.time:g}s produces a clip shorter than 0.05s.")
    return start, end


def safe_label(label: str) -> str:
    name = re.sub(r"[^\w-]+", "-", label, flags=re.UNICODE).strip("-_")
    return name[:70] or "highlight"


def require_binary(name: str) -> str:
    binary = shutil.which(name)
    if not binary:
        raise ClipError(f"{name} is not installed or not on PATH.")
    return binary


def probe(source: Path) -> tuple[float, bool]:
    cmd = [require_binary("ffprobe"), "-v", "error", "-show_format",
           "-show_streams", "-of", "json", str(source.resolve())]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise ClipError(result.stderr.strip() or "Unable to inspect input.")
    data = json.loads(result.stdout)
    videos = [s for s in data.get("streams", []) if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")]
    if not videos:
        raise ClipError("Input contains no video stream.")
    try:
        duration = float(data.get("format", {}).get("duration"))
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError
    except (TypeError, ValueError):
        raise ClipError("Source duration could not be determined.")
    return duration, any(s.get("codec_type") == "audio" for s in data.get("streams", []))


def validate_trim(source: Path, trim_bottom: int) -> None:
    """Optional even-pixel removal from the bottom of the input frame."""
    if trim_bottom < 0 or trim_bottom % 2:
        raise ClipError("Bottom trim must be a nonnegative even number of pixels.")
    if not trim_bottom:
        return
    result = subprocess.run([require_binary("ffprobe"), "-v", "error",
                             "-select_streams", "V:0", "-show_entries", "stream=height",
                             "-of", "json", str(source.resolve())],
                            capture_output=True, text=True)
    if result.returncode:
        raise ClipError(result.stderr.strip() or "Cannot inspect input height.")
    try:
        height = int(json.loads(result.stdout)["streams"][0]["height"])
    except (IndexError, KeyError, TypeError, ValueError) as exc:
        raise ClipError("Cannot determine input frame height.") from exc
    if height - trim_bottom < 16:
        raise ClipError(f"Bottom trim {trim_bottom}px leaves less than 16px of a {height}px frame.")


def video_filter(mode: str, size: tuple[int, int], trim_bottom: int = 0) -> str:
    w, h = size
    if trim_bottom < 0 or trim_bottom % 2:
        raise ClipError("Bottom trim must be a nonnegative even number of pixels.")
    prefix = f"crop=iw:ih-{trim_bottom}:0:0," if trim_bottom else ""
    scale_fit = f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    scale_crop = f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h}"
    if mode == "fit":
        return prefix + f"{scale_fit},pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1"
    if mode == "crop":
        return prefix + f"{scale_crop},setsar=1"
    if mode == "blur":
        # Fill the vertical canvas with a blurred duplicate of the source.
        # The foreground remains uncropped (apart from the optional trim).
        radius = max(1, min(18, min(w, h) // 8))
        return (prefix + f"split=2[background][foreground];"
                f"[background]{scale_crop},setsar=1,boxblur={radius}:2[bg];"
                f"[foreground]{scale_fit},setsar=1[fg];"
                "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")
    raise ClipError("Unknown framing mode.")

def output_size(value: str) -> tuple[int, int]:
    try:
        w, h = map(int, value.lower().split("x"))
    except ValueError as exc:
        raise ClipError("Size must be WIDTHxHEIGHT, e.g. 1080x1920.") from exc
    if min(w, h) < 16 or max(w, h) > 4096 or w % 2 or h % 2:
        raise ClipError("Width and height must be even, between 16 and 4096.")
    return w, h


def finalize_no_overwrite(staging: Path, output: Path) -> None:
    """Publish a complete file without replacing anything already at the target."""
    try:
        output.hardlink_to(staging)
    except FileExistsError as exc:
        raise ClipError(f"Refusing to overwrite {output}; choose a new output directory.") from exc
    except OSError as exc:
        unsupported = {getattr(errno, name, None) for name in ("ENOSYS", "ENOTSUP", "EOPNOTSUPP", "EXDEV")} - {None}
        if exc.errno in unsupported or getattr(exc, "winerror", None) in (1, 50):
            raise ClipError(
                "此输出位置不支持安全硬链接导出。请选择内部硬盘的新目录，导出后再复制到外置盘。 / "
                "This output filesystem does not support safe hard-link export. "
                "Choose a new folder on an internal drive and copy the MP4 afterward."
            ) from exc
        raise ClipError(f"Unable to safely finalize {output}: {exc}") from exc


def check_export_filesystem(work: Path) -> None:
    """Probe the actual export filesystem before encoding, inside private staging."""
    # This is intentionally NOT part of the read-only dry run.
    with tempfile.TemporaryDirectory(prefix=".check-", dir=work) as directory:
        probe_file = Path(directory) / "probe"
        probe_file.write_bytes(b"clipforge")
        finalize_no_overwrite(probe_file, Path(directory) / "probe-link")


def render_one(source: Path, output: Path, start: float, end: float, mode: str,
               size: tuple[int, int], crf: int, mute: bool, trim_bottom: int = 0) -> None:
    # Render to a temporary file beside the target. A failed encode never
    # leaves a misleading final file; hard-link atomically only if absent.
    validate_trim(source, trim_bottom)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ClipError(f"Refusing to overwrite {output}")
    with tempfile.TemporaryDirectory(prefix=".clipforge-", dir=output.parent) as tmp:
        check_export_filesystem(Path(tmp))
        staging = Path(tmp) / "clip.mp4"
        cmd = [require_binary("ffmpeg"), "-hide_banner", "-loglevel", "error",
               "-nostdin", "-ss", f"{start:.6f}", "-i", str(source.resolve()),
               "-t", f"{end-start:.6f}", "-map", "0:V:0"]
        if mute:
            cmd += ["-an"]
        else:
            cmd += ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "128k"]
        cmd += ["-vf", video_filter(mode, size, trim_bottom), "-c:v", "libx264",
                "-preset", "fast", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", "-map_metadata", "-1",
                "-map_chapters", "-1", str(staging)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode:
            raise ClipError(result.stderr.strip() or "FFmpeg failed.")
        # Same-filesystem link prevents a race from overwriting a new file.
        finalize_no_overwrite(staging, output)


def montage_windows(markers: list[Marker], duration: float) -> list[tuple[float, float]]:
    """Plan chronological, non-overlapping cuts from explicit selected markers."""
    if len(markers) < 2:
        raise ClipError("Select at least two markers for a montage.")
    windows = sorted(interval(marker, duration) for marker in markers)
    for (_, previous_end), (next_start, _) in zip(windows, windows[1:]):
        if next_start < previous_end - 1e-7:
            raise ClipError("Montage intervals overlap. Shorten a marker window or remove it before joining.")
    return windows


def render_montage(source: Path, output: Path, windows: list[tuple[float, float]],
                   mode: str, size: tuple[int, int], crf: int, mute: bool,
                   trim_bottom: int = 0) -> None:
    """Encode selected intervals consistently, then concatenate into one atomic MP4."""
    if len(windows) < 2:
        raise ClipError("A montage requires at least two intervals.")
    duration, _ = probe(source)
    last = 0.
    for start, end in windows:
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration + 1e-7
                and end-start >= .05 and start >= last - 1e-7):
            raise ClipError("Invalid, overlapping or unordered montage interval.")
        last = end
    validate_trim(source, trim_bottom)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise ClipError(f"Refusing to overwrite {output}; choose a new output directory.")
    with tempfile.TemporaryDirectory(prefix=".clipforge-montage-", dir=output.parent) as directory:
        work = Path(directory)
        check_export_filesystem(work)
        parts = []
        for n, (start, end) in enumerate(windows, 1):
            part = work / f"part-{n:04d}.mp4"
            render_one(source, part, start, end, mode, size, crf, mute, trim_bottom)
            parts.append(part.name)
        # All parts were generated with the same encoder and settings from one source.
        # Relative fixed filenames avoid quoting issues on Windows or non-ASCII paths.
        manifest = work / "parts.ffconcat"
        manifest.write_text("ffconcat version 1.0\n" + "".join(f"file '{part}'\n" for part in parts), encoding="ascii")
        joined = work / "joined.mp4"
        command = [require_binary("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin",
                   "-f", "concat", "-safe", "1", "-i", str(manifest),
                   "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-movflags", "+faststart",
                   "-map_metadata", "-1", "-map_chapters", "-1", str(joined)]
        result = subprocess.run(command, capture_output=True, text=True, errors="replace")
        if result.returncode:
            raise ClipError(result.stderr.strip() or "Could not join montage.")
        finalize_no_overwrite(joined, output)


def audio_candidates(source: Path, count: int, spacing: float) -> list[tuple[float, float]]:
    """Rank non-overlapping one-second windows by RMS of decoded mono audio."""
    _, has_audio = probe(source)
    if not has_audio:
        return []
    rate = 8000
    cmd = [require_binary("ffmpeg"), "-nostdin", "-v", "error", "-i",
           str(source.resolve()), "-map", "0:a:0", "-ac", "1", "-ar", str(rate),
           "-f", "s16le", "-"]
    results = []
    with tempfile.TemporaryFile() as err:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err) as proc:
            assert proc.stdout is not None
            index = 0
            while True:
                raw = proc.stdout.read(rate * 2)
                if not raw:
                    break
                raw = raw[:len(raw)//2*2]
                if not raw:
                    break
                samples = array("h")
                samples.frombytes(raw)
                if sys.byteorder != "little":
                    samples.byteswap()
                rms = math.sqrt(sum(x*x for x in samples) / len(samples)) / 32768
                if rms >= 0.005:
                    results.append((index + len(samples)/(2*rate), rms))
                index += 1
            if proc.wait():
                err.seek(0)
                raise ClipError(err.read().decode(errors="replace").strip() or "Audio scan failed.")
    selected = []
    for t, strength in sorted(results, key=lambda v: (-v[1], v[0])):
        if all(abs(t - s[0]) >= spacing for s in selected):
            selected.append((t, strength))
            if len(selected) == count:
                break
    return sorted(selected)


def plan(source: Path, markers: Path, out: Path, before: float, after: float):
    duration, _ = probe(source)
    items = read_markers(markers, before, after)
    jobs = []
    for n, marker in enumerate(items, 1):
        a, b = interval(marker, duration)
        output = out / f"{n:03d}-{safe_label(marker.label)}.mp4"
        if output.exists():
            raise ClipError(f"Refusing to overwrite {output}; choose a new output directory.")
        jobs.append((a, b, output))
    return jobs


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="Suggest edit markers from loud audio (review before exporting).")
    scan.add_argument("video", type=Path)
    scan.add_argument("--out", type=Path, required=True, help="New CSV file.")
    scan.add_argument("--count", type=int, default=10)
    scan.add_argument("--spacing", type=timestamp, default=12.)
    render = sub.add_parser("render", help="Cut clips from markers in CSV.")
    render.add_argument("video", type=Path)
    render.add_argument("markers", type=Path)
    render.add_argument("--out", type=Path, required=True)
    render.add_argument("--before", type=timestamp, default=5.)
    render.add_argument("--after", type=timestamp, default=10.)
    render.add_argument("--mode", choices=["fit", "crop", "blur"], default="fit")
    render.add_argument("--size", type=output_size, default=(1080, 1920))
    render.add_argument("--crf", type=int, default=20)
    render.add_argument("--trim-bottom", type=int, default=0, help="Remove replay controls: even pixels from input bottom (default 0).")
    render.add_argument("--mute", action="store_true", help="Omit original audio.")
    render.add_argument("--dry-run", action="store_true")
    render.add_argument("--montage", action="store_true", help="Join two or more non-overlapping markers into montage.mp4 (chronological).")
    args = parser.parse_args(argv)
    try:
        if args.command == "scan":
            if args.count < 1 or args.count > 100 or args.spacing < 1:
                raise ClipError("Use 1–100 candidates and spacing of at least one second.")
            if args.out.exists():
                raise ClipError(f"Refusing to overwrite {args.out}")
            candidates = audio_candidates(args.video, args.count, args.spacing)
            if not candidates:
                print("No audible highlight candidates; create markers manually.", file=sys.stderr)
                return 1
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["time", "label", "before", "after"])
                for n, (time, _) in enumerate(candidates, 1):
                    writer.writerow([f"{time:.3f}", f"audio-candidate-{n:02d}", "", ""])
            print(f"Wrote {len(candidates)} audio candidates to {args.out}. Review/edit the CSV.")
            return 0
        if not 0 <= args.crf <= 51:
            raise ClipError("CRF must be in the range 0–51.")
        validate_trim(args.video, args.trim_bottom)
        if args.montage:
            duration, _ = probe(args.video)
            windows = montage_windows(read_markers(args.markers, args.before, args.after), duration)
            target = args.out / "montage.mp4"
            if target.exists():
                raise ClipError(f"Refusing to overwrite {target}; choose a new output directory.")
            for n, (start, end) in enumerate(windows, 1):
                print(f"[{n}/{len(windows)}] {start:.3f}-{end:.3f}s", flush=True)
            print(f"Montage: {sum(end-start for start,end in windows):.3f}s -> {target}", flush=True)
            if not args.dry_run:
                render_montage(args.video, target, windows, args.mode, args.size,
                               args.crf, args.mute, args.trim_bottom)
            return 0
        jobs = plan(args.video, args.markers, args.out, args.before, args.after)
        for start, end, output in jobs:
            print(f"{start:.3f}-{end:.3f}s -> {output}", flush=True)
            if not args.dry_run:
                render_one(args.video, output, start, end, args.mode, args.size, args.crf, args.mute, args.trim_bottom)
        return 0
    except (ClipError, OSError, json.JSONDecodeError, csv.Error) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    configure_console()
    raise SystemExit(main())
