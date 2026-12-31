# Changelog

## 0.4.0 — 2026-12-31 (preview)

- Added dependency diagnostics, launch scripts, and a bilingual quick-start guide.
- Added a generated silent demo and two timestamp markers; existing demo folders are never overwritten.
- Fixed CLI progress and diagnostic output on Windows legacy console encodings, retaining real Unicode paths on disk; added regression coverage.
- Added startup tests and extended CI configuration to macOS and Windows. Platform results must be verified before claiming support.
- Added a dedicated first-use feedback template.

## 0.3.0 — 2026-12-31

- Added blur-background framing to preserve game HUDs when exporting vertical clips.
- Added optional even-pixel bottom trim for baked-in replay controls, with preflight validation.
- Added settings to the desktop and CLI, new FFmpeg integration tests, and updated the GUI smoke test.
- Verified on a real 45-second, 4:3 replay recording supplied for private testing. Original footage is not included.
- Documented observed limitations of audio-only highlight suggestions and framing.

## 0.2.0 — 2026-12-31

- Added a bilingual Tkinter desktop workspace with file selection, editable markers, audio candidate scanning, CSV import/export, output settings and batch rendering.
- Kept media scan and export off the UI thread, with errors and progress messages.
- Added marker-backup and preflight tests; added graphical desktop smoke test.
- Added read-only GitHub Actions CI, issue templates and a documented release checklist.
- Real gameplay footage and macOS device validation remain pending.

## 0.1.0 — 2026-12-31

Initial local CLI:

- CSV timestamp markers with per-clip lead and trail durations.
- Optional audio-volume candidate markers.
- Batch MP4 export, vertical fit or center crop, and optional muted output.
- Dry run, validation, and safe no-overwrite behavior.
- Unit and FFmpeg integration tests.
