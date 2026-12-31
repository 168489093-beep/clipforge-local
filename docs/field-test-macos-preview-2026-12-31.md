# Native macOS replay field test — 2026-12-31

A real privately supplied 44.967-second 960×720 HEVC/AAC game replay was tested on the project maintainer's Apple Silicon Mac, with Python 3.12.16, Tk 8.6 and FFmpeg 9.1. No original source media, screenshots, player identifiers, local paths or file hashes are included in this repository.

## v0.4 findings

- Native dependency check and all 17 tests passed.
- The desktop audio scan suggested five moments. Two manually reviewed windows (9 and 11 seconds) were exported as 1080×1920 H.264/AAC clips in approximately 4.6 seconds.
- The tool displayed timecodes but no frame comparison, so setting a replay-bar trim of 62 input pixels required external inspection and a trial export. Audio candidates are not game-aware detections.

## v0.5 field test

- All 21 native tests passed, including the preview window test.
- Selected a marker, opened the read-only visual preview and jumped to the start, highlight and near-end of the interval.
- Adjusted bottom trim from 0 to 62 pixels and applied the preview settings to the batch. Frame update measurements on this particular recording were 0.45–0.53 seconds, including the GUI debounce and worker update. This is one observed test, not a general performance benchmark.
- The two real 9- and 11-second 1080×1920 H.264/AAC clips were exported again (about 4.6 seconds total); both decoded successfully. Source bytes were unchanged.
- The preview is a still-frame approximation, not video playback. The audio candidate scan still requires manual review; source rotation/SAR and unusual media can require separate validation.

No user-adoption claim is made from a single maintainer-side test. Reproducible bug reports from other editors are welcome.
