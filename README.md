# Cleave

A Python tool that takes a video of objects being laid out one at a time and outputs individual PNG images of each object with a transparent background.

## How it works

Cleave analyzes the video for pause moments — when the camera is still and an object is fully in frame — then uses [rembg](https://github.com/danielgatis/rembg) to remove the background from each captured frame, producing a clean transparent PNG per object.

## Prerequisites

- Python 3.9+
- [Homebrew](https://brew.sh) (macOS)

## Setup

```bash
git clone git@gitlab.com:jackellis98/cleave.git
cd cleave
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Usage

Place your video in `data/raw/`, then run:

```bash
source venv/bin/activate
python main.py --video data/raw/your_video.MOV --count <number_of_objects>
```

Output PNGs are saved to `data/output/<video_name>/`. Re-running clears and repopulates that directory.

### Options

| Flag | Description |
|---|---|
| `--video` | Path to the input video (required) |
| `--count` | Number of objects in the video — improves selection accuracy |
| `--interactive` | Review auto-detected frames before segmentation, and manually add missed objects by timestamp |
| `--min-pause` | Minimum pause duration in seconds (default: 0.5) |
| `--threshold` | Manual motion threshold override (default: auto-calibrated) |
| `--debug` | Save all candidate frames as JPEGs for inspection, without running background removal |

### Examples

```bash
python main.py --video data/raw/my_video.MOV --count 6
python main.py --video data/raw/my_video.MOV --count 6 --interactive
python main.py --video data/raw/my_video.MOV --debug
```

## Recording tips

For best results when filming:

- Use a **clean, consistent background** — a plain bed, floor, or wall works well
- Place one object at a time, **pause clearly for 1+ seconds**, then remove it before the next
- Keep the camera still during the pause
- Good lighting and a high-contrast background improve segmentation quality

## Project structure

```
cleave/
├── data/
│   ├── raw/          # Input videos (not tracked by git)
│   └── output/       # Output PNGs, organised by video name (not tracked by git)
├── src/
│   ├── pause_detector.py   # Motion analysis and pause detection
│   ├── segmentor.py        # Background removal via rembg
│   └── pipeline.py         # Orchestrates the full run
├── app.py            # Streamlit UI
├── main.py           # CLI entry point
└── requirements.txt
```
