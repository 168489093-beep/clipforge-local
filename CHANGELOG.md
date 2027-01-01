# Changelog

## 0.6.1 — 2027-01-01 (preview)

- Ask before reusing or clearing marker rows when changing recordings; cancelling preserves the original recording and marks. Automatically derived output folders follow a new recording; explicitly chosen folders remain unchanged.
- Test the output filesystem before encoding so unsupported hard-link finalization is reported early, with a bilingual local-drive workaround. Read-only preflight remains read-only and existing files are never overwritten.
- Regression coverage uses synthetic red/blue recordings, simulated unsupported filesystems, and a target created at the finalization boundary. No physical exFAT compatibility is claimed.

## 0.6.0 — 2026-12-31 (preview)

- Added selected-marker montage preflight/export in the desktop UI and `--montage` in the CLI.
- Chronologically joins two or more non-overlapping cuts into one MP4 while preserving the original audio unless muted. Intermediate parts remain temporary; existing outputs are never overwritten.
- Added regression coverage for selected rows, chronological ordering, overlap rejection, dry run, real FFmpeg concatenation, optional audio and no-overwrite.
- Motivated by a private real-game edit requiring two action windows in one continuous output; the resulting 15.4-second video was decoded and inspected locally.

## 0.5.0 — 2026-12-31 (preview)

- Added side-by-side original and export still-frame comparison with the real FFmpeg framing filter.
- Added start/marker/near-end controls and interval seeking plus adjustable even-pixel bottom trim with Apply/Close.
- Render previews in background workers; discard stale results and preserve the source.
- Added preview backend and native GUI regression tests.
- Motivated by actual Apple Silicon Mac testing of a privately supplied 45-second replay: 17 tests passed and two HD vertical clips exported successfully; source media is not published.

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
