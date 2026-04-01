"""
Streamlit UI for the closet video segmentor.

Walks through the three-tier correction flow:
  Tier 1 — auto pause detection
  Tier 2 — review and correct detected frames
  Tier 3 — add missed items by scrubbing the video
"""

from pathlib import Path

import cv2
import numpy as np
import streamlit as st
from PIL import Image
# streamlit-drawable-canvas uses a private API that changed in Streamlit 1.27+.
# The old signature passed width as an int; the new one expects a layout_config object.
import types as _types
import streamlit.elements.image as _st_image_module
if not hasattr(_st_image_module, "image_to_url"):
    from streamlit.elements.lib.image_utils import image_to_url as _new_image_to_url

    def _compat_image_to_url(image, width, clamp=False, channels="RGB", output_format="auto", image_id=""):
        layout_config = _types.SimpleNamespace(width=width) if isinstance(width, int) else width
        return _new_image_to_url(image, layout_config, clamp, channels, output_format, image_id)

    _st_image_module.image_to_url = _compat_image_to_url

from streamlit_drawable_canvas import st_canvas

from src.pause_detector import (
    PauseSegment,
    compute_motion_scores,
    extract_frames_at,
    find_pause_segments,
    select_top_n,
)
from src.pipeline import _extract_frame_at_time
from src.segmentor import remove_background, save_transparent

RAW_DIR = Path("data/raw")
OUTPUT_DIR = Path("data/output")
RAW_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _bgr_to_pil(frame):
    from PIL import Image
    import numpy as np
    return Image.fromarray(frame[:, :, ::-1])


def _mask_from_trace(image_data, canvas_w, canvas_h):
    """Fill the interior of a freehand magenta trace in image_data.

    Extracts magenta stroke pixels, then flood-fills from the image corners
    (exterior) to find everything outside the closed outline. Interior = what
    the flood fill couldn't reach.
    """
    r, g, b = image_data[:, :, 0], image_data[:, :, 1], image_data[:, :, 2]
    stroke = ((r > 200) & (g < 50) & (b > 200)).astype(np.uint8) * 255

    # Dilate slightly to close small gaps in the freehand trace
    kernel = np.ones((5, 5), np.uint8)
    stroke = cv2.dilate(stroke, kernel, iterations=1)

    # Flood-fill from top-left corner (exterior) with 255
    filled = stroke.copy()
    cv2.floodFill(filled, np.zeros((canvas_h + 2, canvas_w + 2), np.uint8), (0, 0), 255)

    # Interior = pixels the exterior fill couldn't reach (still 0)
    interior = np.where(filled == 0, 255, 0).astype(np.uint8)

    # Include stroke pixels so the outline itself is part of the mask
    return np.maximum(interior, stroke)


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
        "fixing_idx": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _frame_grid(frames, pauses, key_prefix, default_checked=True):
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
        if st.button("Add missing items"):
            fp, ff = _collect_final(sel_indices, add_indices)
            st.session_state.final_pauses = fp
            st.session_state.final_frames = ff
            st.session_state.step = "tier3_timestamps"
            st.rerun()

# ── Step 3: Tier 3 — scrub to frame ──────────────────────────────────────────

