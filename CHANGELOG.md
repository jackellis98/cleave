# Changelog

## [0.7.0] - 2026-03-31

### Added
- Edge smoothing slider (0–20px, default 3) in the Fix step. Applies a Gaussian blur to the mask before saving, feathering edges so the item blends naturally against any background. Set to 0 for a hard edge.

### Fixed
- Mask upscaling changed from nearest-neighbour to bilinear, reducing blockiness at edges when the canvas mask is scaled back to original image resolution.
- Brush mode canvas now shows the original image as the background instead of a plain B&W mask: kept areas display the full original frame, removed areas display the original frame at 20% brightness. This makes it easier to see object edges and know where to paint.
- Brush mode in the Fix step now correctly composites strokes onto the existing mask. Previously, `image_data` (which only contains drawn strokes) was used directly, discarding the original mask entirely. Fix: undrawn pixels (alpha=0 in `image_data`) now retain their existing mask value; only painted pixels are updated.
- Trace mode in the Fix step now correctly applies the mask. Root cause: `streamlit-drawable-canvas` commits polygon objects to Fabric.js AFTER the `dblclick` event fires, so both `image_data` and `json_data` are always empty from Python's side. Fix: switched Trace mode from `drawing_mode="polygon"` to `drawing_mode="freedraw"` (which correctly reports `image_data` on every mouse-up stroke). The drawn outline is processed with a flood-fill from the image corners to find the exterior, and the interior becomes the kept mask region. Small gaps in the freehand trace are closed with a morphological dilation before filling.

## [0.6.0] - 2026-03-30

### Changed
- Tier 3 frame selection now uses a time slider + "Preview frame" button instead of typing a timestamp: play the video, pause on the target frame, drag the slider to match, click preview, then add or discard

## [0.5.0] - 2026-03-30

### Added
- Video player embedded in Tier 3 timestamp step so the user can scrub to find missed items without leaving the app
- Video player available as a collapsible expander in Tier 2 review step for reference

## [0.4.0] - 2026-03-30

### Added
- Streamlit app (`app.py`): browser-based UI that replaces the `--interactive` CLI flow; walks through Tier 1 auto-detection, Tier 2 frame review with image grid and checkboxes, Tier 3 timestamp entry with frame preview, background removal with progress bar, and a results page with per-item download buttons
- `streamlit` added to `requirements.txt`

## [0.3.0] - 2026-03-28

### Added
- Tier 3 manual timestamp entry (within `--interactive`): if candidates still don't cover all items, prompts for timestamps (e.g. `0:42` or `83.5`), extracts and saves a preview JPEG, and adds confirmed frames to the segmentation queue

## [0.2.0] - 2026-03-28

### Added
- `--interactive` flag (Tier 2 correction flow): after auto-detection, saves candidate frames as JPEGs to `data/output/<stem>/review/`, prompts whether results are correct, and if not lets you specify which auto-selected frames to keep and which unselected candidates to add — then runs rembg on the final confirmed set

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
