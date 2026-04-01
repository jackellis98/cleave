# Cleave

Takes a video of objects being laid out one at a time and outputs individual transparent-background PNGs of each object. General-purpose — not specific to any object type.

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
python main.py --video data/raw/my_video.MOV --count 6
python main.py --video data/raw/my_video.MOV --count 6 --interactive   # Tier 2+3 correction flow
python main.py --video data/raw/my_video.MOV --count 6 --debug         # inspect candidate frames
python main.py --video data/raw/my_video.MOV --count 6 --min-pause 1.5
python main.py --video data/raw/my_video.MOV --threshold 8.0           # manual motion threshold
```

Output is saved to `data/output/<video_stem>/` and cleared on each run.

## Pipeline

```
src/pause_detector.py  →  src/segmentor.py  →  data/output/<stem>/
```

1. **pause_detector.py** — analyzes per-frame motion scores, finds low-motion segments (pauses), picks a representative frame at 75% through each pause. If `--count` is given, selects the N pauses with highest pixel std deviation (most visual content).
2. **segmentor.py** — runs `rembg` on the full pause frame to remove background, returns transparent RGBA PNG.
3. **pipeline.py** — orchestrates the above. `--debug` mode saves all candidate frames as JPEGs to `data/output/<stem>/debug/` without running rembg.

## Recording protocol

- Film one object at a time on a **clean, consistent background** (bed, floor, wall)
- Place object down, **pause clearly for 1+ seconds**, then remove it before the next
- Camera should be still during the pause
- First object in frame is sometimes partially captured if the camera is still panning — known issue, deferred to a future manual correction feature

## Known issues

- First object occasionally missed or partially captured (camera still panning when pause is detected)
- `--count` flag is required for reliable results when video has false pauses; auto-selection by pixel std is imperfect on dark backgrounds
- Background removal uses `rembg` (U2Net) — works well on high-contrast backgrounds; upgrade path is SAM2 for more complex scenes

## Correction flow

The Streamlit app (`app.py`) is the primary interface and walks through all tiers. The CLI `--interactive` flag covers the same flow in the terminal.

**Tier 1 — Auto**
Detect pauses → select best frames → run rembg. No user input.

**Tier 2 — Candidate review** (built)
Review auto-detected frames, untick wrong ones, tick missed candidates.

**Tier 3 — Manual frame selection** (built)
Scrub the video with a time slider, preview a frame, and add it to the queue.

**Tier 4 — Planned**
Full video scrubbing UI in the React web app.

## Planned next steps

- **Framework:** React (web) + React Native (iOS) + FastAPI (Python backend)
- FastAPI wraps `src/` as API endpoints
- React frontend replaces the Streamlit app with full canvas control (tint/untint brush, click-to-select frames, proper video scrubbing)
- React Native for iOS, sharing API and business logic with the web app
