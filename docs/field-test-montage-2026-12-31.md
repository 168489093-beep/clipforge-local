# Field edit: one continuous highlight montage — 2026-12-31

A previously authorized private 44.967-second 4:3 gameplay replay was used again to improve the actual editing workflow. No source footage, screenshots, player identifiers, paths or file hashes are published.

## Reproduction on v0.5

A human-reviewed edit chose two non-overlapping action windows, approximately 6.9s and 8.5s, and omitted the waiting time between them. The v0.5 export created two independent MP4 clips; creating one complete highlight required another editor or a separate FFmpeg concatenation step.

## v0.6 result

The built-in montage function preflighted the windows, rendered the two clips with consistent settings, joined them in chronological order, and atomically finalized one MP4. The resulting video stream was 15.400s, with original AAC audio and 1080×1920 H.264 video. The file decoded successfully; frames before/after the join and near the end were inspected. Source bytes remained unchanged. Intermediate clips were not left in the output directory.

Regression tests exercise ordered non-overlapping intervals, selected rows, preservation of unselected markers, dry run, actual encoding and concatenation, mute, and refusing to overwrite existing output. This is one real editing workflow, not a claim of broader user adoption.
