"""
Streamlit UI for the closet video segmentor.

Walks through the three-tier correction flow:
  Tier 1 — auto pause detection
  Tier 2 — review and correct detected frames
  Tier 3 — add missed items by timestamp
"""

from pathlib import Path

import cv2
import numpy as np
import streamlit as st
from PIL import Image

from src.pause_detector import (
    PauseSegment,
    compute_motion_scores,
    extract_frames_at,
    find_pause_segments,
    select_top_n,
)
from src.pipeline import _extract_frame_at_time, _parse_timestamp
from src.segmentor import remove_background, save_transparent

RAW_DIR = Path("data/raw")
OUTPUT_DIR = Path("data/output")
RAW_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _bgr_to_pil(frame: np.ndarray) -> Image.Image:
    return Image.fromarray(frame[:, :, ::-1])


def _init_state():
    defaults = {
        "step": "upload",
        "video_path": None,
        "video_stem": None,
        "fps": None,
        "motion_scores": None,
        "sel_pauses": [],
        "sel_frames": [],
        "unsel_pauses": [],
        "unsel_frames": [],
        "final_pauses": [],
        "final_frames": [],
        "pending_ts_frame": None,
        "output_paths": [],
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _frame_grid(frames, pauses, key_prefix, default_checked=True):
    """
    Display frames in a 3-column grid with checkboxes.
    Returns list of 0-based indices the user has ticked.
    """
    selected = []
    cols_per_row = 3
    for row_start in range(0, len(frames), cols_per_row):
        cols = st.columns(cols_per_row)
        for offset, idx in enumerate(range(row_start, min(row_start + cols_per_row, len(frames)))):
            with cols[offset]:
                st.image(_bgr_to_pil(frames[idx]), use_container_width=True)
                st.caption(f"Frame {pauses[idx].representative_frame}")
                if st.checkbox("Include", key=f"{key_prefix}_{idx}", value=default_checked):
                    selected.append(idx)
    return selected


def _collect_final(sel_indices, add_indices):
    """Build sorted final_pauses / final_frames from user checkbox selections."""
    pauses = [st.session_state.sel_pauses[i] for i in sel_indices]
    frames = [st.session_state.sel_frames[i] for i in sel_indices]
    for i in add_indices:
        pauses.append(st.session_state.unsel_pauses[i])
        frames.append(st.session_state.unsel_frames[i])
    if pauses:
        pauses, frames = zip(*sorted(zip(pauses, frames), key=lambda x: x[0].start_frame))
    return list(pauses), list(frames)


# ── Init ──────────────────────────────────────────────────────────────────────

_init_state()
st.title("Closet Video Segmentor")

# ── Step 1: Upload ────────────────────────────────────────────────────────────

if st.session_state.step == "upload":
    st.header("Select video")
    uploaded = st.file_uploader("Choose a video file", type=["mov", "mp4", "avi"])
    count = st.number_input("How many clothing items are in the video?", min_value=1, value=6, step=1)

    if uploaded and st.button("Run auto-detection", type="primary"):
        video_path = RAW_DIR / uploaded.name
        video_path.write_bytes(uploaded.read())

        with st.spinner("Analyzing motion..."):
            motion_scores, _, fps = compute_motion_scores(str(video_path))
            threshold = float(np.percentile(np.array(motion_scores), 30))
            min_pause_frames = max(1, int(0.5 * fps))
            all_pauses = find_pause_segments(motion_scores, threshold, min_pause_frames)
            all_frames = extract_frames_at(str(video_path), [p.representative_frame for p in all_pauses])

        if not all_pauses:
            st.error("No pauses detected. Try a different video.")
        else:
            if len(all_pauses) > count:
                sel_p, sel_f, unsel_p, unsel_f = select_top_n(all_pauses, all_frames, count)
            else:
                sel_p, sel_f = all_pauses, all_frames
                unsel_p, unsel_f = [], []

            st.session_state.update(
                video_path=str(video_path),
                video_stem=video_path.stem,
                fps=fps,
                motion_scores=motion_scores,
                sel_pauses=list(sel_p),
                sel_frames=list(sel_f),
                unsel_pauses=list(unsel_p),
                unsel_frames=list(unsel_f),
                step="tier2_review",
            )
            st.rerun()

# ── Step 2: Tier 2 review ─────────────────────────────────────────────────────

elif st.session_state.step == "tier2_review":
    st.header("Review auto-detected frames")
    st.write("Auto-selected frames are pre-ticked. Untick any that are wrong, tick any candidates to add.")

    st.subheader(f"Auto-selected — {len(st.session_state.sel_frames)} frame(s)")
    sel_indices = _frame_grid(st.session_state.sel_frames, st.session_state.sel_pauses, "sel", default_checked=True)

    add_indices = []
    if st.session_state.unsel_frames:
        st.subheader(f"Other candidates — {len(st.session_state.unsel_frames)} frame(s)")
        add_indices = _frame_grid(st.session_state.unsel_frames, st.session_state.unsel_pauses, "unsel", default_checked=False)

    with st.expander("Watch video"):
        st.video(st.session_state.video_path)

    st.divider()
    col1, col2 = st.columns(2)

    with col1:
        if st.button("Proceed to segmentation", type="primary"):
            fp, ff = _collect_final(sel_indices, add_indices)
            if not fp:
                st.error("No frames selected.")
            else:
                st.session_state.final_pauses = fp
                st.session_state.final_frames = ff
                st.session_state.step = "segment"
                st.rerun()

    with col2:
        if st.button("Add missing items by timestamp"):
            fp, ff = _collect_final(sel_indices, add_indices)
            st.session_state.final_pauses = fp
            st.session_state.final_frames = ff
            st.session_state.step = "tier3_timestamps"
            st.rerun()

# ── Step 3: Tier 3 timestamps ─────────────────────────────────────────────────

elif st.session_state.step == "tier3_timestamps":
    st.header("Add missing items by timestamp")

    st.video(st.session_state.video_path)

    duration = len(st.session_state.motion_scores) / st.session_state.fps
    st.caption(f"Video duration: {int(duration // 60)}:{duration % 60:04.1f}")

    if st.session_state.final_frames:
        st.subheader(f"Confirmed so far — {len(st.session_state.final_frames)} item(s)")
        cols = st.columns(min(len(st.session_state.final_frames), 4))
        for i, frame in enumerate(st.session_state.final_frames):
            with cols[i % 4]:
                st.image(_bgr_to_pil(frame), use_container_width=True)

    st.divider()

    ts_input = st.text_input("Timestamp (e.g. 0:42 or 83.5)")
    if st.button("Extract frame") and ts_input:
        seconds = _parse_timestamp(ts_input)
        if seconds is None:
            st.error("Bad format — use 1:23 or 83.5")
        else:
            frame = _extract_frame_at_time(st.session_state.video_path, seconds)
            if frame is None:
                st.error("Could not extract frame at that timestamp.")
            else:
                st.session_state.pending_ts_frame = (seconds, frame)

    if st.session_state.pending_ts_frame is not None:
        seconds, frame = st.session_state.pending_ts_frame
        st.image(_bgr_to_pil(frame), caption=f"Frame at {seconds:.1f}s", width=320)
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Add this frame", type="primary"):
                frame_idx = int(seconds * st.session_state.fps)
                st.session_state.final_pauses.append(PauseSegment(frame_idx, frame_idx, frame_idx))
                st.session_state.final_frames.append(frame)
                st.session_state.pending_ts_frame = None
                st.rerun()
        with col2:
            if st.button("Discard"):
                st.session_state.pending_ts_frame = None
                st.rerun()

    st.divider()
    if st.button("Done — proceed to segmentation", type="primary"):
        if not st.session_state.final_pauses:
            st.error("No frames confirmed yet.")
        else:
            pairs = sorted(
                zip(st.session_state.final_pauses, st.session_state.final_frames),
                key=lambda x: x[0].start_frame,
            )
            fp, ff = zip(*pairs)
            st.session_state.final_pauses = list(fp)
            st.session_state.final_frames = list(ff)
            st.session_state.step = "segment"
            st.rerun()

# ── Step 4: Segmentation ──────────────────────────────────────────────────────

elif st.session_state.step == "segment":
    st.header("Removing backgrounds...")

    stem = st.session_state.video_stem
    out_dir = OUTPUT_DIR / stem
    if out_dir.exists():
        for f in out_dir.iterdir():
            if f.is_file():
                f.unlink()
    out_dir.mkdir(parents=True, exist_ok=True)

    output_paths = []
    progress = st.progress(0)
    n = len(st.session_state.final_frames)

    for i, frame in enumerate(st.session_state.final_frames):
        with st.spinner(f"Processing item {i + 1} of {n}..."):
            result = remove_background(frame)
            out_path = str(out_dir / f"{stem}_item_{i + 1:02d}.png")
            save_transparent(result, out_path)
            output_paths.append(out_path)
        progress.progress((i + 1) / n)

    st.session_state.output_paths = output_paths
    st.session_state.step = "results"
    st.rerun()

# ── Step 5: Results ───────────────────────────────────────────────────────────

elif st.session_state.step == "results":
    st.header("Done!")
    st.write(f"{len(st.session_state.output_paths)} item(s) saved to `data/output/{st.session_state.video_stem}/`")

    paths = st.session_state.output_paths
    cols_per_row = 3
    for row_start in range(0, len(paths), cols_per_row):
        cols = st.columns(cols_per_row)
        for offset, idx in enumerate(range(row_start, min(row_start + cols_per_row, len(paths)))):
            with cols[offset]:
                img = Image.open(paths[idx])
                st.image(img, use_container_width=True)
                with open(paths[idx], "rb") as f:
                    st.download_button(
                        f"Download",
                        f,
                        file_name=Path(paths[idx]).name,
                        mime="image/png",
                        key=f"dl_{idx}",
                    )

    if st.button("Start over"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()
