# Cleave

Takes a video of objects being laid out one at a time and outputs individual transparent-background PNGs of each object. General-purpose — not specific to any object type.

## Architecture

Monorepo with three active components:

- `backend/` — FastAPI app wrapping `src/`; run with `uvicorn main:app --reload` inside the backend venv
- `web/` — React + TypeScript frontend; run with `npm start`
- `src/` — shared Python module: `pause_detector.py`, `segmentor.py`, `pipeline.py`

Legacy components (still functional):
- `app.py` — Streamlit UI
- `main.py` — CLI entry point

## Setup

**Backend (primary):**
```bash
cd backend
source venv/bin/activate
uvicorn main:app --reload
```

- venv uses Python 3.14 via Homebrew (`/opt/homebrew/bin/python3`)
- Always activate the venv — `pip` and `python3` won't resolve otherwise
- Key dependencies: `fastapi`, `uvicorn`, `opencv-python`, `numpy`, `rembg[cpu]`, `Pillow`

**Frontend:**
```bash
cd web
npm start
```

**Legacy Streamlit:**
```bash
source venv/bin/activate
streamlit run app.py
```

## Web app flow

Upload → Review → Frames → Results → Fix (optional)

- **Review:** click frames to toggle selection; amber border = selected. "Missing items" shows inline video scrubber.
- **Frames:** download JPEGs or proceed to background removal.
- **Results:** transparent PNGs on checkerboard. Fix / Re-run / Download per item.
- **Fix:** Restore/Erase brush or freehand Trace mode. Undo (20 steps), zoom slider, edge smoothing.

## Pipeline

```
src/pause_detector.py  →  src/segmentor.py  →  session output
```

1. **pause_detector.py** — per-frame motion scores, finds low-motion segments, picks representative frame at 75% through each pause. Selects top N by pixel std deviation when `--count` is given.
2. **segmentor.py** — runs `rembg` (U2Net) on the frame, returns transparent RGBA PNG.
3. **pipeline.py** — orchestrates the above for the CLI path.

## Recording protocol

- Film one object at a time on a **clean, consistent background** (bed, floor, wall)
- Place object down, **pause clearly for 1+ seconds**, then remove it before the next
- Camera should be still during the pause

## Known issues

- First object occasionally missed or partially captured (camera still panning when pause is detected)
- `--count` is required for reliable results when video has false pauses; auto-selection by pixel std is imperfect on dark backgrounds
- Background removal uses `rembg` (U2Net) — works well on high-contrast backgrounds; upgrade path is SAM2 for more complex scenes

## Planned next steps

- React Native iOS app sharing the same FastAPI backend
- SAM2 as an alternative segmentation backend for complex scenes
