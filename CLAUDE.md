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

**Streamlit app (preferred):**
```bash
streamlit run app.py
```

**CLI:**
```bash
python main.py --video data/raw/clothes_test_02.MOV --count 6
python main.py --video data/raw/clothes_test_02.MOV --count 6 --interactive   # Tier 2+3 correction flow
python main.py --video data/raw/clothes_test_02.MOV --count 6 --debug         # inspect candidate frames
python main.py --video data/raw/clothes_test_02.MOV --count 6 --min-pause 1.5
python main.py --video data/raw/clothes_test_02.MOV --threshold 8.0           # manual motion threshold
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

## Correction flow

The Streamlit app (`app.py`) is the primary interface and walks through all tiers. The CLI `--interactive` flag covers the same flow in the terminal. Each tier only triggers if the previous one wasn't sufficient.

**Tier 1 — Auto**
Detect pauses → select best frames → run rembg. No user input.

**Tier 2 — Candidate review** (built)
Saves auto-selected frames as JPEGs to `data/output/<stem>/review/`. User confirms whether detection was correct; if not, selects which auto-picks to keep and which rejected candidates to add.

**Tier 3 — Manual timestamp entry** (built)
If candidates still don't cover all items, prompts for timestamps (e.g. `0:42`). Extracts and previews that frame as a JPEG; user confirms before it's added to the segmentation queue.

**Tier 4 — Planned**
Interactive UI (web or tkinter) for scrubbing the video timeline visually, for cases where the user doesn't know the timestamp of a missed item.

## Planned: background removal correction

After segmentation, prompt the user whether the transparent background looks correct. If not, allow interactive mask editing. Two options under consideration — need to choose one:

- **Option A — Web UI (Flask + canvas):** serve a local page with the PNG on an HTML canvas; eraser and paint brush to fix the mask, save button. Likely shares infrastructure with the Tier 4 video scrubber.
- **Option B — Tkinter canvas:** same concept as a native desktop window. More native-feeling but lower-level primitives mean more code for the same result.

Option A is likely the better fit given the Tier 4 video scrubber will probably also be web-based.
