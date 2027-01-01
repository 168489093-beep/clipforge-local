#!/usr/bin/env python3
"""Desktop UI for ClipForge Local. No network access or API required."""
from __future__ import annotations

import csv
import queue
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import clipforge as core
from clipforge_preview import FramePreview


def parse_marker(values: tuple[str, str, str, str]) -> core.Marker:
    t, label, before, after = values
    b, a = core.timestamp(before or "5"), core.timestamp(after or "10")
    if b + a <= 0:
        raise core.ClipError("前后时长合计必须大于零 / Clip length must be positive.")
    return core.Marker(core.timestamp(t), label.strip(), b, a)


def csv_values(marker: core.Marker) -> tuple[str, str, str, str]:
    return tuple(map(str, (marker.time, marker.label, marker.before, marker.after)))


def save_markers(path: Path, markers: list[core.Marker]):
    """Create a new CSV backup without destroying an existing file."""
    if not markers:
        raise core.ClipError("No markers to save.")
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time", "label", "before", "after"])
        writer.writerows(csv_values(m) for m in markers)


def build_jobs(source: Path, out: Path, markers: list[core.Marker]):
    """Validate every selection before encoding and refuse existing outputs."""
    if not markers:
        raise core.ClipError("请添加高光点 / Add a highlight marker first.")
    duration, _ = core.probe(source)
    jobs = []
    for n, marker in enumerate(markers, 1):
        a, b = core.interval(marker, duration)
        dest = out / f"{n:03d}-{core.safe_label(marker.label)}.mp4"
        if dest.exists():
            raise core.ClipError(f"File already exists; select a new output folder: {dest}")
        jobs.append((a, b, dest))
    return jobs


class ClipForgeApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title(f"ClipForge Local {core.VERSION}")
        root.geometry("1090x790")
        root.minsize(840, 660)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.events = queue.Queue()
        self.busy = False
        self.buttons = []
        self.entries = []
        self.source = tk.StringVar()
        self.out = tk.StringVar()
        self._active_source: Path | None = None
        self._auto_output: str | None = None
        self.mode = tk.StringVar(value="blur")
        self.trim_bottom = tk.StringVar(value="0")
        self.size = tk.StringVar(value="1080x1920")
        self.mute = tk.BooleanVar(value=False)
        self.quality = tk.StringVar(value="20")
        self.count = tk.StringVar(value="8")
        self.spacing = tk.StringVar(value="12")
        self.time = tk.StringVar(value="00:12.5")
        self.label = tk.StringVar(value="highlight")
        self.before = tk.StringVar(value="5")
        self.after = tk.StringVar(value="10")
        self.status = tk.StringVar(value="就绪 · Ready")
        self.setup()
        root.after(100, self.poll)

    def button(self, parent, text, command, **grid):
        btn = ttk.Button(parent, text=text, command=command)
        btn.grid(**grid)
        self.buttons.append(btn)
        return btn

    def entry(self, parent, var, **grid):
        field = ttk.Entry(parent, textvariable=var)
        field.grid(**grid)
        self.entries.append((field, "normal"))
        return field

    def combo(self, parent, var, values, **grid):
        widget = ttk.Combobox(parent, textvariable=var, values=values, state="readonly", width=14)
        widget.grid(**grid)
        self.entries.append((widget, "readonly"))
        return widget

    def setup(self):
        root = self.root
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        style = ttk.Style(root)
        style.configure("Title.TLabel", font=("TkDefaultFont", 18, "bold"))
        style.configure("Hint.TLabel", foreground="#536275")
        body = ttk.Frame(root, padding=18)
        body.grid(sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(4, weight=1)
        body.rowconfigure(7, weight=1)
        ttk.Label(body, text="ClipForge Local", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(body, text="离线游戏高光剪辑工作台 / Local highlight cutter · No uploads · No API",
                  style="Hint.TLabel").grid(row=1, column=0, sticky="w", pady=(3, 12))
        files = ttk.LabelFrame(body, text="01   素材与输出 / Files", padding=12)
        files.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        files.columnconfigure(1, weight=1)
        ttk.Label(files, text="视频 / Video").grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.entry(files, self.source, row=0, column=1, sticky="ew")
        self.button(files, "选择视频 / Browse", self.pick_video, row=0, column=2, padx=(8, 0))
        ttk.Label(files, text="输出 / Output").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.entry(files, self.out, row=1, column=1, sticky="ew", pady=(8, 0))
        self.button(files, "选择目录 / Folder", self.pick_folder, row=1, column=2, padx=(8, 0), pady=(8, 0))
        tools = ttk.Frame(body)
        tools.grid(row=3, column=0, sticky="ew", pady=(0, 5))
        self.button(tools, "导入 CSV / Import", self.import_csv, row=0, column=0)
        self.button(tools, "保存 CSV / Save", self.export_csv, row=0, column=1, padx=4)
        self.button(tools, "音量扫描 / Scan", self.scan, row=0, column=2, padx=(8, 4))
        ttk.Label(tools, text="候选数").grid(row=0, column=3, padx=(6, 2))
        item = self.entry(tools, self.count, row=0, column=4)
        item.configure(width=5)
        ttk.Label(tools, text="间隔秒").grid(row=0, column=5, padx=(8, 2))
        item = self.entry(tools, self.spacing, row=0, column=6)
        item.configure(width=5)
        self.button(tools, "画面预览 / Preview", self.open_preview, row=0, column=7, padx=(12, 0))
        markerbox = ttk.LabelFrame(body, text="02   高光标记 / Review markers before rendering", padding=8)
        markerbox.grid(row=4, column=0, sticky="nsew")
        markerbox.columnconfigure(0, weight=1)
        markerbox.rowconfigure(0, weight=1)
        columns = ("time", "label", "before", "after")
        self.table = ttk.Treeview(markerbox, columns=columns, show="headings", selectmode="extended", height=7)
        for name, title, width in zip(columns, ("时间点 / Time", "名称 / Label", "前 / Before (s)", "后 / After (s)"), (120, 300, 120, 120)):
            self.table.heading(name, text=title)
            self.table.column(name, width=width, anchor="w")
        self.table.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(markerbox, orient="vertical", command=self.table.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.bind("<<TreeviewSelect>>", self.selected)
        form = ttk.Frame(body)
        form.grid(row=5, column=0, sticky="ew", pady=8)
        for col, (title, var, width) in enumerate([
            ("时间点", self.time, 13), ("名称", self.label, 18),
            ("前秒", self.before, 7), ("后秒", self.after, 7)
        ]):
            ttk.Label(form, text=title).grid(row=0, column=2*col, padx=(0 if col == 0 else 8, 3))
            e = self.entry(form, var, row=0, column=2*col+1)
            e.configure(width=width)
        self.button(form, "添加", self.add, row=0, column=8, padx=(10, 2))
        self.button(form, "更新", self.update_marker, row=0, column=9, padx=2)
        self.button(form, "删除选中", self.remove, row=0, column=10, padx=2)
        render = ttk.LabelFrame(body, text="03   导出设置 / Export", padding=10)
        render.grid(row=6, column=0, sticky="ew")
        ttk.Label(render, text="尺寸").grid(row=0, column=0)
        self.combo(render, self.size, ["1080x1920", "720x1280", "1920x1080", "1080x1080"], row=0, column=1, padx=5)
        ttk.Label(render, text="画面").grid(row=0, column=2, padx=(8, 0))
        self.combo(render, self.mode, ["fit", "crop", "blur"], row=0, column=3, padx=5)
        ttk.Label(render, text="CRF").grid(row=0, column=4, padx=(8, 0))
        field = self.entry(render, self.quality, row=0, column=5)
        field.configure(width=4)
        chk = ttk.Checkbutton(render, text="静音 / Mute", variable=self.mute)
        chk.grid(row=0, column=6, padx=8)
        self.entries.append((chk, "normal"))
        self.button(render, "预检查 / Check", lambda: self.start_render(True), row=0, column=7, padx=4)
        self.button(render, "批量导出 / Export", lambda: self.start_render(False), row=0, column=8, padx=4)
        ttk.Label(render, text="底部裁除 / Trim px").grid(row=1, column=0, columnspan=2, sticky="w", pady=(7, 0))
        trimfield = self.entry(render, self.trim_bottom, row=1, column=2, sticky="w", pady=(7, 0))
        trimfield.configure(width=5)
        ttk.Label(render, text="可选：去除回放控制条（偶数像素）；0 不裁 / Remove replay bar if needed.",
                  style="Hint.TLabel").grid(row=1, column=3, columnspan=6, sticky="w", pady=(7, 0))
        ttk.Label(render, text="fit 保留全画面（黑边）；crop 居中裁切；blur 保留画面并模糊填充背景。",
                  style="Hint.TLabel").grid(row=2, column=0, columnspan=9, sticky="w", pady=(7, 0))
        ttk.Label(render, text="选中至少两行，合并为一个视频 / Select 2+ rows to join.",
                  style="Hint.TLabel").grid(row=3, column=0, columnspan=6, sticky="w", pady=(8, 0))
        self.button(render, "集锦预检查", lambda: self.start_montage(True), row=3, column=6, padx=4, pady=(6, 0))
        self.button(render, "合并选中 / Montage", lambda: self.start_montage(False), row=3, column=7,
                    columnspan=2, padx=4, pady=(6, 0))
        self.log = tk.Text(body, height=6, wrap="word", state="disabled", font=("TkFixedFont", 10))
        self.log.grid(row=7, column=0, sticky="nsew", pady=(8, 4))
        footer = ttk.Frame(body)
        footer.grid(row=8, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        ttk.Label(footer, textvariable=self.status).grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=170)
        self.progress.grid(row=0, column=1, sticky="e")
        self.write("选择素材，添加时间点或扫描音量候选，然后预检查 / Choose source, review markers, then check.")

    def write(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", str(text) + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def pick_video(self):
        path = filedialog.askopenfilename(filetypes=[("Video", "*.mp4 *.mov *.mkv *.webm *.avi"), ("All files", "*")])
        if path:
            try:
                self.accept_source(Path(path))
            except (OSError, core.ClipError) as exc:
                self.error(exc)

    def accept_source(self, path: Path) -> bool:
        """Bind reviewed marker rows to a recording, with explicit reuse on change."""
        path = path.expanduser().resolve()
        if not path.is_file():
            raise core.ClipError("请选择有效视频 / Choose a readable video file.")
        previous = self._active_source
        if previous == path:
            self.source.set(str(path))
            return True
        rows = self.table.get_children()
        if previous is not None and rows:
            keep = messagebox.askyesnocancel(
                "切换素材 / Change recording",
                "当前标记属于上一段素材。是否将这些标记用于新素材？\n"
                "是：保留；否：清空；取消：不切换。\n\n"
                "Keep existing markers for the new recording?\n"
                "Yes: keep; No: clear; Cancel: keep the previous recording.",
                parent=self.root,
            )
            if keep is None:
                self.source.set(str(previous))
                return False
            if not keep:
                self.table.delete(*rows)
        old_out = self.out.get().strip()
        if not old_out or old_out == self._auto_output:
            self._auto_output = str(path.parent / "clipforge-output")
            self.out.set(self._auto_output)
        else:
            self._auto_output = None
        self._active_source = path
        self.source.set(str(path))
        return True

    def pick_folder(self):
        path = filedialog.askdirectory()
        if path:
            self._auto_output = None
            self.out.set(path)

    def values(self):
        return self.time.get(), self.label.get(), self.before.get(), self.after.get()

    def markers(self):
        return [parse_marker(tuple(self.table.item(i, "values"))) for i in self.table.get_children()]

    def selected(self, _event=None):
        rows = self.table.selection()
        if len(rows) == 1:
            for var, value in zip((self.time, self.label, self.before, self.after), self.table.item(rows[0], "values")):
                var.set(value)

    def add(self):
        try:
            if self.source.get().strip():
                self.source_path()
            self.table.insert("", "end", values=csv_values(parse_marker(self.values())))
        except (ValueError, core.ClipError) as exc:
            self.error(exc)

    def update_marker(self):
        try:
            if self.source.get().strip():
                self.source_path()
            rows = self.table.selection()
            if len(rows) != 1:
                self.error("请选择一行 / Select exactly one marker.")
                return
            self.table.item(rows[0], values=csv_values(parse_marker(self.values())))
        except (ValueError, core.ClipError) as exc:
            self.error(exc)

    def remove(self):
        rows = self.table.selection()
        if rows and messagebox.askyesno("删除标记", f"Remove {len(rows)} selected marker(s)?", parent=self.root):
            self.table.delete(*rows)

    def import_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            candidates = core.read_markers(Path(path), 5, 10)
            if self.source.get().strip():
                self.source_path()
            if self.table.get_children() and not messagebox.askyesno("替换标记", "Import will replace current markers. Continue?", parent=self.root):
                return
            self.table.delete(*self.table.get_children())
            for marker in candidates:
                self.table.insert("", "end", values=csv_values(marker))
            self.write(f"Imported {len(candidates)} markers.")
        except (OSError, ValueError, csv.Error, core.ClipError) as exc:
            self.error(exc)

    def export_csv(self):
        name = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="markers.csv")
        if name:
            try:
                save_markers(Path(name), self.markers())
                self.write(f"Saved {name}")
            except (OSError, ValueError, core.ClipError) as exc:
                self.error(exc)

    def source_path(self):
        raw = self.source.get().strip()
        if not raw or not Path(raw).expanduser().is_file():
            raise core.ClipError("请选择有效视频 / Choose a readable video file.")
        if not self.accept_source(Path(raw)):
            raise core.ClipError("已取消切换素材 / Recording change cancelled.")
        return self._active_source

    def scan(self):
        try:
            path = self.source_path()
            count, spacing = int(self.count.get()), core.timestamp(self.spacing.get())
            if not 1 <= count <= 100 or spacing < 1:
                raise core.ClipError("Candidates: 1–100; spacing ≥ 1s.")
        except (ValueError, core.ClipError) as exc:
            self.error(exc)
            return
        def work():
            candidates = core.audio_candidates(path, count, spacing)
            markers = [core.Marker(t, f"audio-candidate-{i:02d}", 5, 10) for i, (t, _) in enumerate(candidates, 1)]
            self.events.put(("markers", markers))
        self.run("扫描音量 / Scanning audio…", work)

    def open_preview(self):
        try:
            path = self.source_path()
            selected = self.table.selection()
            if len(selected) > 1:
                raise core.ClipError("请选择一个高光点 / Select a single marker to preview.")
            marker = parse_marker(tuple(self.table.item(selected[0], "values"))) if selected else parse_marker(self.values())
            trim = int(self.trim_bottom.get())
            if trim < 0 or trim % 2:
                raise core.ClipError("Bottom trim must be a nonnegative even number of pixels.")
            size = core.output_size(self.size.get())
        except (ValueError, core.ClipError) as exc:
            self.error(exc)
            return None
        def apply_settings(mode, trim):
            self.mode.set(mode)
            self.trim_bottom.set(str(trim))
            self.write(f"预览设置已应用 / Applied preview settings: {mode}, trim {trim}px.")
        return FramePreview(self.root, path, marker, self.mode.get(), size, trim, apply_settings)

    def start_render(self, dry_run):
        try:
            path = self.source_path()
            raw = self.out.get().strip()
            if not raw:
                raise core.ClipError("请选择输出目录 / Choose an output folder.")
            out = Path(raw).expanduser()
            mode, size, mute = self.mode.get(), core.output_size(self.size.get()), self.mute.get()
            crf, markers = int(self.quality.get()), self.markers()
            trim_bottom = int(self.trim_bottom.get())
            if trim_bottom < 0 or trim_bottom % 2:
                raise core.ClipError("Bottom trim must be a nonnegative even number of pixels.")
            if not 0 <= crf <= 51:
                raise core.ClipError("CRF must be 0–51.")
        except (ValueError, core.ClipError) as exc:
            self.error(exc)
            return
        def work():
            core.validate_trim(path, trim_bottom)
            jobs = build_jobs(path, out, markers)
            for n, (start, end, dest) in enumerate(jobs, 1):
                self.events.put(("log", f"[{n}/{len(jobs)}] {start:.3f}–{end:.3f}s → {dest.name}"))
                if not dry_run:
                    core.render_one(path, dest, start, end, mode, size, crf, mute, trim_bottom)
            self.events.put(("log", "预检查完成 / Preflight passed." if dry_run else f"导出完成 / Exported {len(jobs)} clips to {out}"))
        self.run("预检查 / Checking…" if dry_run else "导出视频 / Exporting…", work)

    def start_montage(self, dry_run):
        try:
            path = self.source_path()
            raw = self.out.get().strip()
            if not raw:
                raise core.ClipError("请选择输出目录 / Choose an output folder.")
            selected = self.table.selection()
            if len(selected) < 2:
                raise core.ClipError("请选中至少两行高光 / Select at least two marker rows for a montage.")
            markers = [parse_marker(tuple(self.table.item(row, "values"))) for row in selected]
            mode, size = self.mode.get(), core.output_size(self.size.get())
            trim, crf, mute = int(self.trim_bottom.get()), int(self.quality.get()), self.mute.get()
            if trim < 0 or trim % 2:
                raise core.ClipError("Bottom trim must be a nonnegative even number of pixels.")
            if not 0 <= crf <= 51:
                raise core.ClipError("CRF must be 0–51.")
            target = Path(raw).expanduser() / "montage.mp4"
        except (ValueError, core.ClipError) as exc:
            self.error(exc)
            return
        def work():
            duration, _ = core.probe(path)
            core.validate_trim(path, trim)
            windows = core.montage_windows(markers, duration)
            if target.exists():
                raise core.ClipError(f"Refusing to overwrite {target}; choose a new output directory.")
            for n, (start, end) in enumerate(windows, 1):
                self.events.put(("log", f"[{n}/{len(windows)}] {start:.3f}–{end:.3f}s"))
            length = sum(end-start for start,end in windows)
            self.events.put(("log", f"集锦 / Montage: {len(windows)} cuts, {length:.3f}s → {target.name}"))
            if not dry_run:
                core.render_montage(path, target, windows, mode, size, crf, mute, trim)
            self.events.put(("log", "集锦预检查完成 / Montage preflight passed." if dry_run
                             else f"集锦导出完成 / Montage exported: {target}"))
        self.run("集锦预检查 / Checking montage…" if dry_run else "合并选中 / Joining…", work)

    def run(self, description, work):
        if self.busy:
            return
        self.busy = True
        self.status.set(description)
        for btn in self.buttons:
            btn.configure(state="disabled")
        for widget, _ in self.entries:
            widget.configure(state="disabled")
        self.progress.start(12)
        def worker():
            try:
                work()
            except Exception as exc:
                self.events.put(("error", str(exc)))
            finally:
                self.events.put(("done", None))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "log":
                    self.write(value)
                elif kind == "markers":
                    for marker in value:
                        self.table.insert("", "end", values=csv_values(marker))
                    self.write(f"Added {len(value)} audio candidates; existing markers kept. Review before export.")
                elif kind == "error":
                    self.error(value)
                elif kind == "done":
                    self.busy = False
                    for btn in self.buttons:
                        btn.configure(state="normal")
                    for widget, state in self.entries:
                        widget.configure(state=state)
                    self.progress.stop()
                    self.status.set("就绪 · Ready")
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def error(self, problem):
        self.write(f"Error: {problem}")
        messagebox.showerror("ClipForge", str(problem), parent=self.root)

    def close(self):
        if self.busy:
            messagebox.showinfo("ClipForge", "An operation is running. Please wait for it to finish.", parent=self.root)
            return
        if self.table.get_children() and not messagebox.askyesno("退出 / Exit", "Remember to save your markers as CSV. Close the app?", parent=self.root):
            return
        self.root.destroy()


def main():
    root = tk.Tk()
    ClipForgeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