elif st.session_state.step == "tier3_timestamps":
    st.header("Add missing items")
    st.write("Play the video, pause on the frame you want, then match the slider to that time and click **Preview frame**.")

    st.video(st.session_state.video_path)

    duration = len(st.session_state.motion_scores) / st.session_state.fps

    scrub_time = st.slider(
        "Scrub to time",
        min_value=0.0,
        max_value=float(duration),
        value=0.0,
        step=0.1,
        format="%.1fs",
    )

    if st.button("Preview frame"):
        frame = _extract_frame_at_time(st.session_state.video_path, scrub_time)
        if frame is None:
            st.error("Could not extract frame at that time.")
        else:
            st.session_state.pending_ts_frame = (scrub_time, frame)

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

    if st.session_state.final_frames:
        st.divider()
        st.subheader(f"Confirmed so far — {len(st.session_state.final_frames)} item(s)")
        cols = st.columns(min(len(st.session_state.final_frames), 4))
        for i, frame in enumerate(st.session_state.final_frames):
            with cols[i % 4]:
                st.image(_bgr_to_pil(frame), use_container_width=True)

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
                st.image(Image.open(paths[idx]), use_container_width=True)
                btn_col1, btn_col2 = st.columns(2)
                with btn_col1:
                    with open(paths[idx], "rb") as f:
                        st.download_button(
                            "Download",
                            f,
                            file_name=Path(paths[idx]).name,
                            mime="image/png",
                            key=f"dl_{idx}",
                        )
                with btn_col2:
                    if st.button("Fix", key=f"fix_{idx}"):
                        st.session_state.fixing_idx = idx
                        st.session_state.step = "fix"
                        st.rerun()

    if st.button("Start over"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

# ── Step 6: Fix background removal ───────────────────────────────────────────

elif st.session_state.step == "fix":
    idx = st.session_state.fixing_idx
    output_path = st.session_state.output_paths[idx]
    original_frame = st.session_state.final_frames[idx]  # BGR numpy

    result_pil = Image.open(output_path).convert("RGBA")
    orig_w, orig_h = result_pil.size

    # Scale canvas to max 520px tall
    scale = min(1.0, 520 / orig_h)
    canvas_w = int(orig_w * scale)
    canvas_h = int(orig_h * scale)

    st.header("Fix background removal")
    mode = st.radio("Mode", ["Brush", "Trace"], horizontal=True,
                    captions=["Paint to fix the existing mask", "Draw a polygon outline around the object"])

    if mode == "Brush":
        # Background: original image where kept (alpha>0), darkened original where removed.
        alpha = np.array(result_pil)[:, :, 3]
        orig_rgb = np.array(_bgr_to_pil(original_frame))
        keep = (alpha > 127)[:, :, np.newaxis]
        tinted = (orig_rgb * 0.2).astype(np.uint8)
        bg_array = np.where(keep, orig_rgb, tinted).astype(np.uint8)
        bg_image = Image.fromarray(bg_array).resize((canvas_w, canvas_h))

        col1, col2 = st.columns([3, 2])
        with col1:
            brush = st.radio("Brush", ["⬜ White — keep / restore", "⬛ Black — erase / remove"], horizontal=True)
            stroke = "#ffffff" if "White" in brush else "#000000"
            brush_size = st.slider("Size", 1, 80, 20)
            canvas_result = st_canvas(
                fill_color=stroke,
                stroke_width=brush_size,
                stroke_color=stroke,
                background_image=bg_image,
                drawing_mode="freedraw",
                height=canvas_h,
                width=canvas_w,
                key=f"canvas_brush_{idx}",
            )
            _ck = f"canvas_data_brush_{idx}"
            if canvas_result.image_data is not None and canvas_result.image_data.max() > 0:
                st.session_state[_ck] = canvas_result.image_data
        with col2:
            st.caption("Original frame")
            st.image(_bgr_to_pil(original_frame), use_container_width=True)

    else:
        # Trace mode: freehand outline drawn over the original frame.
        # Uses freedraw (not polygon) because the polygon mode in
        # streamlit-drawable-canvas commits the polygon to Fabric.js AFTER
        # the dblclick event fires, so image_data and json_data are always
        # empty from Python's perspective. Freedraw reports image_data
        # correctly on every mouse-up stroke.
        bg_image = _bgr_to_pil(original_frame).resize((canvas_w, canvas_h))

        _ck = f"canvas_data_poly_{idx}"
        col1, col2 = st.columns([3, 2])
        with col1:
            st.caption("Draw a closed outline around the item. The interior of your trace becomes the kept region.")
            canvas_result = st_canvas(
                fill_color="rgba(0, 0, 0, 0)",
                stroke_width=4,
                stroke_color="#ff00ff",
                background_image=bg_image,
                drawing_mode="freedraw",
                height=canvas_h,
                width=canvas_w,
                key=f"canvas_poly_{idx}",
            )
            if canvas_result.image_data is not None and canvas_result.image_data.max() > 0:
                st.session_state[_ck] = canvas_result.image_data
        with col2:
            st.caption("Current result")
            st.image(result_pil, use_container_width=True)

    st.divider()
    smooth_px = st.slider("Edge smoothing", min_value=0, max_value=20, value=3,
                          help="Gaussian blur radius applied to mask edges. Higher = softer edges.")
    col1, col2 = st.columns(2)

    with col1:
        if st.button("Apply changes", type="primary"):
            _ck = f"canvas_data_{'brush' if mode == 'Brush' else 'poly'}_{idx}"
            d = st.session_state.get(_ck)
            if d is None:
                st.error("No drawing detected — draw on the canvas first.")
            else:
                if mode == "Brush":
                    # image_data only contains painted strokes — undrawn pixels
                    # have alpha=0. Composite strokes onto the existing mask so
                    # unpainted areas keep their current value.
                    drawn = d[:, :, 3] > 0        # True where user painted
                    stroke_value = d[:, :, 0]      # 255=white brush, 0=black brush
                    existing_alpha = np.array(result_pil)[:, :, 3]
                    existing_small = np.array(
                        Image.fromarray(existing_alpha).resize((canvas_w, canvas_h), Image.NEAREST)
                    )
                    new_mask_small = np.where(drawn, stroke_value, existing_small).astype(np.uint8)
                    new_mask = np.array(
                        Image.fromarray(new_mask_small).resize((orig_w, orig_h), Image.BILINEAR)
                    )
                else:
                    new_mask_small = _mask_from_trace(d, canvas_w, canvas_h)
                    if new_mask_small.max() == 0:
                        st.error("Outline too small or not closed — draw a closed outline around the item.")
                        st.stop()
                    new_mask = np.array(
                        Image.fromarray(new_mask_small).resize((orig_w, orig_h), Image.BILINEAR)
                    )

                if smooth_px > 0:
                    new_mask = cv2.GaussianBlur(new_mask, (0, 0), smooth_px)

                rgb = np.array(_bgr_to_pil(original_frame))
                rgba = np.dstack([rgb, new_mask])
                Image.fromarray(rgba.astype(np.uint8)).save(output_path)

                st.session_state.pop(_ck, None)
                st.session_state.fixing_idx = None
                st.session_state.step = "results"
                st.rerun()

    with col2:
        if st.button("Cancel"):
            st.session_state.fixing_idx = None
            st.session_state.step = "results"
            st.rerun()
