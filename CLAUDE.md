# closet-video-segmentor

Takes a video of clothing items being laid out one at a time and outputs individual transparent-background PNGs of each item.

## Setup

```bash
source venv/bin/activate
python main.py --video data/raw/<file>.MOV --count <N>
```

- `venv/` uses Python 3.14 installed via Homebrew (`/opt/homebrew/bin/python3`)
- Always activate the venv before running — `pip` and `python3` won't resolve otherwise
- Dependencies: `opencv-python`, `numpy`, `rembg[cpu]`, `Pillow`

## Usage

```bash
python main.py --video data/raw/clothes_test_02.MOV --count 6
python main.py --video data/raw/clothes_test_02.MOV --count 6 --debug   # inspect candidate frames
python main.py --video data/raw/clothes_test_02.MOV --count 6 --min-pause 1.5
python main.py --video data/raw/clothes_test_02.MOV --threshold 8.0     # manual motion threshold
```

Output is saved to `data/output/<video_stem>/` and cleared on each run.

## Pipeline

```
src/pause_detector.py  →  src/segmentor.py  →  data/output/<stem>/
```

1. **pause_detector.py** — analyzes per-frame motion scores, finds low-motion segments (pauses), picks a representative frame at 75% through each pause (so item is fully laid down). If `--count` is given, selects the N pauses with highest pixel std deviation (most visual content = clothing).
2. **segmentor.py** — runs `rembg` on the full pause frame to remove background, returns transparent RGBA PNG.
3. **pipeline.py** — orchestrates the above. `--debug` mode saves all candidate frames as JPEGs to `data/output/<stem>/debug/` without running rembg.

## Recording protocol

- Film one item at a time on a **clean, consistent background** (bed, floor, wall)
- Lay item down, **pause clearly for 1+ seconds**, then pick it up before the next item
- Camera should be still during the pause
- First item in frame is sometimes partially captured if the camera is still panning — known issue, deferred to a future manual correction feature

## Known issues

- First item occasionally missed or partially captured (camera still panning when pause is detected)
- `--count` flag is required for reliable results when video has false pauses; auto-selection by pixel std is imperfect on dark backgrounds
- Background removal uses `rembg` (U2Net) — works well on high-contrast backgrounds; upgrade path is SAM2 for more complex scenes

## Planned: three-tier correction flow

The goal is to handle bad auto-detection gracefully rather than failing silently:

**Tier 1 — Auto** (current)
Detect pauses → select best frames → run rembg. No user input.

**Tier 2 — Candidate review**
If the user isn't satisfied with Tier 1 results, present all other detected candidate frames that weren't selected. User approves or rejects each one. Maps onto the existing `--debug` mode as a foundation.

**Tier 3 — Manual scrubbing**
If candidates don't cover all items, open an interactive UI (web or tkinter) where the user can scrub through the video timeline, pause on any frame, and manually select it for segmentation.

Each tier only activates if the previous one fails — the happy path remains fully automatic.
