# Field test: vertical framing for a 4:3 game replay

Date: 2026-12-31. A user supplied a private gameplay recording for testing. No source video, screenshot, audio, username, or account information is included in this repository.

## Input and baseline

- Approximately 45 seconds, 960×720 (4:3), HEVC video with AAC audio.
- Linux, Python 3.12, FFmpeg 7.1. The test used the CLI; this is **not** a macOS desktop test.
- Audio peak scan suggested five candidate markers. Manual review retained two highlight windows of 9 and 11 seconds. A high audio level did not guarantee a highlight; at least one candidate was around the next round.

## Observed behavior

| Mode | Measured output | Observations |
| --- | --- | --- |
| v0.2 fit | 1080×1920 H.264/AAC, 9s and 11s | Full frame and HUD visible, but large black margins. |
| v0.2 crop | 1080×1920 H.264/AAC, 9s and 11s | Vertical frame fully occupied, but lateral game HUD information was cropped. |
| v0.3 blur with bottom trim | 1080×1920 H.264/AAC, 9s and 11s | Full foreground width with blurred background, optional trim reduced the baked-in replay control bar. |

The trim value is input-specific; a preview should confirm that the interface strip is removed without cutting the actual gameplay overlay. A later replay or different recording resolution may require a different value or zero. No game awareness, automatic kill-detection accuracy, user-adoption metrics or benchmark claims are made.

## Regression coverage

A synthetic FFmpeg test verifies blur rendering, optional trim, audio retention, correct dimensions and duration, and rejection of negative, odd, or excessive trims before writing output. The desktop smoke test uses the new blur and trim controls. Source footage remains unchanged and no public footage is redistributed.
