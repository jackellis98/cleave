"""
Orchestrates the full pipeline:
  1. Detect pause segments in the video
  2. Remove the background from each pause frame
  3. Save transparent PNGs to the output directory

Assumes each pause frame contains a single clothing item on a clean background.
"""

from pathlib import Path

import cv2

from .pause_detector import detect_pauses, select_top_n
from .segmentor import remove_background, save_transparent


def _save_review_frames(frames, pauses, prefix, review_dir):
    """Save a list of frames as numbered JPEGs for user review. Returns paths."""
    paths = []
    for i, (frame, pause) in enumerate(zip(frames, pauses), start=1):
        path = review_dir / f"{prefix}_{i:02d}_frame{pause.representative_frame}.jpg"
        cv2.imwrite(str(path), frame)
        paths.append(path)
    return paths


def _parse_timestamp(ts: str) -> float | None:
    """Parse '1:23', '0:45.5', or '83.5' into seconds. Returns None on bad input."""
    ts = ts.strip()
    try:
        if ":" in ts:
            parts = ts.split(":")
            if len(parts) == 2:
                return int(parts[0]) * 60 + float(parts[1])
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
            return None
        return float(ts)
    except ValueError:
        return None


def _extract_frame_at_time(video_path: str, seconds: float) -> "np.ndarray | None":
    """Seek to a timestamp and return a single BGR frame, or None if out of range."""
    cap = cv2.VideoCapture(video_path)
    cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
    ret, frame = cap.read()
    cap.release()
    return frame if ret else None


def _parse_indices(raw: str, max_index: int) -> list[int]:
    """Parse a space/comma-separated string of 1-based indices into a 0-based list."""
    result = []
    for token in raw.replace(",", " ").split():
        try:
            idx = int(token)
            if 1 <= idx <= max_index:
                result.append(idx - 1)
        except ValueError:
            pass
    return result


def _interactive_review(
    video_path: str,
    output_dir: Path,
    motion_threshold: float,
    min_pause_seconds: float,
    count: int,
) -> tuple[list, list]:
    """
    Tier 2: detect all pauses, show auto-selected frames, let user confirm or correct.
    Returns (final_pauses, final_frames) to segment.
    """
    from .pause_detector import compute_motion_scores, find_pause_segments, extract_frames_at
    import numpy as np

    print("Analyzing motion...")
    motion_scores, total_frames, fps = compute_motion_scores(video_path)
    print(f"  {total_frames} frames at {fps:.1f} fps")

    if motion_threshold is None:
        scores_arr = np.array(motion_scores)
        motion_threshold = np.percentile(scores_arr, 30)
        print(f"  Auto threshold: {motion_threshold:.2f} (30th percentile of motion)")

    min_pause_frames = max(1, int(min_pause_seconds * fps))
    all_pauses = find_pause_segments(motion_scores, motion_threshold, min_pause_frames)
    print(f"  Found {len(all_pauses)} pause(s)")

    all_frames = extract_frames_at(video_path, [p.representative_frame for p in all_pauses])

    if not all_pauses:
        print("No pauses detected.")
        return [], []

    if count is not None and len(all_pauses) > count:
        sel_pauses, sel_frames, unsel_pauses, unsel_frames = select_top_n(all_pauses, all_frames, count)
        print(f"  Auto-selected {count} pause(s) with most clothing content")
    else:
        sel_pauses, sel_frames = all_pauses, all_frames
        unsel_pauses, unsel_frames = [], []

    review_dir = output_dir / "review"
    if review_dir.exists():
        for f in review_dir.iterdir():
            f.unlink()
    review_dir.mkdir(parents=True, exist_ok=True)

    sel_paths = _save_review_frames(sel_frames, sel_pauses, "selected", review_dir)
    unsel_paths = _save_review_frames(unsel_frames, unsel_pauses, "candidate", review_dir)

    print("\n--- Auto-detected frames ---")
    for i, path in enumerate(sel_paths, start=1):
        print(f"  [{i}] {path}")

    answer = input("\nDid auto-detection work perfectly? [y/n]: ").strip().lower()
    if answer == "y":
        return sel_pauses, sel_frames

    raw_good = input(
        f"Which of the above are correct? Enter indices (e.g. 1 3) or Enter for none: "
    ).strip()
    good_indices = _parse_indices(raw_good, len(sel_pauses))
    final_pauses = [sel_pauses[i] for i in good_indices]
    final_frames = [sel_frames[i] for i in good_indices]

    if unsel_pauses:
        print("\n--- Other candidate frames ---")
        for i, path in enumerate(unsel_paths, start=1):
            print(f"  [{i}] {path}")
        raw_add = input(
            "Which candidates should be added? Enter indices or Enter for none: "
        ).strip()
        add_indices = _parse_indices(raw_add, len(unsel_pauses))
        for i in add_indices:
            final_pauses.append(unsel_pauses[i])
            final_frames.append(unsel_frames[i])
        final_pauses, final_frames = zip(
            *sorted(zip(final_pauses, final_frames), key=lambda x: x[0].start_frame)
        ) if final_pauses else ([], [])
        final_pauses, final_frames = list(final_pauses), list(final_frames)
    elif not final_pauses:
        print("No frames selected.")

    # Tier 3: manual timestamp entry for anything still missing
    answer = input("\nAre there still missing items? [y/n]: ").strip().lower()
    if answer == "y":
        duration = len(motion_scores) / fps
        print(f"\nVideo duration: {int(duration // 60)}:{duration % 60:04.1f}")
        print("Enter a timestamp for each missing item (e.g. 0:42 or 83.5). Press Enter with no input to finish.\n")
        n = 1
        while True:
            ts_raw = input(f"  Timestamp {n}: ").strip()
            if not ts_raw:
                break
            seconds = _parse_timestamp(ts_raw)
            if seconds is None:
                print("  Bad format — use 1:23 or 83.5")
                continue
            frame = _extract_frame_at_time(video_path, seconds)
            if frame is None:
                print("  Could not extract frame at that time.")
                continue
            safe_ts = ts_raw.replace(":", "m").replace(".", "s")
            path = review_dir / f"manual_{n:02d}_{safe_ts}.jpg"
            cv2.imwrite(str(path), frame)
            print(f"  Saved: {path}")
            confirm = input("  Add this frame? [y/n]: ").strip().lower()
            if confirm == "y":
                frame_idx = int(seconds * fps)
                from .pause_detector import PauseSegment
                final_pauses.append(PauseSegment(frame_idx, frame_idx, frame_idx))
                final_frames.append(frame)
                n += 1
        if final_pauses:
            final_pauses, final_frames = zip(
                *sorted(zip(final_pauses, final_frames), key=lambda x: x[0].start_frame)
            )
            final_pauses, final_frames = list(final_pauses), list(final_frames)

    return final_pauses, final_frames


