"""Read-only, on-demand frame comparison for the ClipForge desktop editor."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import json
import math
from pathlib import Path
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk
from typing import Callable

import clipforge as core

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class PreviewInfo:
    duration: float
    width: int
    height: int

    @property
    def max_trim(self) -> int:
        return max(0, (self.height - 16) // 2 * 2)


@dataclass(frozen=True)
class PreviewRequest:
    time: float
    mode: str
    size: tuple[int, int]
    trim: int


def inspect_source(source: Path) -> PreviewInfo:
    cmd = [core.require_binary("ffprobe"), "-v", "error", "-select_streams", "V:0",
           "-show_entries", "stream=width,height:format=duration", "-of", "json", str(source.resolve())]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=15)
        if result.returncode:
            raise core.ClipError(result.stderr.decode("utf-8", "replace").strip() or "Cannot inspect preview source.")
        data = json.loads(result.stdout)
        fmt, stream = data["format"], data["streams"][0]
        duration, width, height = float(fmt["duration"]), int(stream["width"]), int(stream["height"])
        if not math.isfinite(duration) or duration <= 0 or min(width, height) < 16:
            raise ValueError("Invalid frame dimensions or duration")
        return PreviewInfo(duration, width, height)
    except subprocess.TimeoutExpired as exc:
        raise core.ClipError("Preview source inspection timed out; try a local file.") from exc
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise core.ClipError("Cannot determine the preview source dimensions or duration.") from exc


def frame_timestamp(requested: float, duration: float) -> float:
    """Avoid seeking at the exact end-of-file; previews show a nearby decoded frame."""
    if not math.isfinite(requested) or not math.isfinite(duration) or duration <= 0:
        raise core.ClipError("Invalid preview time.")
    return max(0., min(requested, max(0., duration - .1)))


def _frame(source: Path, time: float, filters: str) -> bytes:
    command = [core.require_binary("ffmpeg"), "-hide_banner", "-loglevel", "error",
               "-nostdin", "-ss", f"{time:.6f}", "-i", str(source.resolve()),
               "-map", "0:V:0", "-an", "-frames:v", "1", "-vf", filters,
               "-c:v", "png", "-f", "image2pipe", "-"]
    try:
        result = subprocess.run(command, capture_output=True, timeout=25)
    except subprocess.TimeoutExpired as exc:
        raise core.ClipError("Frame preview timed out; try a nearby time.") from exc
    if result.returncode or not result.stdout.startswith(PNG_SIGNATURE):
        raise core.ClipError(result.stderr.decode("utf-8", "replace").strip()
                             or "No frame at this time. Try a nearby moment.")
    return result.stdout


def preview_pair(source: Path, info: PreviewInfo, request: PreviewRequest) -> tuple[bytes, bytes]:
    """Return original and composed stills using the actual export filter; no video files written."""
    if request.trim < 0 or request.trim % 2 or request.trim > info.max_trim:
        raise core.ClipError(f"Bottom trim must be an even number from 0 to {info.max_trim}px.")
    w, h = core.output_size(f"{request.size[0]}x{request.size[1]}")
    t = frame_timestamp(request.time, info.duration)
    # Build at actual output size before downscaling, preserving export filter geometry and blur radius.
    original = _frame(source, t, "scale=480:360:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1")
    composed = _frame(source, t, core.video_filter(request.mode, (w, h), request.trim) +
                      ",scale=410:430:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1")
    return original, composed


class FramePreview:
    """Modal still-frame preview. Background FFmpeg jobs never touch Tk directly."""
    def __init__(self, root: tk.Misc, source: Path, marker: core.Marker,
                 mode: str, size: tuple[int, int], trim: int,
                 apply_settings: Callable[[str, int], None]):
        self.source, self.marker, self.size = source, marker, size
        self.apply_settings = apply_settings
        self.info: PreviewInfo | None = None
        self.start = self.end = 0.
        self.closed = False
        self.worker_running = False
        self.pending: tuple[int, PreviewRequest] | None = None
        self.generation = 0
        self.last_rendered: PreviewRequest | None = None
        self.last_error: str | None = None
        self.debounce_id = None
        self.poll_id = None
        self.events = queue.Queue()
        self.images: tuple[tk.PhotoImage, tk.PhotoImage] | None = None
        self.window = tk.Toplevel(root)
        win = self.window
        win.title("画面与时间点预览 / Frame preview")
        win.transient(root)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.columnconfigure(0, weight=1)
        win.rowconfigure(2, weight=1)
        win.geometry("930x760")
        win.minsize(760, 650)
        self.mode = tk.StringVar(master=win, value=mode)
        self.initial_trim = trim
        self.trim = tk.IntVar(master=win, value=0)
        self.time = tk.DoubleVar(master=win, value=marker.time)
        self.interval_text = tk.StringVar(master=win, value=f"{marker.label} · 正在读取录像 / Inspecting video…")
        self.status = tk.StringVar(master=win, value="正在读取 / Inspecting…")
        self.setup()
        win.grab_set()
        self.worker_running = True
        def inspect():
            try:
                self.events.put(("info", inspect_source(source), None))
            except Exception as exc:
                self.events.put(("info", None, str(exc)))
        threading.Thread(target=inspect, daemon=True).start()
        self.poll_id = win.after(60, self.poll)

    def setup(self):
        w = self.window
        header = ttk.Frame(w, padding=(14, 12, 14, 4))
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="对比原图与实际导出构图 / Compare source and export",
                  font=("TkDefaultFont", 13, "bold")).pack(anchor="w")
        ttk.Label(header, textvariable=self.interval_text, wraplength=850).pack(anchor="w", pady=(5, 0))
        timeline = ttk.Frame(w, padding=(14, 0, 14, 4))
        timeline.grid(row=1, column=0, sticky="ew")
        timeline.columnconfigure(3, weight=1)
        self.jump_buttons = []
        for i, (name, which) in enumerate((("起点 / Start", "start"), ("高光 / Mark", "mark"), ("终点 / End", "end"))):
            button = ttk.Button(timeline, text=name, command=lambda which=which: self.jump(which), state="disabled")
            button.grid(row=0, column=i, padx=(0, 5)); self.jump_buttons.append(button)
        self.time_scale = tk.Scale(timeline, variable=self.time, from_=0, to=1, resolution=.01,
                                   orient="horizontal", command=self.changed, length=180, state="disabled")
        self.time_scale.grid(row=0, column=3, sticky="ew")
        panels = ttk.Frame(w, padding=(14, 0, 14, 4))
        panels.grid(row=2, column=0, sticky="nsew")
        panels.columnconfigure(0, weight=1); panels.columnconfigure(1, weight=1)
        panels.rowconfigure(0, weight=1)
        left = ttk.LabelFrame(panels, text="原始画面 / Source")
        right = ttk.LabelFrame(panels, text=f"导出构图 / {self.size[0]}×{self.size[1]}")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 5)); right.grid(row=0, column=1, sticky="nsew")
        self.original_label = ttk.Label(left, text="读取中 / Loading…", anchor="center")
        self.composed_label = ttk.Label(right, text="读取中 / Loading…", anchor="center")
        self.original_label.pack(fill="both", expand=True)
        self.composed_label.pack(fill="both", expand=True)
        controls = ttk.Frame(w, padding=(14, 4, 14, 4))
        controls.grid(row=3, column=0, sticky="ew");controls.columnconfigure(3, weight=1)
        ttk.Label(controls, text="画面 / Framing").grid(row=0, column=0, padx=(0, 5))
        self.mode_box = ttk.Combobox(controls, textvariable=self.mode, values=("fit", "crop", "blur"),
                                    state="disabled", width=8)
        self.mode_box.grid(row=0, column=1, padx=(0, 10))
        self.mode_box.bind("<<ComboboxSelected>>", self.changed)
        ttk.Label(controls, text="底部裁除 / Trim px").grid(row=0, column=2, padx=4)
        self.trim_scale = tk.Scale(controls, variable=self.trim, from_=0, to=0, resolution=2,
                                  orient="horizontal", command=self.changed, length=180, state="disabled")
        self.trim_scale.grid(row=0, column=3, sticky="ew")
        self.trim_buttons = []
        for col, (label, delta) in enumerate((("−2", -2), ("+2", 2), ("0", None)), start=4):
            b = ttk.Button(controls, text=label, width=4, command=lambda x=delta: self.adjust_trim(x), state="disabled")
            b.grid(row=0, column=col, padx=3);self.trim_buttons.append(b)
        footer = ttk.Frame(w, padding=(14, 3, 14, 10)); footer.grid(row=4, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.status, wraplength=680).grid(row=0, column=0, sticky="w")
        ttk.Label(footer, text="静帧预览，不播放视频。调整后应用到批量导出。 / Still-frame preview; apply to all exports.",
                  wraplength=680).grid(row=1, column=0, sticky="w")
        self.apply_button = ttk.Button(footer, text="应用设置 / Apply", command=self.apply, state="disabled")
        self.apply_button.grid(row=0, column=1, rowspan=2, padx=4)
        ttk.Button(footer, text="取消 / Close", command=self.close).grid(row=0, column=2, rowspan=2, padx=4)

    def initialize(self, info: PreviewInfo):
        self.info = info
        self.start, self.end = core.interval(self.marker, info.duration)
        self.trim_scale.configure(to=info.max_trim, state="normal")
        self.trim.set(min(self.initial_trim, info.max_trim))
        self.time_scale.configure(from_=self.start, to=self.end, state="normal")
        self.mode_box.configure(state="readonly")
        for button in self.jump_buttons + self.trim_buttons:
            button.configure(state="normal")
        self.interval_text.set(
            f"{self.marker.label} | {self.start:.3f} → {self.end:.3f}s · {self.end - self.start:.3f}s | "
            f"{info.width}×{info.height} · trimmed 0–{info.max_trim}px")
        self.jump("mark")

    def jump(self, which: str):
        if self.info is None:
            return
        t = {"start": self.start, "mark": self.marker.time, "end": max(self.start, self.end - .05)}[which]
        self.time.set(frame_timestamp(t, self.info.duration))
        self.changed()

    def adjust_trim(self, delta: int | None):
        if self.info is None:
            return
        value = 0 if delta is None else self.trim.get() + delta
        self.trim.set(max(0, min(self.info.max_trim, value)))
        self.changed()

    def changed(self, _value=None):
        if self.closed or self.info is None:
            return
        self.generation += 1
        self.last_rendered = None
        self.apply_button.configure(state="disabled")
        self.status.set("更新预览 / Updating…")
        # Clear stale queued work; only the latest control values should ever display.
        self.pending = None
        if self.debounce_id is not None:
            self.window.after_cancel(self.debounce_id)
        self.debounce_id = self.window.after(180, self.enqueue)

    def enqueue(self):
        self.debounce_id = None
        if self.closed or self.info is None:
            return
        req = PreviewRequest(frame_timestamp(min(self.time.get(), max(self.start, self.end - .05)), self.info.duration),
                             self.mode.get(), self.size, self.trim.get())
        self.pending = (self.generation, req)
        self.start_pending()

    def start_pending(self):
        if self.closed or self.worker_running or self.pending is None or self.info is None:
            return
        generation, request = self.pending
        self.pending = None;self.worker_running = True
        info = self.info
        def render():
            try:
                imgs = preview_pair(self.source, info, request)
                self.events.put(("frame", (generation, request, imgs), None))
            except Exception as exc:
                self.events.put(("frame", (generation, request, None), str(exc)))
        threading.Thread(target=render, daemon=True).start()

    def poll(self):
        if self.closed:
            return
        try:
            while True:
                event, value, error = self.events.get_nowait()
                self.worker_running = False
                if event == "info":
                    if error:
                        self.last_error = error;self.status.set(f"读取失败 / {error}")
                    else:
                        try:
                            self.initialize(value)
                        except core.ClipError as exc:
                            self.last_error = str(exc);self.status.set(str(exc))
                    continue
                gen, request, imgs = value
                if gen != self.generation:
                    continue  # an older preview must not override the latest change
                if error:
                    self.last_error = error
                    self.status.set(f"预览失败 / {error}")
                else:
                    try:
                        self.images = tuple(tk.PhotoImage(master=self.window, data=base64.b64encode(png).decode("ascii")) for png in imgs)
                        self.original_label.configure(image=self.images[0], text="")
                        self.composed_label.configure(image=self.images[1], text="")
                        self.last_rendered = request
                        self.last_error = None
                        self.status.set(f"当前帧 / Frame ≈ {request.time:.2f}s · {request.mode} · trim {request.trim}px")
                        self.apply_button.configure(state="normal")
                    except tk.TclError as exc:
                        self.status.set(f"不能显示预览 / {exc}")
                        self.last_error = str(exc)
        except queue.Empty:
            pass
        self.start_pending()
        self.poll_id = self.window.after(60, self.poll)

    def apply(self):
        if self.last_rendered is None or self.closed:
            return
        self.apply_settings(self.last_rendered.mode, self.last_rendered.trim)
        self.close()

    def close(self):
        if self.closed:
            return
        self.closed = True
        for token in (self.poll_id, self.debounce_id):
            if token is not None:
                try:
                    self.window.after_cancel(token)
                except tk.TclError:
                    pass
        self.window.grab_release()
        self.window.destroy()
