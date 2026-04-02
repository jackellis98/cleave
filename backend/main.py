import io
import sys
import uuid
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from PIL import Image

from src.pause_detector import (
    compute_motion_scores,
    extract_frames_at,
    find_pause_segments,
    select_top_n,
)
from src.segmentor import remove_background, save_transparent

app = FastAPI(title="Cleave API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path("data/uploads")
OUTPUT_DIR = Path("data/output")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# In-memory session store — maps session_id to state dict
sessions: dict = {}


@app.post("/sessions/upload")
async def upload_video(file: UploadFile = File(...)):
    """Upload a video and create a session. Returns session_id."""
    session_id = str(uuid.uuid4())
    video_path = UPLOAD_DIR / f"{session_id}_{file.filename}"
    video_path.write_bytes(await file.read())

    sessions[session_id] = {
        "video_path": str(video_path),
        "video_stem": Path(file.filename).stem,
        "motion_scores": None,
        "fps": None,
        "sel_pauses": [],
        "sel_frames": [],
        "unsel_pauses": [],
        "unsel_frames": [],
        "final_pauses": [],
        "final_frames": [],
        "output_paths": [],
    }

    return {"session_id": session_id}


@app.post("/sessions/{session_id}/detect")
def detect_pauses(session_id: str, count: int = 1):
    """Run pause detection on the uploaded video. Returns detected frame indices and thumbnails."""
    session = _get_session(session_id)

    motion_scores, _, fps = compute_motion_scores(session["video_path"])
    threshold = float(np.percentile(np.array(motion_scores), 30))
    min_pause_frames = max(1, int(0.5 * fps))
    all_pauses = find_pause_segments(motion_scores, threshold, min_pause_frames)
    all_frames = extract_frames_at(session["video_path"], [p.representative_frame for p in all_pauses])

    if not all_pauses:
        raise HTTPException(status_code=422, detail="No pauses detected in video.")

    if len(all_pauses) > count:
        sel_p, sel_f, unsel_p, unsel_f = select_top_n(all_pauses, all_frames, count)
    else:
        sel_p, sel_f = all_pauses, all_frames
        unsel_p, unsel_f = [], []

    session.update(
        motion_scores=motion_scores,
        fps=fps,
        sel_pauses=list(sel_p),
        sel_frames=list(sel_f),
        unsel_pauses=list(unsel_p),
        unsel_frames=list(unsel_f),
    )

    return {
        "selected": [
            {"index": i, "frame_number": p.representative_frame, **_save_thumbnail(session_id, "sel", i, f)}
            for i, (p, f) in enumerate(zip(sel_p, sel_f))
        ],
        "candidates": [
            {"index": i, "frame_number": p.representative_frame, **_save_thumbnail(session_id, "unsel", i, f)}
            for i, (p, f) in enumerate(zip(unsel_p, unsel_f))
        ],
    }


from pydantic import BaseModel

class ConfirmRequest(BaseModel):
    selected_indices: list[int]
    candidate_indices: list[int] = []
    manual_indices: list[int] = []

@app.post("/sessions/{session_id}/confirm")
def confirm_frames(session_id: str, body: ConfirmRequest):
    selected_indices = body.selected_indices
    candidate_indices = body.candidate_indices
    manual_indices = body.manual_indices
    """Confirm which frames to segment after Tier 2 review."""
    session = _get_session(session_id)

    pauses = [session["sel_pauses"][i] for i in selected_indices]
    frames = [session["sel_frames"][i] for i in selected_indices]
    for i in candidate_indices:
        pauses.append(session["unsel_pauses"][i])
        frames.append(session["unsel_frames"][i])
    for i in manual_indices:
        frame = session["manual_frames"][i]
        pauses.append(None)
        frames.append(frame)

    if not pauses:
        raise HTTPException(status_code=422, detail="No frames selected.")

    pauses, frames = zip(*sorted(zip(pauses, frames), key=lambda x: x[0].start_frame if x[0] else float("inf")))
    session["final_pauses"] = list(pauses)
    session["final_frames"] = list(frames)

    # Save confirmed frames as JPEGs so they can be downloaded without segmentation
    frames_dir = OUTPUT_DIR / session_id / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frame_paths = []
    stem = session["video_stem"]
    for i, frame in enumerate(session["final_frames"]):
        path = frames_dir / f"{stem}_frame_{i + 1:02d}.jpg"
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        Image.fromarray(rgb).save(path, quality=92)
        frame_paths.append(str(path))
    session["frame_paths"] = frame_paths

    return {"confirmed": len(pauses), "frame_count": len(frame_paths)}


@app.get("/sessions/{session_id}/frames/{frame_index}/download")
def download_frame(session_id: str, frame_index: int):
    """Download a single confirmed frame as JPEG."""
    session = _get_session(session_id)
    paths = session.get("frame_paths", [])
    if frame_index >= len(paths):
        raise HTTPException(status_code=404, detail="Frame not found.")
    path = Path(paths[frame_index])
    return FileResponse(path, media_type="image/jpeg", filename=path.name)


@app.get("/sessions/{session_id}/frames/download-all")
def download_all_frames(session_id: str):
    """Download all confirmed frames as a zip archive."""
    session = _get_session(session_id)
    paths = session.get("frame_paths", [])
    if not paths:
        raise HTTPException(status_code=422, detail="No frames to download.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in paths:
            zf.write(p, Path(p).name)
    buf.seek(0)

    stem = session["video_stem"]
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={stem}_frames.zip"},
    )


@app.post("/sessions/{session_id}/segment")
def segment(session_id: str):
    """Run background removal on all confirmed frames. Returns output file paths."""
    session = _get_session(session_id)

    if not session["final_frames"]:
        raise HTTPException(status_code=422, detail="No frames confirmed. Call /confirm first.")

    stem = session["video_stem"]
    out_dir = OUTPUT_DIR / session_id
    out_dir.mkdir(parents=True, exist_ok=True)

    output_paths = []
    for i, frame in enumerate(session["final_frames"]):
        result = remove_background(frame)
        out_path = str(out_dir / f"{stem}_item_{i + 1:02d}.png")
        save_transparent(result, out_path)
        output_paths.append(out_path)

    session["output_paths"] = output_paths
    return {"items": [{"index": i, "path": p} for i, p in enumerate(output_paths)]}


@app.post("/sessions/{session_id}/items/{item_index}/segment")
def segment_item(session_id: str, item_index: int):
    """Re-run background removal on a single confirmed frame."""
    session = _get_session(session_id)
    if item_index >= len(session.get("final_frames", [])):
        raise HTTPException(status_code=404, detail="Item not found.")

    frame = session["final_frames"][item_index]
    stem = session["video_stem"]
    out_dir = OUTPUT_DIR / session_id
    out_dir.mkdir(parents=True, exist_ok=True)
    result = remove_background(frame)
    out_path = str(out_dir / f"{stem}_item_{item_index + 1:02d}.png")
    save_transparent(result, out_path)

    if item_index < len(session.get("output_paths", [])):
        session["output_paths"][item_index] = out_path
    return {"index": item_index, "path": out_path}


@app.get("/sessions/{session_id}/items/{item_index}/frame")
def get_item_frame(session_id: str, item_index: int):
    """Return the original JPEG frame for a segmented item."""
    session = _get_session(session_id)
    paths = session.get("frame_paths", [])
    if item_index >= len(paths):
        raise HTTPException(status_code=404, detail="Frame not found.")
    path = Path(paths[item_index])
    return FileResponse(path, media_type="image/jpeg")


@app.post("/sessions/{session_id}/items/{item_index}/fix")
async def fix_item(session_id: str, item_index: int, smooth_px: int = 0, mask: UploadFile = File(...)):
    """Apply an edited mask to an item. Accepts a greyscale PNG mask."""
    session = _get_session(session_id)
    if item_index >= len(session.get("output_paths", [])):
        raise HTTPException(status_code=404, detail="Item not found.")

    mask_img = Image.open(io.BytesIO(await mask.read())).convert("L")
    mask_arr = np.array(mask_img)

    if smooth_px > 0:
        mask_arr = cv2.GaussianBlur(mask_arr, (0, 0), smooth_px)

    frame = session["final_frames"][item_index]
    orig_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    orig_rgb = cv2.resize(orig_rgb, (mask_arr.shape[1], mask_arr.shape[0]))

    rgba = np.dstack([orig_rgb, mask_arr]).astype(np.uint8)
    Image.fromarray(rgba).save(session["output_paths"][item_index])

    return {"ok": True}


@app.get("/sessions/{session_id}/items/download-all")
def download_all_items(session_id: str):
    """Download all segmented PNGs as a zip archive."""
    session = _get_session(session_id)
    paths = session.get("output_paths", [])
    if not paths:
        raise HTTPException(status_code=422, detail="No segmented items to download.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in paths:
            zf.write(p, Path(p).name)
    buf.seek(0)

    stem = session["video_stem"]
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={stem}_cutouts.zip"},
    )


@app.get("/sessions/{session_id}/items/{item_index}/download")
def download_item(session_id: str, item_index: int):
    """Download a segmented PNG by index."""
    session = _get_session(session_id)

    if item_index >= len(session["output_paths"]):
        raise HTTPException(status_code=404, detail="Item not found.")

    path = Path(session["output_paths"][item_index])
    return FileResponse(path, media_type="image/png", filename=path.name)


@app.get("/sessions/{session_id}/video")
def stream_video(session_id: str):
    """Serve the uploaded video so the browser <video> element can load it."""
    session = _get_session(session_id)
    path = Path(session["video_path"])
    suffix = path.suffix.lower()
    media_types = {".mov": "video/quicktime", ".mp4": "video/mp4", ".avi": "video/x-msvideo"}
    media_type = media_types.get(suffix, "video/mp4")
    return FileResponse(path, media_type=media_type)


@app.post("/sessions/{session_id}/frame")
def capture_frame(session_id: str, timestamp: float):
    """Extract a frame at the given timestamp (seconds) and return a thumbnail."""
    session = _get_session(session_id)
    cap = cv2.VideoCapture(session["video_path"])
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(timestamp * fps))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise HTTPException(status_code=422, detail="Could not extract frame at that timestamp.")

    index = len(session.get("manual_frames", []))
    thumb = _save_thumbnail(session_id, "manual", index, frame)

    if "manual_frames" not in session:
        session["manual_frames"] = []
    session["manual_frames"].append(frame)

    return {"index": index, "timestamp": timestamp, **thumb}


@app.get("/thumbnails/{filename}")
def get_thumbnail(filename: str):
    """Serve a thumbnail image."""
    path = UPLOAD_DIR / "thumbnails" / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Thumbnail not found.")
    return FileResponse(path, media_type="image/jpeg")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_session(session_id: str) -> dict:
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found.")
    return sessions[session_id]


def _save_thumbnail(session_id: str, group: str, index: int, frame_bgr) -> dict:
    """Save a frame as a JPEG thumbnail and return filename + dimensions."""
    thumb_dir = UPLOAD_DIR / "thumbnails"
    thumb_dir.mkdir(exist_ok=True)
    filename = f"{session_id}_{group}_{index}.jpg"
    path = thumb_dir / filename
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    h, w = frame_bgr.shape[:2]
    Image.fromarray(rgb).save(path, quality=80)
    return {"filename": filename, "width": w, "height": h}
