# Roadmap

ClipForge Local is an early-stage offline editing tool. The following are proposals, **not promised features or evidence of user adoption**.

## Current v0.6 preview
- Local desktop UI and CLI
- CSV marker-based cuts and audio peak candidates
- Batch crop/fit/blur exports, optional bottom trim/mute, source preservation
- Automated test suite and issue reporting
- Runtime diagnostics, launch scripts and generated demo for first-time users
- Still-frame comparison, marker interval seeking and interactive bottom trim
- Chronological montage export from selected markers with overlap prevention

## Validate next
- Review cross-platform CI and test more devices, especially Windows; a native Apple Silicon Mac and the v0.3 Linux CLI have handled a private real replay.
- Collect more reproducible feedback on marker accuracy, UI clarity, and export framing. Do not upload private footage as an issue.
- Check large/long files and multiple audio tracks; improve only where tests or user feedback identify need.

## Possible next additions (subject to feedback)
- Optional playback or a filmstrip for multi-frame highlight review.
- Import game recording event markers.
- Presets for multiple aspect ratios and editor-friendly export.

A useful release fixes a real problem and has a test, documented behavior, and honest limitations. No release cadence or contributor count is guaranteed.
