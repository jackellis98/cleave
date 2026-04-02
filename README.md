# Cleave

Extract objects from video, one frame at a time. Film your objects being laid out one by one, and Cleave produces individual transparent-background PNGs — one per object.

## How it works

Cleave analyzes the video for pause moments — when the camera is still and an object is fully in frame — then uses [rembg](https://github.com/danielgatis/rembg) to remove the background from each captured frame, producing a clean transparent PNG per object.

## Quick start (web app)

The web app is the primary interface. It requires two processes running simultaneously: the FastAPI backend and the React frontend.

### Prerequisites

- Python 3.9+ (3.14 recommended, via Homebrew)
- Node.js 18+

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

The API runs at `http://localhost:8000`.

### Frontend

```bash
cd web
npm install
npm start
```

The app opens at `http://localhost:3000`.

### Workflow

1. **Upload** — drop in a video and enter the number of objects
2. **Review** — Cleave auto-selects the best frames; click to toggle which to keep. Use "Missing items" to scrub the video and manually capture any frames that were missed.
3. **Frames** — preview confirmed frames, download as JPEGs, or proceed to background removal
4. **Results** — download transparent PNGs individually or as a zip. Use **Fix** to manually edit a mask or **Re-run** to redo background removal on a single item.

### Fix page

The Fix page has three editing modes:

| Mode | What it does |
|------|-------------|
| Restore | Brush that paints pixels back into the foreground |
| Erase | Brush that removes pixels from the foreground |
| Trace | Draw a freehand outline; the interior becomes the new mask |

Bright areas are kept; dark areas (20% brightness) are removed. Adjust edge smoothing before applying to feather the mask edges.

## Recording tips

- Use a **clean, consistent background** — a plain bed, floor, or wall
- Place one object at a time, **pause clearly for 1+ seconds**, then remove it before placing the next
- Keep the camera still during each pause
- Good lighting and high contrast against the background improve segmentation quality

## Project structure

```
cleave/
├── backend/
│   ├── main.py           # FastAPI app — all API endpoints
│   └── requirements.txt  # Python dependencies (fastapi, uvicorn, rembg, opencv, etc.)
├── web/
│   ├── src/
│   │   ├── api/client.ts  # API URL helpers and typed fetch functions
│   │   ├── pages/
│   │   │   ├── Upload.tsx
│   │   │   ├── Review.tsx
│   │   │   ├── Frames.tsx
│   │   │   ├── Results.tsx
│   │   │   └── Fix.tsx
│   │   ├── App.tsx
│   │   └── App.css
│   └── package.json
├── src/
│   ├── pause_detector.py  # Motion analysis and pause detection
│   ├── segmentor.py       # Background removal via rembg
│   └── pipeline.py        # Orchestrates the full run
├── app.py                 # Legacy Streamlit UI (still functional)
├── main.py                # Legacy CLI entry point
└── requirements.txt       # Legacy/Streamlit dependencies
```

## CLI (legacy)

The original CLI is still available:

```bash
source venv/bin/activate
python main.py --video data/raw/your_video.MOV --count <number_of_objects>
```

| Flag | Description |
|------|-------------|
| `--video` | Path to the input video (required) |
| `--count` | Number of objects — improves selection accuracy |
| `--interactive` | Review frames and add missed objects by timestamp |
| `--min-pause` | Minimum pause duration in seconds (default: 0.5) |
| `--threshold` | Manual motion threshold override (default: auto-calibrated) |
| `--debug` | Save all candidate frames as JPEGs without running background removal |

## Streamlit app (legacy)

```bash
source venv/bin/activate
streamlit run app.py
```
