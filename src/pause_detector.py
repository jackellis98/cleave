"""
Detects pause segments in a video by analyzing frame-to-frame motion.
A "pause" is a period of low motion after a burst of high motion,
representing the moment a new clothing item has just been laid down.
"""

import cv2
import numpy as np
from dataclasses import dataclass
from typing import List, Tuple


@dataclass
class PauseSegment:
    start_frame: int
    end_frame: int
    representative_frame: int  # index of the clearest frame in this pause


def compute_motion_scores(video_path: str) -> Tuple[List[float], int, float]:
    """
    Read through the video once and compute per-frame motion scores.
    Returns (motion_scores, total_frames, fps).
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Could not open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    motion_scores = []
    prev_gray = None

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (21, 21), 0)

        if prev_gray is not None:
            diff = cv2.absdiff(prev_gray, gray)
            motion_scores.append(float(np.mean(diff)))
        else:
            motion_scores.append(0.0)

        prev_gray = gray

    cap.release()
    return motion_scores, len(motion_scores), fps


def find_pause_segments(
    motion_scores: List[float],
    motion_threshold: float,
    min_pause_frames: int,
) -> List[PauseSegment]:
    """
    Identify contiguous runs of low-motion frames as pause segments.
    Ignores the very first segment (before any clothing is moved).
    """
    is_paused = [score < motion_threshold for score in motion_scores]
    pauses = []
    in_pause = False
    pause_start = 0
    first_motion_seen = False

    for i, paused in enumerate(is_paused):
        if not paused:
            first_motion_seen = True
            if in_pause:
                in_pause = False
                length = i - pause_start
                if length >= min_pause_frames and first_motion_seen:
                    rep = pause_start + int(length * 0.75)
                    pauses.append(PauseSegment(pause_start, i - 1, rep))
        else:
            if not in_pause:
                in_pause = True
                pause_start = i

    # Handle pause that extends to end of video
    if in_pause and first_motion_seen:
        length = len(motion_scores) - pause_start
        if length >= min_pause_frames:
            rep = pause_start + int(length * 0.75)
            pauses.append(PauseSegment(pause_start, len(motion_scores) - 1, rep))

    return pauses


def content_score(frame: np.ndarray) -> float:
    """
    Measures how much content (clothing) is in a frame using pixel std deviation.
    A clothing item on a plain background creates high contrast = high score.
    A blank background has low variance = low score.
    """
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(np.std(gray))


def extract_frames_at(video_path: str, frame_indices: List[int]) -> List[np.ndarray]:
    """
    Re-read the video and extract frames at the specified indices.
    Returns frames in BGR format.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Could not open video: {video_path}")

    target_set = set(frame_indices)
    frames = {}
    idx = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if idx in target_set:
            frames[idx] = frame
        idx += 1

    cap.release()
    return [frames[i] for i in frame_indices if i in frames]


def select_top_n(
    pauses: List[PauseSegment],
    frames: List[np.ndarray],
    count: int,
) -> Tuple[List[PauseSegment], List[np.ndarray], List[PauseSegment], List[np.ndarray]]:
    """
    From all detected pauses, select the N with the most visual content.

    Returns:
        (selected_pauses, selected_frames, unselected_pauses, unselected_frames)
        All lists maintain original time order within their group.
    """
    scored = sorted(
        enumerate(zip(pauses, frames)),
        key=lambda x: content_score(x[1][1]),
        reverse=True,
    )
    selected_indices = set(i for i, _ in scored[:count])
    selected = sorted(
        [(p, f) for i, (p, f) in enumerate(zip(pauses, frames)) if i in selected_indices],
        key=lambda x: x[0].start_frame,
    )
    unselected = sorted(
        [(p, f) for i, (p, f) in enumerate(zip(pauses, frames)) if i not in selected_indices],
        key=lambda x: x[0].start_frame,
    )
    sel_pauses, sel_frames = zip(*selected) if selected else ([], [])
    unsel_pauses, unsel_frames = zip(*unselected) if unselected else ([], [])
    return list(sel_pauses), list(sel_frames), list(unsel_pauses), list(unsel_frames)


def detect_pauses(
    video_path: str,
    motion_threshold: float = None,
    min_pause_seconds: float = 0.5,
    count: int = None,
) -> Tuple[List[PauseSegment], List[np.ndarray]]:
    """
    Main entry point. Detects pauses in the video and returns the pause
    segments along with the representative frame for each pause.

    Args:
        video_path: Path to the input video.
        motion_threshold: Mean pixel diff per frame to consider "low motion".
                          If None, auto-calibrated from the video's motion distribution.
        min_pause_seconds: Minimum duration to count as a pause.
        count: Expected number of clothing items. If provided, selects the N
               pauses with the most visual content and returns them in time order.

    Returns:
        (pauses, frames) — pauses sorted by time, one frame per pause.
    """
    print("Analyzing motion...")
    motion_scores, total_frames, fps = compute_motion_scores(video_path)
    print(f"  {total_frames} frames at {fps:.1f} fps")

    # Auto-calibrate threshold if not provided
    if motion_threshold is None:
        scores_arr = np.array(motion_scores)
        motion_threshold = np.percentile(scores_arr, 30)
        print(f"  Auto threshold: {motion_threshold:.2f} (30th percentile of motion)")

    min_pause_frames = max(1, int(min_pause_seconds * fps))
    pauses = find_pause_segments(motion_scores, motion_threshold, min_pause_frames)
    print(f"  Found {len(pauses)} pause(s)")

    rep_indices = [p.representative_frame for p in pauses]
    frames = extract_frames_at(video_path, rep_indices)

    if count is not None and len(pauses) > count:
        selected_pauses, selected_frames, _, _ = select_top_n(pauses, frames, count)
        print(f"  Keeping {count} pause(s) with most clothing content")
        return selected_pauses, selected_frames

    return pauses, frames