def run(
    video_path: str,
    output_dir: str,
    motion_threshold: float = None,
    min_pause_seconds: float = 0.5,
    count: int = None,
    debug: bool = False,
    interactive: bool = False,
) -> list[str]:
    """
    Run the full pipeline on a video.

    Args:
        video_path: Path to input video file.
        output_dir: Directory to write output PNGs.
        motion_threshold: Optional override for pause detection sensitivity.
        min_pause_seconds: Minimum pause duration to register as a new item.

    Returns:
        List of output file paths.
    """
    stem = Path(video_path).stem
    output_dir = Path(output_dir) / stem

    # Clear and recreate the output directory on each run
    if output_dir.exists():
        for f in output_dir.iterdir():
            if f.is_file():
                f.unlink()
    output_dir.mkdir(parents=True, exist_ok=True)

    if interactive:
        pauses, pause_frames = _interactive_review(
            video_path, output_dir, motion_threshold, min_pause_seconds, count
        )
    else:
        # Step 1: Detect pauses (pass count=None in debug mode to see all candidates)
        pauses, pause_frames = detect_pauses(
            video_path,
            motion_threshold=motion_threshold,
            min_pause_seconds=min_pause_seconds,
            count=None if debug else count,
        )

    if not pauses:
        print("No pauses detected. Try lowering motion_threshold.")
        return []

    # Debug mode: save all candidate frames as JPEGs so you can inspect them
    if debug:
        debug_dir = output_dir / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        print(f"\nDebug mode: saving {len(pauses)} candidate frame(s) to {debug_dir}/\n")
        for i, (pause, frame) in enumerate(zip(pauses, pause_frames), start=1):
            duration = pause.end_frame - pause.start_frame
            path = str(debug_dir / f"candidate_{i:02d}_frame{pause.representative_frame}_dur{duration}.jpg")
            cv2.imwrite(path, frame)
            print(f"  Candidate {i}: frame {pause.representative_frame}, duration {duration} frames → {path}")
        print("\nInspect these images to identify which are real clothing items.")
        return []

    print(f"\nProcessing {len(pauses)} clothing item(s)...\n")

    output_paths = []

    for i, (pause, frame) in enumerate(zip(pauses, pause_frames), start=1):
        print(f"Item {i}/{len(pauses)} (frame {pause.representative_frame})")

        # Step 2: Remove background from the full pause frame
        result = remove_background(frame)

        # Step 3: Save
        out_path = str(output_dir / f"{stem}_item_{i:02d}.png")
        save_transparent(result, out_path)
        output_paths.append(out_path)

    print(f"\nDone. {len(output_paths)} image(s) saved to {output_dir}/")
    return output_paths
