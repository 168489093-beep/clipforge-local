# ClipForge Local

[![Test ClipForge](https://github.com/168489093-beep/clipforge-local/actions/workflows/ci.yml/badge.svg)](https://github.com/168489093-beep/clipforge-local/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/168489093-beep/clipforge-local?include_prereleases&label=release)](https://github.com/168489093-beep/clipforge-local/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A small offline tool for turning long gameplay recordings into short, upload-ready 9:16 clips (YouTube Shorts, TikTok, Reels, Douyin). ClipForge uses **Python + FFmpeg**, so no AI account, API key, cloud video processing, or paid service is required.

[中文说明](#中文说明) · [First export / 第一次导出](docs/quick-start.md) · [Releases](https://github.com/168489093-beep/clipforge-local/releases)

## Who it's for

- Creators and editors turning long gameplay recordings or VODs into vertical short clips without uploading raw footage.
- Players who want to keep the full game HUD readable in 9:16 instead of blindly cropping the center.
- Anyone who prefers predictable, repeatable CSV + FFmpeg batch exports before polishing in CapCut/Jianying, Premiere Pro, or DaVinci Resolve.

## Vertical framing modes

| Mode | Result | Best for |
| --- | --- | --- |
| `blur` *(GUI default)* | Full gameplay frame in the center + blurred duplicate background | Keeping HUDs, minimaps, and kill feeds readable on 9:16 |
| `fit` *(CLI default)* | Full frame preserved with letterboxing | Quick review or archival cuts with zero background clutter |
| `crop` | Center-cropped to fill the vertical frame | Action tightly centered in the middle of the screen |

An optional `--trim-bottom` (even pixels) removes a baked-in replay control bar before resizing.

## What it does

- Read timestamp markers from a CSV and trim clips around them, automatically clamping the cuts to the recording's boundaries.
- Suggest candidate markers by scanning audio volume. This is a simple peak heuristic, **not** game-aware kill detection or a trained highlight model. Review candidates before rendering.
- Export batches as H.264 MP4 with AAC audio, optionally muted. Default output is 1080×1920 (9:16).
- Keep the full frame with letterboxing (`fit`), fill the frame by cropping the center (`crop`), or keep the HUD while filling the margins with a blurred duplicate of the source (`blur`). An optional bottom-pixel trim removes a baked-in replay control bar.
- Preview cut times with a dry run, validate all markers before encoding, and refuse to overwrite existing clips. Source files remain unchanged.

## Get started

Download the [current preview source ZIP](https://github.com/168489093-beep/clipforge-local/releases), extract it and follow the [step-by-step quick start](docs/quick-start.md). Use the Windows/macOS launch scripts or `python3 start_clipforge.py`. The launcher detects missing Python/Tk/FFmpeg prerequisites; no software is installed automatically. A generated silent demo is available so you can try a first export without private footage.

## Requirements

- Python 3.10+ (standard library only). The desktop UI also needs Tkinter. Verify with `python3 -m tkinter`; if unavailable, install Tk for the same Python distribution/version.
- FFmpeg and FFprobe in PATH, with the libx264 encoder. Install from a trusted package manager or the [official FFmpeg downloads](https://ffmpeg.org/download.html).

On macOS with Homebrew already installed:

```sh
brew install python ffmpeg
```

On Ubuntu/Debian:

```sh
sudo apt install python3 ffmpeg
```

On Windows, install Python and FFmpeg, add both to PATH, and use `python` instead of `python3` below.

## Desktop GUI

Run from the project directory:

```sh
python3 clipforge_gui.py
```

The bilingual desktop window lets you select a local recording and output folder, add or edit timestamp markers, scan audio candidates, import or export CSV, choose frame dimensions, `fit`/`crop`/`blur`, optional bottom trim and mute, preview the planned cuts, and export several H.264 MP4 clips. Export and scanning run on a background thread so the window remains responsive. Review markers and save them to a CSV before closing. On changing recordings, choose whether to keep or clear the current markers, or cancel and retain the previous recording. An automatically derived output folder follows the source; a manually selected folder is preserved.

If Tkinter is missing on macOS, use a Python distribution distributed with Tk, or install the matching Homebrew `python-tk` formula for your Python version. Verify that the same `python3` can open the Tk test window before launching.

New in v0.5: select a marker (or enter a timestamp and lead/trail lengths) and press **画面预览 / Preview**. Jump to the start, highlight, or near the end, or seek within the interval. A read-only still frame from the source is shown beside the export composition generated with the actual FFmpeg filter. Change fit/crop/blur and drag the bottom-trim slider (even pixels) or use ±2/0; then choose Apply to update the batch settings. This is a still-frame preview, not a video player or automatic highlight detector. Preview does not modify the source or create output files.

New in v0.6: select at least two marker rows (Shift/Ctrl/Command as supported by your desktop), use **集锦预检查** then **合并选中 / Montage** to create one chronological `montage.mp4` without deleting other markers. The tool rejects overlapping windows and existing montage files; it only exports the selected moments. For non-overlapping clips the gaps are omitted and the original audio is retained unless mute is selected.

The GUI defaults to `blur` framing. Trim is measured in even input pixels, defaults to zero, and is optional; review a test export to avoid cropping the HUD. The GUI does not edit the original source, overwrite existing output files, or automatically upload media. If you prefer command-line use, follow the steps below.

## CLI quick start

1. Clone or download this repository. Open a terminal in the project directory.
2. Copy `markers.example.csv` to `markers.csv`. Edit it with a text editor or spreadsheet application and save it as CSV. Each row is the highlight time and optional before/after durations in seconds.

   ```csv
   time,label,before,after
   00:12.5,first-highlight,5,8
   01:05,second-highlight,4,10
   ```

3. Alternatively, suggest candidate moments from loud sounds:

   ```sh
   python3 clipforge.py scan "match.mp4" --out markers.csv --count 8 --spacing 12
   ```

   Review the generated CSV against the source footage. Loud voice, music, and background noise can trigger false positives; quiet highlights can be missed. Without audio, create markers manually.

4. Inspect the planned cuts first:

   ```sh
   python3 clipforge.py render "match.mp4" markers.csv --out outputs --dry-run
   ```

5. Export vertical clips. By default, the full frame is preserved; useful for gameplay HUDs.

   ```sh
   python3 clipforge.py render "match.mp4" markers.csv --out outputs
   ```

   Use a separate directory for a 720×1280 center-cropped version without audio:

   ```sh
   python3 clipforge.py render "match.mp4" markers.csv --out cropped --mode crop --size 720x1280 --mute
   ```

6. For replay recordings with a baked-in bottom strip, use the blurred layout and optionally trim the strip. The exact number must be measured for that recording; the example removes 62 pixels:

   ```sh
   python3 clipforge.py render "match.mp4" markers.csv --out blurred --mode blur --trim-bottom 62
   ```

7. To join two or more manually reviewed, non-overlapping markers into one chronological montage:

   ```sh
   python3 clipforge.py render "match.mp4" markers.csv --out montage-output --mode blur --trim-bottom 62 --montage --dry-run
   python3 clipforge.py render "match.mp4" markers.csv --out montage-output --mode blur --trim-bottom 62 --montage
   ```

   The separate `--montage` option writes one `montage.mp4`, discarding the gaps between cuts. Overlap is rejected instead of duplicating frames. Existing files are not replaced. For individual clips omit `--montage`.

Outputs are named `001-first-highlight.mp4`, etc. An out-of-range marker fails the preflight; a marker close to the start or end is clipped to the source bounds. A blank before/after cell uses the defaults (5 and 10 seconds); override with CLI flags. H.264 quality can be changed with `--crf` (lower is higher quality).

## Privacy and limitations

All media processing is local; there is no upload or telemetry. Only use audio and footage you have the rights to edit and publish. No music is automatically added. Audio ranking uses mono RMS per second and minimum spacing; it does not understand the game. Preview center crops for off-center gameplay; `blur` keeps the foreground frame visible and uses a blurred duplicate behind it. Review the optional bottom crop in a short test first; trimming the wrong amount can cut off game UI. Trim applies to the input frame before resizing; rotated or unusual captures may need separate handling. Original audio is retained by default; use `--mute` to omit it. Export requires a filesystem that allows hard links for non-overwriting atomic finalization. The export now checks this capability before encoding; read-only preflight does not write a test file. Some removable filesystems (e.g. FAT/exFAT) may require exporting to a new folder on an internal drive and copying the finished MP4 afterward. If a batch fails, previously completed clips are preserved.

## Development and status

Version 0.6.1 guards marker reuse when switching recordings and checks safe output finalization before encoding. Version 0.6.0 adds chronological single-file montage export from selected non-overlapping markers. Version 0.5 introduced a read-only still-frame comparison and crop controls to the desktop editor. Version 0.4 introduced first-run setup, a synthetic demo and cross-platform CI configuration. Version 0.3 introduced blur framing and bottom trim following a real 4:3 replay recording test. The tests cover timestamp validation, safe filenames, CSV parsing, input bounds, audio candidate scanning, actual FFmpeg encoding, fit/crop sizing, optional audio and overwrite protection. Integration fixtures are generated locally using test patterns and a non-musical test tone; no third-party gameplay is included.

```sh
python3 -m unittest discover -s tests -v
```

Core and marker helpers tested with Python 3.12 / FFmpeg 7.1 on Linux. The desktop smoke test requires a graphical display; GitHub Actions includes Linux/Xvfb plus macOS and Windows jobs for pushes and pull requests. See the actual run results for platform status. Native Apple Silicon macOS validation with a private replay was completed for v0.5: [anonymized field-test notes](docs/field-test-macos-preview-2026-12-31.md). Windows real-device testing outside hosted CI is still pending. A private real-game replay was tested via the CLI on Linux; see the [anonymized field-test notes](docs/field-test-2026-12-31.md). Feedback and reproducible bug reports are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md), [ROADMAP.md](ROADMAP.md) and the [release checklist](RELEASING.md).

Licensed under [MIT](LICENSE).

---

## 中文说明

ClipForge Local 是一个基于 **Python + FFmpeg** 的本地游戏视频批量剪辑工具。目前的 **v0.6.1** 支持桌面图形界面、模糊背景竖屏与可选底部裁除，同时支持时间点标记、根据音量推荐候选高光、按高光前后时长截取、9:16 竖屏导出，以及保留全部画面或居中裁剪。它不会识别击杀、自动配乐或把素材上传云端。v0.5 新增原图与成片静帧对比、起点/高光/终点跳转以及底部裁除滑条，点击“应用设置”将构图同步到导出。静帧不等于完整视频预览。v0.6 可选择两行以上不重叠标记，预检查后按时间顺序合并成单个 montage.mp4，原列表其他标记保持不变。v0.6.1 切换录像时明确询问是否保留旧标记，自动导出目录随素材更新；导出前检查安全硬链接的支持情况。若外置盘不支持，请先导出到内部硬盘的新文件夹，再复制 MP4。只读预检查不会写入检测文件。

### 适用场景

- 游戏主播/剪辑手批量把长录像切成竖屏粗剪，之后再导入剪映、Premiere Pro 或 DaVinci Resolve 精剪。
- 想在 9:16 竖屏中完整保留游戏 HUD / 小地图 / 击杀提示，不想暴力居中裁切。
- 希望所有处理都在本地完成，不上传原始录像、不修改源文件、不覆盖已有成片。

### 竖屏构图模式对比

| 模式 | 效果 | 适合场景 |
| --- | --- | --- |
| `blur`（GUI 默认） | 中间保留完整画面 + 上下模糊背景填充 | 保留游戏 HUD、小地图与 UI，观感自然 |
| `fit`（CLI 默认） | 完整画面保留，上下黑边 | 快速预览、归档 |
| `crop` | 居中裁剪铺满竖屏 | 画面焦点始终在正中 |

### 快速上手

安装好 Python（含 Tkinter）和 FFmpeg 后，按[快速入门](docs/quick-start.md)启动（Windows 双击启动脚本；Mac 使用终端），也可以运行 `python3 start_clipforge.py` 打开图形界面。选择真实录像，添加或扫描高光标记，手动核对并保存 CSV，预检查后批量导出。不想使用命令行的用户可以全程在界面内完成剪辑。请不要提交游戏录像到代码仓库。

- 自动寻找音量高的候选片段：`python3 clipforge.py scan "match.mp4" --out markers.csv`
- 用 Excel/WPS 或文本编辑器检查、修改 `markers.csv`，按需调整前后秒数。
- 预检查：`python3 clipforge.py render "match.mp4" markers.csv --out outputs --dry-run`
- 批量导出：`python3 clipforge.py render "match.mp4" markers.csv --out outputs`
- 默认输出 1080×1920 MP4，完整画面有黑边。如果要铺满竖屏，使用 `--mode crop`（可能丢失游戏 HUD），或使用 `--mode blur` 保留完整前景并填充模糊背景。若回放底部有控制条，可在试剪后调整 `--trim-bottom`（偶数像素，默认 0）。不保留原声音时加 `--mute`。已有输出不会被覆盖。

音量候选不等于真正的精彩操作；优先使用游戏内置高光标记或自己挑选的时间点。导出后可以继续在剪映、Premiere Pro 或 DaVinci Resolve 中剪辑。
