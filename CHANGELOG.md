# Changelog

## [Unreleased]

### Planned
- Three-tier correction flow for handling imperfect auto-detection:
  - Tier 1 (current): fully automatic pause detection and segmentation
  - Tier 2: present rejected candidate frames to the user for manual approval
  - Tier 3: interactive UI (web or tkinter) for manual frame scrubbing when candidates are insufficient

## [0.1.0] - 2026-03-26

### Added
- Initial pipeline: video → transparent PNG per clothing item
- `src/pause_detector.py` — motion-based pause detection using per-frame pixel diff; auto-calibrates threshold at 30th percentile of motion; representative frame selected at 75% through each pause so item is fully in frame
- `src/segmentor.py` — background removal using `rembg` (U2Net CPU), outputs RGBA PNG
- `src/pipeline.py` — orchestrates full run; clears and repopulates `data/output/<video_stem>/` on each run
- `main.py` — CLI entry point with `--video`, `--output`, `--count`, `--threshold`, `--min-pause`, and `--debug` flags
- `--count` flag: when more pauses are detected than expected, selects the N with highest pixel std deviation (most visual content)
- `--debug` flag: saves all candidate pause frames as JPEGs to `data/output/<stem>/debug/` without running rembg, for inspection
- `requirements.txt`, `.gitignore`, `CLAUDE.md`
