# First export / 第一次导出

This is an early preview, not a signed native installer. Download a tagged source ZIP from the [releases page](https://github.com/168489093-beep/clipforge-local/releases) and extract it. Nothing installs or uploads automatically.

## Install the runtime once / 首次安装环境

- **macOS:** Install Python 3.10+ with Tk support (for example the [Python.org macOS installer](https://www.python.org/downloads/macos/)), and FFmpeg with libx264. If you already use Homebrew, `brew install ffmpeg` installs FFmpeg; if you use Homebrew Python, use the matching `python-tk@X.Y` formula. Check `python3 -m tkinter`.
- **Windows:** Install [Python](https://www.python.org/downloads/windows/) with the Python launcher and Tcl/Tk; install [FFmpeg](https://ffmpeg.org/download.html) including ffprobe and libx264. Add the FFmpeg bin directory to PATH. Reopen the terminal after updating PATH.
- **Linux (Ubuntu/Debian):** `sudo apt install python3 python3-tk ffmpeg`.

## Open / 启动

- **Windows:** double-click `Start-Windows.bat`. If necessary run `py -3 start_clipforge.py --check` in a terminal.
- **macOS:** in Terminal, change to the extracted directory and run `sh Start-macOS.command`. You can also run `python3 start_clipforge.py`. If Finder refuses to launch the downloaded command file, use Terminal rather than disabling security settings.
- **Linux:** `python3 start_clipforge.py`.

Use `--check` to report missing runtime components. It does not test a desktop display or install anything.

## Try with a sample / 无需上传真实素材

1. Run `python3 start_clipforge.py --demo demo` (Windows: `py -3 start_clipforge.py --demo demo`). It creates a *new* folder containing a silent generated test pattern and two markers. The folder must not already exist.
2. Open the desktop app. Choose `demo/demo-pattern.mp4` and a new output folder.
3. Import `demo/markers.csv`. Set 720×1280, blur, trim 0.
4. Select a marker and click **画面预览 / Preview**. Compare the source and actual export framing, jump across the interval, adjust the optional even-pixel trim, then Apply. Check planned cuts and export. Play both clips in your normal player. Or select both markers, run montage preflight and use Montage to create one montage.mp4. Existing files are not overwritten.
5. To provide feedback, use [GitHub Issues](https://github.com/168489093-beep/clipforge-local/issues/new/choose). Share OS, Python/FFmpeg versions and steps; never upload private recordings, credentials or unrelated files.

## 中文快速步骤

解压 ZIP → 安装 Python（含 Tk）和 FFmpeg → 双击 Windows 启动脚本，或在 Mac 终端运行 `sh Start-macOS.command` → 选录像与输出文件夹 → 添加或导入时间点 → 预检查 → 导出。

可用上面的 demo 命令生成完全虚构的彩条测试素材，不必使用自己的视频。请在公开 Issue 中仅分享可公开的复现步骤。macOS/Windows 的原生桌面使用体验仍需真实设备反馈。

## Changing recordings and output drives / 切换素材与输出盘

- When switching recordings, choose Yes to intentionally reuse previous markers, No to clear them, or Cancel to keep the original recording. Save a CSV first if you need a backup. Automatically selected output folders follow the new recording; manual folders are preserved.
- 切换录像时，选“是”保留标记，“否”清空标记，“取消”保留原录像；需要备份请先保存 CSV。自动生成的输出目录随素材更新，手动选择的目录保持不变。
- Export checks whether the destination supports safe hard-link finalization before encoding. If your removable drive cannot support it, choose a new folder on an internal drive and copy the finished clips afterward. Dry run is read-only and cannot verify this filesystem capability.
- 导出会先检测输出位置是否支持安全硬链接。如果外置盘不支持，请先导出到内部硬盘的新目录，再复制 MP4。只读预检查不会写入检测文件，也无法验证文件系统能力。
